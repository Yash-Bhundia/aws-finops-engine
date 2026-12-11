import datetime
import os

import boto3

ce = boto3.client("ce", region_name="us-east-1")
ec2 = boto3.client("ec2")
lambda_client = boto3.client("lambda")
sns = boto3.client("sns")

TOPIC_ARN = os.environ["TOPIC_ARN"]


def cost_by_service():
    """Cost per service from the 1st of the month to today, before credits."""
    today = datetime.date.today()
    start = today.replace(day=1)
    if start == today:  # On the 1st, report last month instead
        start = (today - datetime.timedelta(days=1)).replace(day=1)

    response = ce.get_cost_and_usage(
        TimePeriod={"Start": start.isoformat(), "End": today.isoformat()},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
        Filter={"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Usage"]}},
    )

    totals = {}
    for period in response["ResultsByTime"]:
        for group in period["Groups"]:
            service = group["Keys"][0]
            amount = float(group["Metrics"]["UnblendedCost"]["Amount"])
            totals[service] = totals.get(service, 0) + amount

    costs = [(service, amount) for service, amount in totals.items() if amount >= 0.01]
    costs.sort(key=lambda item: item[1], reverse=True)
    return start, today, costs


def has_team(tags):
    return any(tag["Key"] == "Team" for tag in tags or [])


def label(kind, item_id, tags):
    name = next((tag["Value"] for tag in tags or [] if tag["Key"] == "Name"), None)
    return f"{kind} {name} ({item_id})" if name else f"{kind} {item_id}"


def untagged_resources():
    """Resources that can't be traced to a team."""
    found = []

    for vpc in ec2.describe_vpcs()["Vpcs"]:
        if not vpc.get("IsDefault") and not has_team(vpc.get("Tags")):
            found.append(label("VPC", vpc["VpcId"], vpc.get("Tags")))

    for subnet in ec2.describe_subnets()["Subnets"]:
        if not subnet.get("DefaultForAz") and not has_team(subnet.get("Tags")):
            found.append(label("Subnet", subnet["SubnetId"], subnet.get("Tags")))

    for page in ec2.get_paginator("describe_instances").paginate():
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                if instance["State"]["Name"] != "terminated" and not has_team(instance.get("Tags")):
                    found.append(label("Server", instance["InstanceId"], instance.get("Tags")))

    for page in ec2.get_paginator("describe_volumes").paginate():
        for volume in page["Volumes"]:
            if not has_team(volume.get("Tags")):
                found.append(label("Disk", volume["VolumeId"], volume.get("Tags")))

    for page in lambda_client.get_paginator("list_functions").paginate():
        for function in page["Functions"]:
            tags = lambda_client.list_tags(Resource=function["FunctionArn"]).get("Tags", {})
            if "Team" not in tags:
                found.append(f"Lambda {function['FunctionName']}")

    return found


def handler(event, context):
    start, end, costs = cost_by_service()
    untagged = untagged_resources()

    lines = [f"AWS costs from {start} to {end} (before credits):", ""]
    if costs:
        lines += [f"  {service}: ${amount:.2f}" for service, amount in costs]
        lines.append(f"  Total: ${sum(amount for _, amount in costs):.2f}")
    else:
        lines.append("  No service has cost more than $0.01")

    lines += ["", f"Resources missing a Team tag: {len(untagged)}"]
    lines += [f"  - {item}" for item in untagged]

    message = "\n".join(lines)
    sns.publish(TopicArn=TOPIC_ARN, Subject="Daily AWS cost report", Message=message)
    print(message)
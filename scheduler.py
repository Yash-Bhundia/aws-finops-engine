import os

import boto3

ec2 = boto3.client("ec2")
sns = boto3.client("sns")

TOPIC_ARN = os.environ["TOPIC_ARN"]

# Which servers each action looks for
STATE_FOR_ACTION = {"stop": "running", "start": "stopped"}


def find_servers(state):
    """Servers on the office-hours schedule, split into ones to act on and protected ones."""
    to_change, protected = [], []
    pages = ec2.get_paginator("describe_instances").paginate(
        Filters=[
            {"Name": "tag:Schedule", "Values": ["office-hours"]},
            {"Name": "instance-state-name", "Values": [state]},
        ]
    )
    for page in pages:
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                tags = {tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])}
                name = tags.get("Name", instance["InstanceId"])
                if tags.get("protected", "").lower() == "true":
                    protected.append(name)
                else:
                    to_change.append((instance["InstanceId"], name))
    return to_change, protected


def handler(event, context):
    action = event.get("action")
    if action not in STATE_FOR_ACTION:
        raise ValueError('The event must include "action": "stop" or "start"')

    to_change, protected = find_servers(STATE_FOR_ACTION[action])
    ids = [instance_id for instance_id, _ in to_change]

    if ids and action == "stop":
        ec2.stop_instances(InstanceIds=ids)
    elif ids and action == "start":
        ec2.start_instances(InstanceIds=ids)

    verb = "Stopped" if action == "stop" else "Started"
    lines = [f"{verb} {len(ids)} server(s):"]
    lines += [f"  - {name} ({instance_id})" for instance_id, name in to_change]
    lines += ["", f"Skipped {len(protected)} protected server(s):"]
    lines += [f"  - {name}" for name in protected]
    message = "\n".join(lines)

    # Only email when there was something to do
    if ids or protected:
        sns.publish(TopicArn=TOPIC_ARN, Subject=f"Office-hours schedule: {action}", Message=message)
    print(message)
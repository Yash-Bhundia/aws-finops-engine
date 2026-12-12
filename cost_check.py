"""Estimates the monthly cost change of a Terraform plan."""
import json
import os
import sys

HOURS_PER_MONTH = 730
BUDGET = 20.0  # Maximum monthly increase allowed without approval, in USD

# Approximate eu-north-1 prices in USD per hour
SERVER_PRICES = {
    "t3.nano": 0.0054,
    "t3.micro": 0.0108,
    "t3.small": 0.0216,
    "t3.medium": 0.0432,
    "t3.large": 0.0864,
    "t3.xlarge": 0.1728,
    "m5.large": 0.102,
}
DATABASE_PRICES = {
    "db.t3.micro": 0.018,
    "db.t3.small": 0.036,
    "db.t3.medium": 0.072,
}


def monthly_cost(resource_type, values):
    """Returns (monthly cost, note). A cost of None means the price is unknown."""
    if values is None:  # The resource doesn't exist on this side of the change
        return 0.0, ""

    if resource_type == "aws_instance":
        size = values.get("instance_type")
        price = SERVER_PRICES.get(size)
        return (price * HOURS_PER_MONTH, size) if price else (None, f"no price for {size}")

    if resource_type == "aws_db_instance":
        size = values.get("instance_class")
        price = DATABASE_PRICES.get(size)
        return (price * HOURS_PER_MONTH, size) if price else (None, f"no price for {size}")

    if resource_type == "aws_ebs_volume":
        size = values.get("size") or 0
        return size * 0.08, f"{size} GB disk"

    if resource_type == "aws_eip":
        return 3.60, "public IP address"

    if resource_type == "aws_nat_gateway":
        return 0.046 * HOURS_PER_MONTH, "plus data charges"

    if resource_type in ("aws_lb", "aws_alb"):
        return 0.0227 * HOURS_PER_MONTH, "plus usage charges"

    if resource_type == "aws_eks_cluster":
        return 0.10 * HOURS_PER_MONTH, "control plane only"

    if resource_type == "aws_networkfirewall_firewall":
        return 0.395 * HOURS_PER_MONTH, "per zone, plus data charges"

    if resource_type == "aws_ec2_transit_gateway_vpc_attachment":
        return 0.05 * HOURS_PER_MONTH, "plus data charges"

    if resource_type == "aws_vpc_endpoint" and values.get("vpc_endpoint_type") == "Interface":
        zones = len(values.get("subnet_ids") or []) or 1
        return 0.011 * HOURS_PER_MONTH * zones, f"{zones} zone(s)"

    if resource_type == "aws_kms_key":
        return 1.0, "encryption key"

    return 0.0, ""  # Free, or charged only by usage


def main(plan_path, output_path):
    with open(plan_path) as file:
        plan = json.load(file)

    rows, unknown, total = [], [], 0.0
    for change in plan.get("resource_changes", []):
        actions = change["change"]["actions"]
        if actions in (["no-op"], ["read"]):
            continue

        before, _ = monthly_cost(change["type"], change["change"]["before"])
        after, note = monthly_cost(change["type"], change["change"]["after"])
        if before is None or after is None:
            unknown.append(f"`{change['address']}` ({note})")
            continue

        difference = after - before
        if abs(difference) >= 0.01:
            total += difference
            rows.append((change["address"], "/".join(actions), difference, note))

    over_budget = total > BUDGET
    sign = "+" if total >= 0 else "-"
    lines = [
        "## Estimated monthly cost change",
        "",
        f"**{sign}${abs(total):.2f} a month** (budget: +${BUDGET:.0f} a month)",
        "",
    ]

    if rows:
        lines += ["| Resource | Change | Monthly cost | Notes |", "|---|---|---|---|"]
        for address, action, difference, note in rows:
            change_sign = "+" if difference >= 0 else "-"
            lines.append(f"| `{address}` | {action} | {change_sign}${abs(difference):.2f} | {note} |")
    else:
        lines.append("No changes to resources with a fixed monthly cost.")

    if unknown:
        lines += ["", "**Prices not known, so check these by hand:**"]
        lines += [f"- {item}" for item in unknown]

    if over_budget:
        lines += ["", "**Over budget.** If this cost is expected, add the `cost-approved` label to this pull request."]

    lines += ["", "_Approximate eu-north-1 prices. Usage charges such as data transfer are not included._"]

    report = "\n".join(lines)
    with open(output_path, "w") as file:
        file.write(report)
    print(report)

    # Tells the next GitHub Actions step whether to block the pull request
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as file:
            file.write(f"over_budget={'true' if over_budget else 'false'}\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
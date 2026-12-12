# AWS FinOps Engine

Automated cost management for AWS, built with Terraform. It reports what's being spent, finds waste, switches off idle servers and blocks expensive changes before they're deployed.

## The problem

Cloud bills grow quietly. Nobody notices a forgotten disk, a server left running all weekend or a change that adds $60 a month until the invoice arrives. This project catches each of those automatically.

## What it does

| Feature | How it works |
|---|---|
| **Anomaly alerts** | AWS Cost Anomaly Detection emails when spending on any service jumps by $1 or more |
| **Daily cost report** | A scheduled Lambda emails cost per service for the month so far |
| **Ownership check** | The same report lists resources missing a `Team` tag, so every cost can be traced to a team |
| **Waste finder** | Flags unattached disks, unused IP addresses, snapshots older than 90 days and stopped servers, with estimated monthly costs |
| **Office-hours schedule** | Stops servers tagged `Schedule = office-hours` at 19:00 and starts them at 07:00 on weekdays, so they're off about 64% of the week |
| **Cost guardrail** | Every pull request gets a comment estimating its monthly cost. Changes adding more than $20 a month are blocked unless a `cost-approved` label is added |

## Architecture

```mermaid
flowchart LR
    subgraph Daily
        A[EventBridge 08:00] --> B[Report Lambda]
        B --> C[Cost Explorer]
        B --> D[EC2 and Lambda tags]
        B --> E[SNS email]
    end
    subgraph Weekdays
        F[EventBridge 07:00 and 19:00] --> G[Scheduler Lambda]
        G --> H[Start or stop tagged servers]
    end
    subgraph Pull requests
        I[Terraform plan] --> J[cost_check.py]
        J --> K[PR comment]
        J --> L{Over budget?}
    end
```

## Results

- **Waste finder:** found an unattached disk and an unused IP address created as a test, estimating them at about $3.68 a month.
- **Office-hours schedule:** stopped a scheduled test server and left a protected one running.
- **Cost guardrail:** estimated a `t3.large` server at **+$63.07 a month**, blocked the pull request, and allowed it only after the `cost-approved` label was added. The security scan still blocked it separately.

## Safety

- **Protected servers:** servers tagged `protected = true` are never stopped. This is enforced in the code **and** by an IAM deny rule, so a bug can't override it.
- **Least privilege:** each Lambda function can only do its own job. The scheduler can only stop or start servers tagged for the schedule.
- **Reviewed changes:** `main` is protected. Every change needs a pull request with a passing security scan and a successful plan, including an in-budget cost estimate.
- **No stored AWS keys:** GitHub Actions signs in with OIDC.

## How to use it

| To... | Do this |
|---|---|
| Put a dev server on the schedule | Tag it `Schedule = office-hours` |
| Keep a scheduled server running | Also tag it `protected = true` |
| Approve an expensive change | Add the `cost-approved` label to the pull request |

## Files

| File | Purpose |
|---|---|
| `main.tf` | Providers, default `Team` tags and settings |
| `anomaly.tf` | Cost anomaly monitor and email alerts |
| `report.tf`, `report.py` | Daily cost, ownership and waste report |
| `schedule.tf`, `scheduler.py` | Office-hours start and stop |
| `cost_check.py` | Estimates the monthly cost of a Terraform plan |
| `.github/workflows/pipeline.yml` | Checks, plan, cost guardrail and deploy |
| `.checkov.yaml` | Security checks skipped for this project, with reasons |

## How it fits with the landing zone

This project runs on top of [AWS Landing Zone](https://github.com/Yash-Bhundia/aws-landing-zone), which provides the shared foundations:

| From the landing zone | Used here for |
|---|---|
| GitHub OIDC roles (`github-plan`, `github-apply`) | Previewing and deploying this repo. AWS allows one GitHub sign-in provider per account, so both repos share it, and the landing zone's trust policy lists both |
| Terraform state bucket | Storing this project's state under `finops/terraform.tfstate` |
| `Team` tags on team networks | Tracing resources and costs to their owners |

**Set-up order:** deploy the landing zone first, then this project.

**The two working together:** when the daily report first ran, it found four landing zone resources with no `Team` tag. They were fixed with a pull request to the landing zone that added default tags, and the next report showed none missing.

```mermaid
flowchart LR
    LZ["Landing zone<br/>network, security, OIDC roles, state"] --> FE["FinOps engine<br/>reports, waste, schedules, guardrail"]
    FE -- finds untagged resources --> LZ
```

## Design decisions

- **Working within account limits:** this AWS account blocks billing exports and cost allocation tags, so the report uses the Cost Explorer API and checks `Team` tags directly instead.
- **Prices in a table rather than a paid service:** the cost guardrail uses approximate eu-north-1 prices, so it needs no third-party account. It covers the resources most likely to cause surprise bills.
- **The guardrail estimates, it doesn't guarantee:** usage charges such as data transfer aren't included, so it catches large mistakes rather than predicting the exact bill.
- **Report first, act second:** the waste finder only reports. Automatic action is limited to the office-hours schedule, where it's opt-in through tags and protected servers are never touched.

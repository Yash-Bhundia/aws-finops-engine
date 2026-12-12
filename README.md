\# AWS FinOps Engine



Automated cost management for AWS, built with Terraform. It reports what's being spent, finds waste, switches off idle servers and blocks expensive changes before they're deployed.



\## The problem



Cloud bills grow quietly. Nobody notices a forgotten disk, a server left running all weekend or a change that adds $60 a month until the invoice arrives. This project catches each of those automatically.



\## What it does



| Feature | How it works |

|---|---|

| \*\*Anomaly alerts\*\* | AWS Cost Anomaly Detection emails when spending on any service jumps by $1 or more |

| \*\*Daily cost report\*\* | A scheduled Lambda emails cost per service for the month so far |

| \*\*Ownership check\*\* | The same report lists resources missing a `Team` tag, so every cost can be traced to a team |

| \*\*Waste finder\*\* | Flags unattached disks, unused IP addresses, snapshots older than 90 days and stopped servers, with estimated monthly costs |

| \*\*Office-hours schedule\*\* | Stops servers tagged `Schedule = office-hours` at 19:00 and starts them at 07:00 on weekdays, so they're off about 64% of the week |

| \*\*Cost guardrail\*\* | Every pull request gets a comment estimating its monthly cost. Changes adding more than $20 a month are blocked unless a `cost-approved` label is added |



\## Architecture



```mermaid

flowchart LR

&#x20;   subgraph Daily

&#x20;       A\[EventBridge 08:00] --> B\[Report Lambda]

&#x20;       B --> C\[Cost Explorer]

&#x20;       B --> D\[EC2 and Lambda tags]

&#x20;       B --> E\[SNS email]

&#x20;   end

&#x20;   subgraph Weekdays

&#x20;       F\[EventBridge 07:00 and 19:00] --> G\[Scheduler Lambda]

&#x20;       G --> H\[Start or stop tagged servers]

&#x20;   end

&#x20;   subgraph Pull requests

&#x20;       I\[Terraform plan] --> J\[cost\_check.py]

&#x20;       J --> K\[PR comment]

&#x20;       J --> L{Over budget?}

&#x20;   end

```



\## Safety



\- \*\*Protected servers:\*\* servers tagged `protected = true` are never stopped. This is enforced in the code \*\*and\*\* by an IAM deny rule, so a bug can't override it.

\- \*\*Least privilege:\*\* each Lambda function can only do its own job. The scheduler can only stop or start servers tagged for the schedule.

\- \*\*Reviewed changes:\*\* `main` is protected. Every change needs a pull request with passing security scans, a successful plan and an in-budget cost estimate.

\- \*\*No stored AWS keys:\*\* GitHub Actions signs in with OIDC.



\## Files



| File | Purpose |

|---|---|

| `main.tf` | Providers, default `Team` tags and settings |

| `anomaly.tf` | Cost anomaly monitor and email alerts |

| `report.tf` / `report.py` | Daily cost, ownership and waste report |

| `schedule.tf` / `scheduler.py` | Office-hours start and stop |

| `cost\_check.py` | Estimates the monthly cost of a Terraform plan |

| `.github/workflows/pipeline.yml` | Checks, plan, cost guardrail and deploy |



\## How to use it



\- \*\*Put a dev server on the schedule:\*\* tag it `Schedule = office-hours`

\- \*\*Keep a server running:\*\* also tag it `protected = true`

\- \*\*Approve an expensive change:\*\* add the `cost-approved` label to the pull request



\## How it fits with the landing zone



This project runs on top of \[AWS Landing Zone](https://github.com/Yash-Bhundia/aws-landing-zone), which provides the shared foundations:



| From the landing zone | Used here for |

|---|---|

| GitHub OIDC roles (`github-plan`, `github-apply`) | Previewing and deploying this repo. AWS allows one GitHub sign-in provider per account, so both repos share it, and the landing zone's trust policy lists both |

| Terraform state bucket | Storing this project's state under `finops/terraform.tfstate` |

| `Team` tags on team networks | Tracing resources and costs to their owners |



\*\*Set-up order:\*\* deploy the landing zone first, then this project.



\*\*The two working together:\*\* when the daily report first ran, it found four landing zone resources with no `Team` tag. They were fixed with a pull request to the landing zone that added default tags, and the next report showed none missing.



```mermaid

flowchart LR

&#x20;   LZ\[Landing zone<br/>network, security, OIDC roles, state] --> FE\[FinOps engine<br/>reports, waste, schedules, guardrail]

&#x20;   FE -- finds untagged resources --> LZ

```



\## Design decisions



\- \*\*Working within account limits:\*\* this AWS account blocks billing exports and cost allocation tags, so the report uses the Cost Explorer API and checks `Team` tags directly instead.

\- \*\*Prices in a table rather than a paid service:\*\* the cost guardrail uses approximate eu-north-1 prices so it needs no third-party account. It covers the resources most likely to cause surprise bills.

\- \*\*The guardrail estimates, it doesn't guarantee:\*\* usage charges such as data transfer aren't included, so it catches large mistakes rather than predicting the exact bill.


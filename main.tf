terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    key          = "finops/terraform.tfstate"
    region       = "eu-north-1"
    use_lockfile = true
  }
}

# Everything this project builds gets these labels automatically
provider "aws" {
  region = "eu-north-1"
  default_tags {
    tags = { Team = "platform", Project = "finops" }
  }
}

# Billing tools only run in US East
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
  default_tags {
    tags = { Team = "platform", Project = "finops" }
  }
}

variable "alert_email" {
  description = "Where cost alerts and reports are sent"
  type        = string
  sensitive   = true
}

data "aws_caller_identity" "current" {}
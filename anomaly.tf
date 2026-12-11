# Watches each AWS service's spending for unusual jumps
resource "aws_ce_anomaly_monitor" "services" {
  provider          = aws.us_east_1
  name              = "finops-services"
  monitor_type      = "DIMENSIONAL"
  monitor_dimension = "SERVICE"
}

# Emails you once a day if a jump of $1 or more is found
resource "aws_ce_anomaly_subscription" "email" {
  provider         = aws.us_east_1
  name             = "finops-daily-alerts"
  frequency        = "DAILY"
  monitor_arn_list = [aws_ce_anomaly_monitor.services.arn]

  subscriber {
    type    = "EMAIL"
    address = var.alert_email
  }

  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      match_options = ["GREATER_THAN_OR_EQUAL"]
      values        = ["1"]
    }
  }
}
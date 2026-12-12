locals {
  # When to stop and start servers (UTC, Monday to Friday)
  office_hours = {
    stop  = "cron(0 19 ? * MON-FRI *)"
    start = "cron(0 7 ? * MON-FRI *)"
  }
}

data "archive_file" "scheduler" {
  type        = "zip"
  source_file = "${path.module}/scheduler.py"
  output_path = "${path.module}/.terraform/scheduler.zip"
}

resource "aws_cloudwatch_log_group" "scheduler" {
  #checkov:skip=CKV_AWS_158:Uses default AWS encryption to avoid the cost of a custom key
  name              = "/aws/lambda/finops-office-hours"
  retention_in_days = 365
}

resource "aws_iam_role" "scheduler" {
  name = "finops-office-hours"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "scheduler" {
  name = "stop-and-start-scheduled-servers"
  role = aws_iam_role.scheduler.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "ec2:DescribeInstances"
        Resource = "*"
      },
      {
        # Can only stop or start servers tagged for the schedule
        Effect   = "Allow"
        Action   = ["ec2:StopInstances", "ec2:StartInstances"]
        Resource = "arn:aws:ec2:eu-north-1:${data.aws_caller_identity.current.account_id}:instance/*"
        Condition = {
          StringEquals = { "aws:ResourceTag/Schedule" = "office-hours" }
        }
      },
      {
        # Never touches protected servers, even if the code has a bug
        Effect   = "Deny"
        Action   = ["ec2:StopInstances", "ec2:StartInstances"]
        Resource = "*"
        Condition = {
          StringEqualsIgnoreCase = { "aws:ResourceTag/protected" = "true" }
        }
      },
      {
        Effect   = "Allow"
        Action   = "sns:Publish"
        Resource = aws_sns_topic.reports.arn
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.scheduler.arn}:*"
      }
    ]
  })
}

resource "aws_lambda_function" "scheduler" {
  function_name    = "finops-office-hours"
  role             = aws_iam_role.scheduler.arn
  runtime          = "python3.13"
  handler          = "scheduler.handler"
  filename         = data.archive_file.scheduler.output_path
  source_code_hash = data.archive_file.scheduler.output_base64sha256
  timeout          = 60
  depends_on       = [aws_cloudwatch_log_group.scheduler]

  environment {
    variables = { TOPIC_ARN = aws_sns_topic.reports.arn }
  }
}

# One rule for stopping, one for starting
resource "aws_cloudwatch_event_rule" "office_hours" {
  for_each            = local.office_hours
  name                = "finops-office-hours-${each.key}"
  schedule_expression = each.value
}

resource "aws_cloudwatch_event_target" "office_hours" {
  for_each = local.office_hours
  rule     = aws_cloudwatch_event_rule.office_hours[each.key].name
  arn      = aws_lambda_function.scheduler.arn
  input    = jsonencode({ action = each.key })
}

resource "aws_lambda_permission" "office_hours" {
  for_each      = local.office_hours
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.scheduler.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.office_hours[each.key].arn
}
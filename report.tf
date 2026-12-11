# Email delivery
resource "aws_sns_topic" "reports" {
  name              = "finops-reports"
  kms_master_key_id = "alias/aws/sns"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.reports.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# The report function
data "archive_file" "report" {
  type        = "zip"
  source_file = "${path.module}/report.py"
  output_path = "${path.module}/.terraform/report.zip"
}

resource "aws_cloudwatch_log_group" "report" {
  #checkov:skip=CKV_AWS_158:Uses default AWS encryption to avoid the cost of a custom key
  name              = "/aws/lambda/finops-daily-report"
  retention_in_days = 365
}

resource "aws_iam_role" "report" {
  name = "finops-daily-report"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "report" {
  name = "read-costs-and-tags"
  role = aws_iam_role.report.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "ce:GetCostAndUsage",
          "ec2:DescribeVpcs",
          "ec2:DescribeSubnets",
          "ec2:DescribeInstances",
          "ec2:DescribeVolumes",
          "ec2:DescribeAddresses",
          "ec2:DescribeSnapshots",
          "lambda:ListFunctions"
        ]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = "lambda:ListTags"
        Resource = "arn:aws:lambda:eu-north-1:${data.aws_caller_identity.current.account_id}:function:*"
      },
      {
        Effect   = "Allow"
        Action   = "sns:Publish"
        Resource = aws_sns_topic.reports.arn
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.report.arn}:*"
      }
    ]
  })
}

resource "aws_lambda_function" "report" {
  function_name    = "finops-daily-report"
  role             = aws_iam_role.report.arn
  runtime          = "python3.13"
  handler          = "report.handler"
  filename         = data.archive_file.report.output_path
  source_code_hash = data.archive_file.report.output_base64sha256
  timeout          = 60
  depends_on       = [aws_cloudwatch_log_group.report]

  environment {
    variables = { TOPIC_ARN = aws_sns_topic.reports.arn }
  }
}

# Every day at 08:00 UTC
resource "aws_cloudwatch_event_rule" "daily" {
  name                = "finops-daily-report"
  schedule_expression = "cron(0 8 * * ? *)"
}

resource "aws_cloudwatch_event_target" "report" {
  rule = aws_cloudwatch_event_rule.daily.name
  arn  = aws_lambda_function.report.arn
}

resource "aws_lambda_permission" "schedule" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.report.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.daily.arn
}
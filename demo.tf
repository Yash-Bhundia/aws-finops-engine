# Test only: this pull request will be closed without merging
resource "aws_instance" "cost_demo" {
  ami           = "ami-00000000000000000"
  instance_type = "t3.large"
  tags          = { Name = "cost-demo" }
}
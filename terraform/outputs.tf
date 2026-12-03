output "app_url" {
  description = "Public HTTP URL of Hay or Neigh"
  value       = "http://${aws_lb.app.dns_name}"
}

output "ecr_repository_url" {
  description = "Amazon ECR repository URL"
  value       = aws_ecr_repository.app.repository_url
}

output "cloudwatch_log_group" {
  description = "CloudWatch Logs group name"
  value       = aws_cloudwatch_log_group.app.name
}

output "s3_data_bucket" {
  description = "Private Amazon S3 bucket storing SQLite snapshots and uploaded photos"
  value       = aws_s3_bucket.data.bucket
}

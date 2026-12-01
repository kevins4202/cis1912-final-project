variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Unique project prefix for AWS resources"
  type        = string
  default     = "hay-or-neigh-ksong37"
}

variable "environment" {
  description = "Deployment environment label"
  type        = string
  default     = "prod"
}

variable "image_tag" {
  description = "Container image tag to deploy from ECR"
  type        = string
  default     = "latest"
}

variable "desired_count" {
  description = "Number of ECS Fargate tasks to run"
  type        = number
  default     = 1
}

variable "ecs_execution_role_name" {
  description = "Existing IAM execution role for ECS Fargate tasks"
  type        = string
  default     = "cis1912-hw3-ecs-task-execution"
}

# Step 0: the S3 bucket that holds the Terraform state of every other folder.
# This folder itself keeps a local state: someone has to create the bucket first.

terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "deployboard"
      ManagedBy = "terraform"
    }
  }
}

variable "region" {
  description = "AWS region"
  type        = string
  default     = "eu-central-1"
}

data "aws_caller_identity" "current" {}

# Bucket names are global, so the account id makes this one unique.
resource "aws_s3_bucket" "state" {
  bucket = "deployboard-tfstate-${data.aws_caller_identity.current.account_id}"

  # Lets "terraform destroy" remove the bucket even with old state versions inside.
  force_destroy = true
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

output "state_bucket" {
  description = "Put this name in envs/dev/backend.hcl"
  value       = aws_s3_bucket.state.bucket
}

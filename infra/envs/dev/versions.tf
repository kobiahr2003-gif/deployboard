terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }

  # Remote state in S3. The bucket name comes from backend.hcl:
  #   terraform init -backend-config=backend.hcl
  # use_lockfile: S3 itself locks the state (Terraform 1.10+), no DynamoDB table needed.
  backend "s3" {
    key          = "dev/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = "deployboard"
      Environment = "dev"
      ManagedBy   = "terraform"
    }
  }
}

variable "region" {
  description = "AWS region (the backend region in versions.tf must match)"
  type        = string
  default     = "eu-central-1"
}

variable "my_ip" {
  description = "Your public IP as CIDR, e.g. 203.0.113.7/32"
  type        = string
}

variable "instance_type" {
  description = "EC2 size for Jenkins"
  type        = string
  default     = "t3.small"
}

variable "public_key_path" {
  description = "SSH public key for the server"
  type        = string
  default     = "~/.ssh/statuspulse-aws.pub"
}

variable "private_key_path" {
  description = "Matching private key, used by Ansible and ssh"
  type        = string
  default     = "~/.ssh/statuspulse-aws"
}

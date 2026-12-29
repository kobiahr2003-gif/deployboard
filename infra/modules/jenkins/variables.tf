variable "name" {
  description = "Name of the server and its key pair and security group"
  type        = string
}

variable "vpc_id" {
  description = "VPC for the security group"
  type        = string
}

variable "subnet_id" {
  description = "Public subnet for the server"
  type        = string
}

variable "my_ip" {
  description = "The only IP allowed to SSH in, as CIDR, e.g. 203.0.113.7/32"
  type        = string

  validation {
    condition     = can(cidrhost(var.my_ip, 0)) && endswith(var.my_ip, "/32")
    error_message = "my_ip must be one IP ending in /32, never 0.0.0.0/0."
  }
}

variable "instance_type" {
  description = "EC2 size. Jenkins (Java) needs about 2 GB of RAM"
  type        = string
  default     = "t3.small"
}

variable "public_key_path" {
  description = "SSH public key to put on the server"
  type        = string
}

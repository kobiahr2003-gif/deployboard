variable "name" {
  description = "Name prefix for every resource"
  type        = string
}

variable "cidr" {
  description = "VPC address range"
  type        = string
  default     = "10.20.0.0/16"
}

variable "public_subnet_cidr" {
  description = "Public subnet address range (inside the VPC range)"
  type        = string
  default     = "10.20.1.0/24"
}

variable "availability_zone" {
  description = "Availability zone of the public subnet"
  type        = string
}

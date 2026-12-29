module "network" {
  source = "../../modules/network"

  name              = "deployboard-dev"
  availability_zone = "${var.region}a"
}

module "jenkins" {
  source = "../../modules/jenkins"

  name            = "deployboard-jenkins"
  vpc_id          = module.network.vpc_id
  subnet_id       = module.network.public_subnet_id
  my_ip           = var.my_ip
  public_key_path = var.public_key_path
  instance_type   = var.instance_type
}

# Terraform hands the new server to Ansible: it writes the inventory file.
resource "local_file" "ansible_inventory" {
  filename        = "${path.module}/../../../ansible/inventory-aws.ini"
  file_permission = "0644"
  content         = <<-INI
    # Written by Terraform (infra/envs/dev). Do not edit, do not commit.
    [jenkins]
    ${module.jenkins.public_ip} ansible_user=ubuntu ansible_ssh_private_key_file=${var.private_key_path} ansible_ssh_common_args='-o StrictHostKeyChecking=accept-new' jenkins_docker=false
  INI
}

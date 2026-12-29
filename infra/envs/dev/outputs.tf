output "jenkins_ip" {
  description = "Public IP of the Jenkins server"
  value       = module.jenkins.public_ip
}

output "ssh_command" {
  description = "SSH into the server"
  value       = "ssh -i ${var.private_key_path} ubuntu@${module.jenkins.public_ip}"
}

output "tunnel_command" {
  description = "Open Jenkins at http://localhost:18090 through SSH"
  value       = "ssh -i ${var.private_key_path} -N -L 18090:localhost:8090 ubuntu@${module.jenkins.public_ip}"
}

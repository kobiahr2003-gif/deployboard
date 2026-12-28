# DeployBoard

An internal deployment portal - the kind of tool DevOps teams use every day to answer:
what is running in each environment, who deployed it, deploy this branch, roll back.
The application it deploys is [StatusPulse](https://github.com/kobiahr2003-gif/statuspulse).

## Roadmap

- [x] **Stage 1** - Ansible installs and configures Jenkins; first CI pipeline builds StatusPulse
- [ ] **Stage 2** - Portal (FastAPI) that shows what runs in each Kubernetes namespace
- [ ] **Stage 3** - Deploy button, deploy history and rollback
- [ ] **Stage 4** - Preview environment per branch, with Ingress and automatic cleanup
- [ ] **Stage 5** - RBAC, NetworkPolicy, HPA and the `opsctl` CLI
- [ ] **Stage 6** - AWS with Terraform modules: VPC, Jenkins on EC2, RDS, remote state in S3

## Stage 1 - Jenkins with Ansible

    ansible-playbook -i ansible/inventory.ini ansible/jenkins.yml -K

The playbook installs Java 21 and Jenkins LTS from the official repository, adds the
`jenkins` user to the `docker` group, moves Jenkins to port 8090 with a systemd override,
and waits until Jenkins answers. Running it a second time reports `changed=0` (idempotent).

`pipelines/statuspulse-ci.Jenkinsfile` checks out StatusPulse, lints it with ruff and
builds both Docker images tagged with the short commit SHA.

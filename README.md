# DeployBoard

An internal deployment portal - the kind of tool DevOps teams use every day to answer:
what is running in each environment, who deployed it, deploy this branch, roll back.
The application it deploys is [StatusPulse](https://github.com/kobiahr2003-gif/statuspulse).

## Roadmap

- [x] **Stage 1** - Ansible installs and configures Jenkins; first CI pipeline builds StatusPulse
- [x] **Stage 2** - Portal (FastAPI) that shows what runs in each Kubernetes namespace
- [x] **Stage 3** - Deploy button, deploy history and rollback
- [x] **Stage 4** - Preview environment per branch, with Ingress and automatic cleanup
- [x] **Stage 5** - RBAC, NetworkPolicy, HPA and the `opsctl` CLI
- [ ] **Stage 6** - AWS with Terraform modules: VPC, Jenkins on EC2, RDS, remote state in S3

## Stage 1 - Jenkins with Ansible

    ansible-playbook -i ansible/inventory.ini ansible/jenkins.yml -K

The playbook installs Java 21 and Jenkins LTS from the official repository, adds the
`jenkins` user to the `docker` group, moves Jenkins to port 8090 with a systemd override,
and waits until Jenkins answers. Running it a second time reports `changed=0` (idempotent).

`pipelines/statuspulse-ci.Jenkinsfile` checks out StatusPulse, lints it with ruff and
builds both Docker images tagged with the short commit SHA.

## Stage 2 - The portal

A FastAPI app (`portal/`) that lists every namespace labeled
`deployboard.io/managed=true`, with each deployment's version (image tag),
ready replicas, health and last rollout time. Also available as JSON at
`/api/environments`.

- Runs locally against `~/.kube/config`, or in the cluster with a ServiceAccount
- RBAC: a read-only ClusterRole (`get`/`list` on namespaces and deployments only)
- Runs as a non-root user, with `/health` readiness and liveness probes
- `pipelines/portal-ci.Jenkinsfile` (Pipeline script from SCM): ruff, pytest, docker build

    docker build -t deployboard-portal:0.1.0 portal
    minikube image load deployboard-portal:0.1.0
    kubectl apply -f k8s/portal.yaml

## Stage 3 - Deploy, history and rollback

Each service has a page with its revision history (read from its ReplicaSets) and
Deploy / Roll back buttons. The portal never changes the cluster itself: it queues
the parameterized Jenkins job `deploy` (`pipelines/deploy.Jenkinsfile`) through the
Jenkins API, so every change goes through one path and is recorded as a build.

- Jenkins deploys as the `jenkins-deployer` ServiceAccount (`k8s/deployer.yaml`):
  a ClusterRole bound with RoleBindings only in `statuspulse` and `deployboard`
- `scripts/jenkins-kubeconfig.sh` builds the jenkins user's kubeconfig from that token
- Inputs are validated twice (portal and Jenkinsfile) against injection
- `kubernetes.io/change-cause` records who deployed what, shown in the history
- Known trade-off: `kubectl set image` drifts from Helm; the next step would be GitOps

### Stage 4 – Preview environments
- One click in the portal creates a full StatusPulse copy for any branch: `preview-<branch>` namespace, Helm install, Ingress on `<branch>.<minikube-ip>.nip.io`.
- Jenkins job `preview` builds the branch images, creates the namespace and grants itself `admin` only inside it (RBAC `bind` limited to the `admin` ClusterRole).
- Every preview has a TTL (`deployboard.io/expires-at`). A `preview-janitor` CronJob deletes expired previews every 10 minutes.
- Safety: the janitor and the delete stage only touch namespaces labeled `deployboard.io/preview=true`.

### Stage 5a – Guardrails, NetworkPolicy and HPA
- A **ValidatingAdmissionPolicy** limits the DeployBoard robots in the API server: they may only manage `preview-*` namespaces, only delete namespaces labeled as previews, and only create RoleBindings inside previews. RBAC alone cannot express this.
- StatusPulse chart: **NetworkPolicies** (default deny; only web and checker reach MongoDB; only the Ingress controller reaches web; only Prometheus reads metrics) and an **HPA** on web (2–5 replicas, 60% CPU).
- The chart change was tested in a **preview environment** before it went to the main environment.

### Stage 5b – opsctl and an API with roles
- JSON API under `/api` (whoami, environments, history, deploy, rollback, previews) protected by Bearer tokens with two roles: `viewer` (read) and `deployer` (read and change). 401 without a valid token, 403 without the role.
- Only SHA-256 hashes of the tokens are stored, in the Secret `deployboard-api-tokens`, mounted as a file. Tokens are compared in constant time.
- Deploys through the API are recorded in Jenkins with the token owner's name (`REQUESTED_BY`), not a shared account.
- `opsctl` (`cli/`): a small Python CLI for the API, with its own tests in the CI pipeline.

      opsctl envs
      opsctl history statuspulse statuspulse-web
      opsctl deploy statuspulse statuspulse-web <tag>
      opsctl preview create feature/login

- Known limit: the HTML pages have no login yet; in a company they would sit behind SSO (for example oauth2-proxy).

### Stage 6 – AWS with Terraform modules
- `infra/bootstrap`: S3 bucket for Terraform state (versioning, encryption, public access blocked). Local state, created once.
- `infra/modules/network`: VPC, public subnet, Internet Gateway, route table.
- `infra/modules/jenkins`: Ubuntu EC2 (IMDSv2 only, encrypted disk) and a Security Group that allows SSH only from one /32 IP.
- `infra/envs/dev`: wires the modules together, keeps its state in S3 with native S3 locking (`use_lockfile`), and writes the Ansible inventory.
- Terraform creates the server; the **same Ansible playbook** from stage 1 installs Jenkins on it (`jenkins_docker=false`).
- The Jenkins UI is never exposed: it is reached through an SSH tunnel.
- Destroy order: `envs/dev` first, then `bootstrap` (otherwise the state is lost with the bucket).
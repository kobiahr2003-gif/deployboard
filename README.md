# DeployBoard

**DeployBoard** is an internal deployment portal: one place to see what is running in each
Kubernetes environment, deploy a version, roll back, and open a temporary preview
environment for any Git branch. The application it deploys is my other project,
[StatusPulse](https://github.com/kobiahr2003-gif/statuspulse).

It is a hands-on DevOps portfolio project, built in six stages: from a Jenkins server
configured with Ansible, through a Python portal on Kubernetes, to AWS infrastructure
created with Terraform modules.

![DeployBoard: environments, versions, health and a preview environment](docs/screenshots/portal.png)

*All environments on one page, including a preview environment with its branch, link and time left (sample data).*

![Service page: deploy, roll back and history](docs/screenshots/service.png)

*A service page: deploy a tag, roll back, and see who deployed what (sample data).*

## What this project shows

- **CI/CD with Jenkins** - pipelines from Git for tests, image builds, deploys, rollbacks and preview environments
- **Configuration management** - one idempotent Ansible playbook installs Jenkins, both locally and on AWS
- **Kubernetes** - RBAC with a separate identity for each component, NetworkPolicy, HPA, Ingress, CronJob, probes
- **Policy as code** - a ValidatingAdmissionPolicy blocks what RBAC alone cannot express
- **Preview environments** - a full copy of the application per branch, removed automatically when its time is up
- **Python** - a FastAPI portal, a token-protected JSON API and the `opsctl` command line tool, tested with pytest
- **Infrastructure as Code** - reusable Terraform modules, remote state in S3 with locking

## Architecture

```mermaid
flowchart LR
    U[Browser] --> P
    CLI[opsctl] -- "token: viewer / deployer" --> P
    subgraph K8s["Kubernetes (minikube)"]
        P["DeployBoard portal<br/>FastAPI, read-only access"]
        SP["statuspulse<br/>main environment"]
        PR["preview-branch<br/>temporary environments"]
        J2["preview-janitor<br/>CronJob every 10 min"]
        VAP{{"Admission policy"}}
    end
    P -- "queue a job" --> J["Jenkins"]
    J -- "deploy / roll back" --> SP
    J -- "create / delete" --> VAP
    J2 -- "delete expired" --> VAP
    VAP -- "preview-* only" --> PR
    GH[GitHub] -- "pipelines and code" --> J
```

The portal can only read from the cluster. Every change goes through a Jenkins job, so
there is one path for changes and a build record for each of them.

| Folder | What is inside |
|---|---|
| `portal/` | The FastAPI portal, the JSON API, the preview janitor and their tests |
| `cli/` | `opsctl`, the command line client |
| `pipelines/` | Jenkinsfiles: `portal-ci`, `statuspulse-ci`, `deploy`, `preview` |
| `k8s/` | Portal, deployer identity, preview permissions and janitor, admission policy |
| `ansible/` | The playbook that installs and configures Jenkins |
| `infra/` | Terraform: `bootstrap`, `modules/network`, `modules/jenkins`, `envs/dev` |
| `scripts/` | Creates the kubeconfig that Jenkins uses |

## How it works

### Deploy and roll back

The portal, or `opsctl`, starts the parameterized `deploy` job. Jenkins updates the image,
waits for the rollout and records who asked for it in `kubernetes.io/change-cause`, which the
history table shows. If a new image is broken, the rolling update keeps the old pods serving,
and a rollback returns to the previous revision. Input is validated both in the portal and in the pipeline.

### Preview environments

1. Enter a branch name in the portal, or run `opsctl preview create feature/login`.
2. Jenkins builds the images from that branch and loads them into the cluster.
3. It creates a `preview-<branch>` namespace and installs the StatusPulse Helm chart in it.
4. An Ingress gives the environment its own address: `http://<branch>.<minikube-ip>.nip.io`.
5. After 4 hours (the default) the `preview-janitor` CronJob deletes it.

### opsctl

```console
$ opsctl whoami
kobi (deployer)

$ opsctl history statuspulse statuspulse-web
$ opsctl deploy statuspulse statuspulse-web <image tag>
$ opsctl rollback statuspulse statuspulse-web
$ opsctl preview create feature/login
```

## Security

- **Least privilege** - the portal only reads; Jenkins has its own ServiceAccount, bound only where it deploys
- **Guardrails** - RBAC cannot filter namespaces by name pattern or label, so an admission policy limits Jenkins and the
  janitor to `preview-*` namespaces, and stops them from granting themselves rights anywhere else
- **API tokens** - `viewer` and `deployer` roles; only SHA-256 hashes are stored in the cluster
- **Audit trail** - deploys through the API carry the name of the token's owner
- **Network** - the StatusPulse chart denies traffic by default; only its web and checker pods reach MongoDB
- **AWS** - SSH from a single IP, the Jenkins UI only through an SSH tunnel, IMDSv2, encrypted disk
- **No secrets in Git** - tokens, kubeconfigs and Terraform state stay out of the repository

## Problems I solved along the way

| Problem | Cause | Solution |
|---|---|---|
| Ansible hung while waiting for the sudo password | Ubuntu 26.04 uses `sudo-rs`, whose prompt Ansible did not recognize | `ansible_become_exe=sudo.ws` in the inventory |
| `helm upgrade` failed after a deploy from Jenkins | `kubectl set image` had become the owner of the image field (server-side apply) | Understood the drift and returned ownership to Helm with `--force-conflicts` |
| Loading images into minikube failed | The cluster runs containerd, not Docker | Import with `ctr -n k8s.io images import` |
| Jenkins had permission to delete any namespace | RBAC does not check labels or name patterns | A ValidatingAdmissionPolicy, tested with `--dry-run=server` |
| An Ansible inventory variable had no effect | Play `vars` override inventory variables | Moved the default value into the condition with `default(true)` |

## Run it locally

You need Docker, minikube, kubectl, Helm and Ansible, with StatusPulse installed in the
`statuspulse` namespace.

**1. Jenkins** (port 8090)

```bash
ansible-playbook -i ansible/inventory.ini ansible/jenkins.yml -K
```

**2. Portal**

```bash
minikube addons enable ingress
kubectl label namespace statuspulse deployboard.io/managed=true
docker build -t deployboard-portal:0.4.0 portal
minikube image load deployboard-portal:0.4.0
kubectl apply -f k8s/portal.yaml -f k8s/deployer.yaml -f k8s/previews.yaml -f k8s/guardrails.yaml
./scripts/jenkins-kubeconfig.sh
```

The portal pod waits for a Secret with a Jenkins user and API token:

```bash
read -rp "Jenkins user: " JUSER
read -rsp "Jenkins API token: " JTOKEN
kubectl create secret generic deployboard-jenkins -n deployboard \
  --from-literal=user="$JUSER" --from-literal=token="$JTOKEN"
unset JUSER JTOKEN
```

**3. Jenkins jobs** - create `deploy`, `preview` and `portal-ci` as *Pipeline script from SCM*,
each with its file from `pipelines/` as the Script Path.

**4. Open it**

```bash
kubectl port-forward -n deployboard svc/portal 8080:80
```

**5. opsctl** (optional)

```bash
python3 -m venv ~/.venvs/opsctl
~/.venvs/opsctl/bin/pip install -e cli
```

`opsctl` reads its token from `~/.config/opsctl/token`. The portal reads a Secret named
`deployboard-api-tokens` with one `<name> <role> <sha256 of the token>` line per user.

### Tests

```bash
cd portal && pip install -r requirements.txt -r requirements-dev.txt && ruff check . && python -m pytest -q tests
cd ../cli && pip install -e . -r requirements-dev.txt && ruff check . && python -m pytest -q tests
```

## Jenkins on AWS

Terraform creates the network and the server and writes an Ansible inventory. The same
playbook then installs Jenkins on it.

```bash
cd infra/bootstrap && terraform init && terraform apply      # S3 bucket for the state
cd ../envs/dev
echo "bucket = \"$(terraform -chdir=../../bootstrap output -raw state_bucket)\"" > backend.hcl
export TF_VAR_my_ip="$(curl -s https://checkip.amazonaws.com)/32"
terraform init -backend-config=backend.hcl && terraform apply
cd ../../.. && ansible-playbook -i ansible/inventory-aws.ini ansible/jenkins.yml
```

This creates resources that cost money. Destroy `envs/dev` first and `bootstrap` last:
the bucket holds the state that Terraform needs to find everything else.

## Built in six stages

- [x] **Stage 1** - Jenkins installed with Ansible, first CI pipeline
- [x] **Stage 2** - A portal that shows what runs in each environment
- [x] **Stage 3** - Deploy, history and rollback through Jenkins
- [x] **Stage 4** - Preview environment per branch, with Ingress and automatic cleanup
- [x] **Stage 5** - Admission policy, NetworkPolicy, HPA, API with roles and `opsctl`
- [x] **Stage 6** - AWS with Terraform modules, remote state in S3, Jenkins on EC2

## Known limits and next steps

- The web pages have no login yet, so they are only reached through a local port-forward. In a company they would sit behind SSO.
- `kubectl set image` drifts from Helm. The next step would be GitOps with Argo CD.
- Jenkins jobs are created by hand. They could be defined with Configuration as Code.

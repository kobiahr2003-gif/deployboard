pipeline {
    agent any

    parameters {
        choice(name: 'ACTION', choices: ['create', 'delete'], description: 'Create (or refresh) or delete a preview environment')
        string(name: 'BRANCH', defaultValue: '', description: 'StatusPulse branch, e.g. feature/login')
        string(name: 'TTL_HOURS', defaultValue: '4', description: 'Hours until the janitor deletes it')
        string(name: 'REQUESTED_BY', defaultValue: 'manual', description: 'Who asked for it')
    }

    options {
        buildDiscarder(logRotator(numToKeepStr: '30'))
        disableConcurrentBuilds()
    }

    environment {
        STATUSPULSE_REPO = 'https://github.com/kobiahr2003-gif/statuspulse.git'
    }

    stages {
        stage('Validate') {
            steps {
                script {
                    if (!(params.BRANCH ==~ /^[A-Za-z0-9][A-Za-z0-9._\/-]{0,99}$/) || params.BRANCH.contains('..')) {
                        error('Invalid branch name')
                    }
                    if (!(params.TTL_HOURS ==~ /^([1-9]|1[0-9]|2[0-4])$/)) {
                        error('TTL_HOURS must be 1-24')
                    }
                    if (!(params.REQUESTED_BY ==~ /^[A-Za-z0-9._-]{1,64}$/)) {
                        error('Invalid REQUESTED_BY')
                    }
                    // feature/Login_2 -> feature-login-2 (a valid DNS label)
                    def slug = params.BRANCH.toLowerCase().replaceAll(/[^a-z0-9]+/, '-').replaceAll(/^-+|-+$/, '')
                    if (slug.length() > 40) {
                        slug = slug.substring(0, 40).replaceAll(/-+$/, '')
                    }
                    if (!slug) {
                        error('Branch name gives an empty slug')
                    }
                    env.SLUG = slug
                    env.PREVIEW_NS = "preview-${slug}"
                    currentBuild.description = "${params.ACTION} ${env.PREVIEW_NS} (${params.BRANCH})"
                }
            }
        }

        stage('Checkout branch') {
            when { expression { params.ACTION == 'create' } }
            steps {
                dir('statuspulse') {
                    git url: env.STATUSPULSE_REPO, branch: params.BRANCH
                    script {
                        env.IMAGE_TAG = 'preview-' + sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    }
                }
            }
        }

        stage('Build and load images') {
            when { expression { params.ACTION == 'create' } }
            steps {
                sh '''
                    set -eu
                    for service in checker web; do
                        docker build -q -t "statuspulse-$service:$IMAGE_TAG" "statuspulse/$service"
                        # minikube (docker driver) is a container named "minikube" its runtime is containerd (namespace k8s.io)
                        docker save "statuspulse-$service:$IMAGE_TAG" | docker exec -i minikube ctr -n k8s.io images import -
                    done
                '''
            }
        }

        stage('Namespace and access') {
            when { expression { params.ACTION == 'create' } }
            steps {
                sh '''
                    set -eu
                    NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
                    HOST="$SLUG.$NODE_IP.nip.io"
                    EXPIRES_AT=$(( $(date +%s) + TTL_HOURS * 3600 ))
                    echo "$HOST" > host.txt

                    kubectl get namespace "$PREVIEW_NS" >/dev/null 2>&1 || kubectl create namespace "$PREVIEW_NS"
                    kubectl label namespace "$PREVIEW_NS" --overwrite \
                        deployboard.io/managed=true deployboard.io/preview=true
                    kubectl annotate namespace "$PREVIEW_NS" --overwrite \
                        deployboard.io/branch="$BRANCH" \
                        deployboard.io/url="http://$HOST" \
                        deployboard.io/expires-at="$EXPIRES_AT" \
                        deployboard.io/requested-by="$REQUESTED_BY"

                    kubectl get rolebinding jenkins-deployer-admin -n "$PREVIEW_NS" >/dev/null 2>&1 || \
                        kubectl create rolebinding jenkins-deployer-admin -n "$PREVIEW_NS" \
                            --clusterrole=admin --serviceaccount=deployboard:jenkins-deployer
                '''
            }
        }

        stage('Helm install') {
            when { expression { params.ACTION == 'create' } }
            steps {
                sh '''
                    set -eu
                    helm upgrade --install statuspulse statuspulse/helm/statuspulse \
                        --namespace "$PREVIEW_NS" \
                        --set images.checker.tag="$IMAGE_TAG" \
                        --set images.web.tag="$IMAGE_TAG" \
                        --set web.replicas=1 \
                        --set hpa.enabled=false \
                        --wait --timeout 5m
                '''
            }
        }

        stage('Ingress') {
            when { expression { params.ACTION == 'create' } }
            steps {
                sh '''
                    set -eu
                    HOST=$(cat host.txt)
                    kubectl apply -n "$PREVIEW_NS" -f - <<YAML
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: statuspulse
spec:
  ingressClassName: nginx
  rules:
    - host: $HOST
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: statuspulse-web
                port:
                  number: 80
YAML
                    echo "Preview ready: http://$HOST (expires in $TTL_HOURS h)"
                '''
            }
        }

        stage('Delete') {
            when { expression { params.ACTION == 'delete' } }
            steps {
                sh '''
                    set -eu
                    if [ "$(kubectl get namespace "$PREVIEW_NS" -o jsonpath='{.metadata.labels.deployboard\\.io/preview}' 2>/dev/null)" != "true" ]; then
                        echo "$PREVIEW_NS is not a preview environment - refusing to delete it"
                        exit 1
                    fi
                    kubectl delete namespace "$PREVIEW_NS" --wait=false
                    echo "Deleting $PREVIEW_NS"
                '''
            }
        }
    }

    post {
        failure {
            echo 'Failed. Open the red stage. Common causes: branch does not exist, ingress addon off, minikube stopped.'
        }
    }
}

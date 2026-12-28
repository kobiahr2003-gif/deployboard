#!/usr/bin/env bash
# Give the jenkins user a kubeconfig that logs in as the jenkins-deployer ServiceAccount.
# Run it as yourself (not root), with kubectl pointing at minikube.
set -euo pipefail

if [ "$(kubectl config current-context)" != "minikube" ]; then
    echo "kubectl is not pointing at minikube. Run: unset KUBECONFIG" >&2
    exit 1
fi

OUT=$(mktemp)
trap 'rm -f "$OUT"' EXIT

TOKEN=$(kubectl get secret jenkins-deployer-token -n deployboard -o jsonpath='{.data.token}' | base64 -d)
SERVER=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')

kubectl config --kubeconfig="$OUT" set-cluster minikube \
    --server="$SERVER" --certificate-authority="$HOME/.minikube/ca.crt" --embed-certs=true >/dev/null
kubectl config --kubeconfig="$OUT" set-credentials jenkins-deployer --token="$TOKEN" >/dev/null
kubectl config --kubeconfig="$OUT" set-context deployer --cluster=minikube --user=jenkins-deployer >/dev/null
kubectl config --kubeconfig="$OUT" use-context deployer >/dev/null

sudo install -D -o jenkins -g jenkins -m 600 "$OUT" /var/lib/jenkins/.kube/config
echo "Wrote /var/lib/jenkins/.kube/config (user: jenkins-deployer, server: $SERVER)"

pipeline {
    agent any

    parameters {
        choice(name: 'ACTION', choices: ['deploy', 'rollback'], description: 'What to do')
        string(name: 'NAMESPACE', defaultValue: '', description: 'Environment (Kubernetes namespace)')
        string(name: 'DEPLOYMENT', defaultValue: '', description: 'Deployment name')
        string(name: 'IMAGE_TAG', defaultValue: '', description: 'Image tag to deploy (deploy only)')
        string(name: 'REQUESTED_BY', defaultValue: 'manual', description: 'Who asked for it')
    }

    options {
        buildDiscarder(logRotator(numToKeepStr: '30'))
        disableConcurrentBuilds()
    }

    stages {
        stage('Validate') {
            steps {
                script {
                    def name = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/
                    if (!(params.NAMESPACE ==~ name) || !(params.DEPLOYMENT ==~ name)) {
                        error('Invalid namespace or deployment name')
                    }
                    if (params.ACTION == 'deploy' && !(params.IMAGE_TAG ==~ /^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$/)) {
                        error('Invalid image tag')
                    }
                    if (!(params.REQUESTED_BY ==~ /^[A-Za-z0-9._-]{1,64}$/)) {
                        error('Invalid REQUESTED_BY')
                    }
                    currentBuild.description = "${params.ACTION} ${params.NAMESPACE}/${params.DEPLOYMENT} ${params.IMAGE_TAG}"
                }
            }
        }

        stage('Deploy') {
            when { expression { params.ACTION == 'deploy' } }
            steps {
                sh '''
                    set -eu
                    CURRENT=$(kubectl get deployment "$DEPLOYMENT" -n "$NAMESPACE" -o jsonpath='{.spec.template.spec.containers[0].image}')
                    CONTAINER=$(kubectl get deployment "$DEPLOYMENT" -n "$NAMESPACE" -o jsonpath='{.spec.template.spec.containers[0].name}')
                    REPO=${CURRENT%:*}
                    echo "Deploying $REPO:$IMAGE_TAG (was $CURRENT)"
                    kubectl annotate deployment "$DEPLOYMENT" -n "$NAMESPACE" --overwrite \
                        kubernetes.io/change-cause="deploy $IMAGE_TAG by $REQUESTED_BY (Jenkins #$BUILD_NUMBER)"
                    kubectl set image deployment/"$DEPLOYMENT" -n "$NAMESPACE" "$CONTAINER=$REPO:$IMAGE_TAG"
                    kubectl rollout status deployment/"$DEPLOYMENT" -n "$NAMESPACE" --timeout=180s
                '''
            }
        }

        stage('Rollback') {
            when { expression { params.ACTION == 'rollback' } }
            steps {
                sh '''
                    set -eu
                    kubectl rollout undo deployment/"$DEPLOYMENT" -n "$NAMESPACE"
                    kubectl rollout status deployment/"$DEPLOYMENT" -n "$NAMESPACE" --timeout=180s
                '''
            }
        }
    }

    post {
        success {
            echo "Done: ${currentBuild.description}"
        }
        failure {
            echo 'Failed. A bad image tag shows ImagePullBackOff - use Rollback in the portal.'
        }
    }
}

pipeline {
    agent any

    options {
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    stages {
        stage('Checkout') {
            steps {
                git url: 'https://github.com/kobiahr2003-gif/statuspulse.git', branch: 'main'
            }
        }

        stage('Lint') {
            steps {
                sh '''
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --quiet ruff
                    ruff check checker web
                '''
            }
        }

        stage('Build images') {
            steps {
                script {
                    env.SHORT_SHA = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                }
                sh 'docker build -t statuspulse-checker:$SHORT_SHA checker'
                sh 'docker build -t statuspulse-web:$SHORT_SHA web'
            }
        }

        stage('Verify') {
            steps {
                sh "docker image inspect statuspulse-checker:${env.SHORT_SHA} statuspulse-web:${env.SHORT_SHA} > /dev/null && echo 'Both images exist'"
            }
        }
    }

    post {
        success {
            echo "Built StatusPulse images with tag ${env.SHORT_SHA}"
        }
        failure {
            echo 'Build failed - open the stage that turned red'
        }
    }
}

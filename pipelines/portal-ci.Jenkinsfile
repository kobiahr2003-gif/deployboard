pipeline {
    agent any

    options {
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    stages {
        stage('Lint and test') {
            steps {
                dir('portal') {
                    sh '''
                        python3 -m venv .venv
                        . .venv/bin/activate
                        pip install --quiet -r requirements.txt -r requirements-dev.txt
                        ruff check .
                        python -m pytest -q tests
                    '''
                }
            }
        }

        stage('opsctl tests') {
            steps {
                dir('cli') {
                    sh '''
                        python3 -m venv .venv
                        . .venv/bin/activate
                        pip install --quiet -e . -r requirements-dev.txt
                        ruff check .
                        python -m pytest -q tests
                    '''
                }
            }
        }

        stage('Build image') {
            steps {
                script {
                    env.SHORT_SHA = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                }
                sh 'docker build -t deployboard-portal:$SHORT_SHA portal'
            }
        }
    }

    post {
        success {
            echo "Built deployboard-portal:${env.SHORT_SHA}"
        }
    }
}

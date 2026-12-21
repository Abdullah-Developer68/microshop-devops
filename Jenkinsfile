// MicroShop CI/CD pipeline
// GitHub (webhook) -> build -> unit tests -> Docker images (DockerHub) -> Selenium functional tests
// -> Minikube deployment (HPA, PV/PVC, rolling update) -> Prometheus/Grafana -> load test -> cleanup

def SERVICES = ['product-service', 'order-service', 'frontend']

pipeline {
    agent any

    triggers {
        githubPush()                      // fired by the GitHub webhook -> /github-webhook/
    }

    options {
        skipDefaultCheckout(true)         // checkout happens explicitly in "Code Fetch"
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '15'))
        timeout(time: 3, unit: 'HOURS')
    }

    parameters {
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '45',
               description: 'Minutes to keep the application and monitoring stack running for verification before cleanup')
        booleanParam(name: 'RUN_LOAD_TEST', defaultValue: true,
                     description: 'Run the Locust workload (normal + gradually increasing) against the deployed app')
    }

    environment {
        DOCKERHUB_USER = 'abdullah21186'
        IMAGE_PREFIX   = "${DOCKERHUB_USER}/microshop"
        K8S_NAMESPACE  = 'microshop'
        COMPOSE_FILE   = 'docker-compose.test.yml'
    }

    stages {

        stage('Code Fetch') {
            steps {
                script {
                    def scmVars = checkout scm        // returns GIT_BRANCH, GIT_COMMIT, GIT_URL ...
                    env.GIT_BRANCH = scmVars.GIT_BRANCH
                    env.GIT_SHORT = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    env.IMAGE_TAG = "${env.BUILD_NUMBER}-${env.GIT_SHORT}"
                }
                sh '''
                    echo "================ Repository information ================"
                    git remote -v
                    echo "Current branch : ${GIT_BRANCH}"
                    echo "Commit         : $(git rev-parse HEAD)"
                    git log -1 --pretty=format:'Author         : %an <%ae>%nDate           : %ad%nMessage        : %s%n'
                    echo "================ Checkout status ================"
                    git status
                    echo "Image tag for this build: ${IMAGE_TAG}"
                    ls -la
                '''
            }
        }

        stage('Code Build') {
            steps {
                script {
                    // Each microservice is built inside a clean python:3.12 container (Docker as build agent)
                    def builds = [:]
                    SERVICES.each { svc ->
                        builds[svc] = {
                            docker.image('python:3.12-slim').inside('-e HOME=/tmp -e PIP_CACHE_DIR=/tmp/pip-cache') {
                                sh """
                                    cd services/${svc}
                                    echo "---- Building ${svc} ----"
                                    python -m venv .venv
                                    .venv/bin/pip install --quiet --upgrade pip
                                    .venv/bin/pip install --quiet -r requirements-dev.txt
                                    .venv/bin/pip check
                                    .venv/bin/python -m compileall -q -x '[.]venv' .
                                    echo "${svc}: dependencies resolved and sources compiled"
                                """
                            }
                        }
                    }
                    parallel builds
                }
            }
            post {
                failure { echo 'Build failed - later stages will not run.' }
            }
        }

        stage('Code Unit Testing') {
            steps {
                sh 'mkdir -p reports/unit'
                script {
                    SERVICES.each { svc ->
                        docker.image('python:3.12-slim').inside('-e HOME=/tmp') {
                            sh """
                                cd services/${svc}
                                .venv/bin/python -m pytest tests -v -p no:cacheprovider \
                                    --junitxml=${WORKSPACE}/reports/unit/${svc}-junit.xml
                            """
                        }
                    }
                }
            }
            post {
                always { junit testResults: 'reports/unit/*.xml', allowEmptyResults: false }
            }
        }

        stage('Docker Image Creation') {
            steps {
                script {
                    docker.withRegistry('https://index.docker.io/v1/', 'dockerhub-creds') {
                        SERVICES.each { svc ->
                            def image = docker.build("${IMAGE_PREFIX}-${svc}:${IMAGE_TAG}",
                                    "--build-arg APP_VERSION=${IMAGE_TAG} --label app=microshop services/${svc}")
                            image.push()              // <build>-<commit> tag
                            image.push('latest')      // moving tag
                        }
                    }
                }
                sh 'docker images --filter "reference=${IMAGE_PREFIX}-*"'
            }
        }

        stage('Functional Testing (Selenium)') {
            environment {
                HOST_UID = sh(script: 'id -u', returnStdout: true).trim()
                HOST_GID = sh(script: 'id -g', returnStdout: true).trim()
            }
            steps {
                sh '''
                    rm -rf reports/functional && mkdir -p reports/functional/screenshots
                    docker compose up -d --wait --quiet-pull postgres product-service order-service frontend selenium
                    docker compose ps
                    docker compose run --rm functional-tests
                '''
            }
            post {
                always {
                    junit testResults: 'reports/functional/junit.xml', allowEmptyResults: true
                    publishHTML(target: [reportName: 'Selenium Functional Test Report', reportDir: 'reports/functional',
                                         reportFiles: 'functional-report.html', keepAll: true, alwaysLinkToLastBuild: true,
                                         allowMissing: true])
                    archiveArtifacts artifacts: 'reports/functional/screenshots/*.png', allowEmptyArchive: true
                    sh 'docker compose logs --no-color --tail=40 frontend order-service product-service || true'
                    sh 'docker compose --profile tests down -v --remove-orphans || true'
                }
            }
        }

        stage('Kubernetes Deployment') {
            steps {
                sh '''
                    echo "Minikube cluster: $(minikube ip)"; kubectl get nodes -o wide
                    # render manifests with the image tag built in this run
                    rm -rf build/k8s && mkdir -p build/k8s && cp k8s/*.yaml build/k8s/
                    sed -i "s#\\(${IMAGE_PREFIX}-[a-z-]*\\):latest#\\1:${IMAGE_TAG}#g" build/k8s/*.yaml
                    grep -h "image:" build/k8s/*.yaml

                    kubectl apply -f build/k8s/
                    kubectl -n ${K8S_NAMESPACE} rollout status deploy/postgres --timeout=240s
                    for d in product-service order-service frontend; do
                        kubectl -n ${K8S_NAMESPACE} rollout status deploy/$d --timeout=300s
                    done
                    kubectl -n ${K8S_NAMESPACE} rollout history deploy/frontend | tail -5

                    echo "================ Deployed resources ================"
                    kubectl -n ${K8S_NAMESPACE} get deploy,rs,svc,hpa,pvc -o wide
                    kubectl get pv microshop-postgres-pv
                    kubectl -n ${K8S_NAMESPACE} get pods -o wide

                    echo "================ Verifying services ================"
                    APP=http://$(minikube ip):30080
                    curl -fsS $APP/health; echo
                    curl -fsS -o /dev/null -w "Frontend catalogue page: HTTP %{http_code}\\n" $APP/
                    kubectl -n ${K8S_NAMESPACE} run svc-check-${BUILD_NUMBER} --rm -i --restart=Never --quiet \
                        --image=curlimages/curl:8.11.0 -- sh -c \
                        'curl -fsS http://product-service:5001/health && echo && curl -fsS http://order-service:5002/health && echo && curl -fsS http://product-service:5001/products | head -c 300; echo'
                '''
            }
        }

        stage('Monitoring (Prometheus & Grafana)') {
            steps {
                sh '''
                    kubectl apply -f monitoring/00-namespace.yaml
                    kubectl -n monitoring create configmap grafana-dashboards \
                        --from-file=monitoring/dashboards/microshop-dashboard.json \
                        --dry-run=client -o yaml | kubectl apply -f -
                    kubectl apply -f monitoring/
                    # pick up config changes on re-runs
                    kubectl -n monitoring rollout restart deploy/prometheus deploy/grafana
                    for d in kube-state-metrics prometheus grafana; do
                        kubectl -n monitoring rollout status deploy/$d --timeout=300s
                    done
                    kubectl -n monitoring get deploy,svc,pods -o wide

                    IP=$(minikube ip)
                    sleep 30   # allow at least two scrape intervals
                    echo "================ Prometheus scrape targets ================"
                    curl -fsS http://$IP:30900/api/v1/targets | \
                        jq -r '.data.activeTargets[] | "\\(.labels.job)\\t\\(.labels.pod // .labels.instance)\\t\\(.health)"'
                    echo "================ Grafana ================"
                    curl -fsS http://$IP:30300/api/health; echo
                    curl -fsS -u admin:microshop-grafana "http://$IP:30300/api/search?query=MicroShop" | jq -r '.[].title'
                '''
            }
        }

        stage('Load Test & Autoscaling') {
            when { expression { return params.RUN_LOAD_TEST } }
            steps {
                sh '''
                    mkdir -p reports/perf
                    APP=http://$(minikube ip):30080
                    run_locust() {   # $1 = profile, $2 = report name
                        docker run --rm --network host --user "$(id -u):$(id -g)" \
                            -v "$WORKSPACE/load-testing:/mnt/locust:ro" -v "$WORKSPACE/reports/perf:/mnt/reports" \
                            -e LOAD_PROFILE=$1 -e DURATION_SECONDS=120 -e STAGE_SECONDS=75 \
                            locustio/locust:2.32.4 -f /mnt/locust/locustfile.py --headless --host "$APP" \
                            --csv /mnt/reports/$2 --csv-full-history --html /mnt/reports/$2.html --only-summary --exit-code-on-error 0
                    }
                    echo "########## Normal workload (10 users) ##########"
                    run_locust normal locust-normal
                    echo "########## Gradually increasing workload (5 -> 20 -> 40 -> 60 users) ##########"
                    scripts/record-scaling.sh 420 15 > reports/perf/hpa-scaling.log &
                    REC=$!
                    run_locust step locust-step
                    wait $REC || true
                    cat reports/perf/hpa-scaling.log
                    kubectl -n ${K8S_NAMESPACE} describe hpa frontend-hpa | tail -15
                '''
            }
            post {
                always {
                    archiveArtifacts artifacts: 'reports/perf/*', allowEmptyArchive: true
                    publishHTML(target: [reportName: 'Locust Load Test Report', reportDir: 'reports/perf',
                                         reportFiles: 'locust-normal.html,locust-step.html', keepAll: true,
                                         alwaysLinkToLastBuild: true, allowMissing: true])
                }
            }
        }

        stage('Cleanup') {
            steps {
                echo "Application and monitoring stay up for ${params.CLEANUP_DELAY_MINUTES} minute(s) for verification..."
                sleep(time: params.CLEANUP_DELAY_MINUTES.toInteger(), unit: 'MINUTES')
                sh '''
                    echo "---- Removing application containers ----"
                    docker compose --profile tests down -v --remove-orphans || true
                    docker ps -aq --filter "label=app=microshop" | xargs -r docker rm -f
                    echo "---- Removing locally built application images ----"
                    docker images -q --filter "reference=${IMAGE_PREFIX}-*" | sort -u | xargs -r docker rmi -f
                    docker image prune -f

                    echo "---- Removing Kubernetes application resources ----"
                    kubectl delete -f build/k8s/07-hpa.yaml --ignore-not-found
                    kubectl delete -f build/k8s/06-frontend.yaml -f build/k8s/05-order-service.yaml \
                                   -f build/k8s/04-product-service.yaml -f build/k8s/03-postgres.yaml --ignore-not-found --wait=true
                    kubectl delete -f build/k8s/02-postgres-storage.yaml --ignore-not-found --wait=true
                    kubectl delete -f build/k8s/01-config.yaml -f build/k8s/00-namespace.yaml --ignore-not-found --wait=true
                    minikube ssh -- sudo rm -rf /data/microshop-postgres || true

                    echo "---- Removing Prometheus & Grafana ----"
                    kubectl delete -f monitoring/ --ignore-not-found --wait=true

                    echo "---- Remaining state ----"
                    kubectl get ns
                    kubectl get pv
                    docker ps -a --filter "label=app=microshop"
                    docker images --filter "reference=${IMAGE_PREFIX}-*"
                '''
            }
        }
    }

    post {
        success { echo "Pipeline succeeded - images ${IMAGE_PREFIX}-*:${env.IMAGE_TAG}" }
        failure { echo 'Pipeline failed - subsequent stages were skipped. Check the failing stage log.' }
        always  { sh 'docker compose --profile tests down -v --remove-orphans || true' }
    }
}

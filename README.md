# MicroShop - Automated, Scalable and Resilient Microservices CI/CD

A small e-commerce application made of three interdependent Python/Flask microservices and a PostgreSQL
database, delivered end-to-end by a Jenkins pipeline to a Minikube Kubernetes cluster on AWS EC2 and
monitored with Prometheus and Grafana.

```
            Browser / Selenium / Locust
                       |
                 NodePort :30080
                       v
              +-----------------+   HTTP    +-------------------+
              |    frontend     |---------->|   order-service   |
              | (web UI, HPA)   |           |   (orders API)    |
              +-----------------+           +-------------------+
                       | HTTP                  | HTTP (reserve stock)
                       v                       v
              +-----------------------------------------------+
              |          product-service (catalogue, HPA)      |
              +-----------------------------------------------+
                       |                       |
                       v                       v
              +-----------------------------------------------+
              |   PostgreSQL 16  (PV + PVC, hostPath volume)   |
              +-----------------------------------------------+
   Prometheus scrapes /metrics of every pod + cAdvisor + kube-state-metrics -> Grafana dashboard
```

| Component | Path | Port | Purpose |
|-----------|------|------|---------|
| frontend | `services/frontend` | 5000 | Server-rendered storefront; calls product- and order-service |
| product-service | `services/product-service` | 5001 | Catalogue, stock reservation, bulk price quotes |
| order-service | `services/order-service` | 5002 | Places orders (reserves stock via product-service) |
| PostgreSQL | `k8s/03-postgres.yaml` | 5432 | Persistent storage (PV/PVC) |

## Repository layout

```
Jenkinsfile                 CI/CD pipeline (9 stages)
docker-compose.test.yml     Ephemeral environment for Selenium functional tests
services/*/                 Microservice source, Dockerfile, pytest unit tests
tests/functional/           Selenium WebDriver end-to-end tests
k8s/                        Namespace, ConfigMap/Secret, PV/PVC, Deployments, Services, HPA
monitoring/                 Prometheus (RBAC, config, deployment), kube-state-metrics, Grafana + dashboard
load-testing/locustfile.py  Locust workloads (normal / high / gradually increasing)
scripts/                    Scaling recorder, availability probe, fault-tolerance demo
infra/                      CloudFormation (EC2), host bootstrap, Jenkins plugins + JCasC
```

## Docker images

* `docker.io/abdullah21186/microshop-frontend`
* `docker.io/abdullah21186/microshop-product-service`
* `docker.io/abdullah21186/microshop-order-service`

Tags: `<build-number>-<git-sha>` and `latest`.

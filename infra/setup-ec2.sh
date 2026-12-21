#!/usr/bin/env bash
# Bootstraps the lab EC2 host (Ubuntu 24.04):
#   Docker + Compose, Jenkins (LTS, configured as code), kubectl, Minikube (+metrics-server)
# Usage: sudo PUBLIC_IP=<eip> bash setup-ec2.sh
# Secrets are read from /etc/jenkins/jenkins-secrets.env (created separately, never committed).
set -euo pipefail
PUBLIC_IP="${PUBLIC_IP:?set PUBLIC_IP}"
export DEBIAN_FRONTEND=noninteractive

echo "==> 1. Swap (4 GiB) - the free-tier m7i-flex.large has 8 GiB RAM"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "==> 2. Base packages"
apt-get update -y
apt-get install -y ca-certificates curl gnupg git jq unzip conntrack fontconfig openjdk-21-jre-headless

echo "==> 3. Docker Engine + Compose plugin"
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
usermod -aG docker ubuntu

echo "==> 4. Jenkins LTS"
curl -fsSL https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key -o /etc/apt/keyrings/jenkins-keyring.asc
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" \
  > /etc/apt/sources.list.d/jenkins.list
apt-get update -y
apt-get install -y jenkins
systemctl stop jenkins
usermod -aG docker jenkins

echo "==> 5. kubectl + Minikube"
KVER=$(curl -fsSL https://dl.k8s.io/release/stable.txt)
curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KVER}/bin/linux/amd64/kubectl"
chmod +x /usr/local/bin/kubectl
curl -fsSLo /usr/local/bin/minikube https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
chmod +x /usr/local/bin/minikube

echo "==> 6. Jenkins plugins (Git, Pipeline, Docker Pipeline, GitHub, JUnit, HTML Publisher, JCasC ...)"
PM_VER=2.13.2
curl -fsSLo /opt/jenkins-plugin-manager.jar \
  "https://github.com/jenkinsci/plugin-installation-manager-tool/releases/download/${PM_VER}/jenkins-plugin-manager-${PM_VER}.jar"
java -jar /opt/jenkins-plugin-manager.jar --war /usr/share/java/jenkins.war \
  --plugin-download-directory /var/lib/jenkins/plugins --plugin-file /tmp/lab/plugins.txt
chown -R jenkins:jenkins /var/lib/jenkins/plugins

echo "==> 7. Jenkins Configuration-as-Code + systemd overrides"
install -d -o jenkins -g jenkins /var/lib/jenkins/casc
sed "s#__PUBLIC_IP__#${PUBLIC_IP}#g" /tmp/lab/jenkins-casc.yaml > /var/lib/jenkins/casc/jenkins.yaml
chown jenkins:jenkins /var/lib/jenkins/casc/jenkins.yaml
install -d /etc/systemd/system/jenkins.service.d
cat > /etc/systemd/system/jenkins.service.d/override.conf <<'EOF'
[Service]
# skip the setup wizard, allow pytest-html/locust reports to render, cap heap on the 8 GiB host
Environment="JAVA_OPTS=-Djava.awt.headless=true -Djenkins.install.runSetupWizard=false -Dhudson.model.DirectoryBrowserSupport.CSP= -Xmx1g"
Environment="CASC_JENKINS_CONFIG=/var/lib/jenkins/casc/jenkins.yaml"
EnvironmentFile=/etc/jenkins/jenkins-secrets.env
TimeoutStartSec=600
EOF

echo "==> 8. Minikube cluster (runs as the jenkins user so pipelines own the kubeconfig)"
sudo -u jenkins -H minikube start --driver=docker --cpus=2 --memory=4600mb --disk-size=15g --embed-certs
sudo -u jenkins -H minikube addons enable metrics-server
# give the ubuntu user the same kubeconfig for manual demos
install -d -o ubuntu -g ubuntu /home/ubuntu/.kube
cp /var/lib/jenkins/.kube/config /home/ubuntu/.kube/config && chown ubuntu:ubuntu /home/ubuntu/.kube/config

echo "==> 9. Start Jenkins"
systemctl daemon-reload
systemctl enable --now jenkins
for i in $(seq 1 60); do
  curl -s -o /dev/null -w '%{http_code}' http://localhost:8080/login | grep -q 200 && break; sleep 5
done
echo "Jenkins is up on http://${PUBLIC_IP}:8080"
docker --version; docker compose version; kubectl version --client; minikube version | head -1; java -version 2>&1 | head -1

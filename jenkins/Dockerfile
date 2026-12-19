# Jenkins LTS + tools for the Project 5 pipeline:
#   git (checkout from GitHub), Docker CLI (builds images in the Minikube Docker daemon),
#   Python + pytest (tests), kubectl (deploy to the p5 cluster)
FROM docker:29-cli AS dockercli

FROM jenkins/jenkins:lts
USER root
ARG KUBECTL_VERSION=v1.34.0
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv curl ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
 && chmod +x /usr/local/bin/kubectl
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY requirements-ci.txt /tmp/requirements-ci.txt
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements-ci.txt

USER jenkins
# no setup wizard; the pipeline job (Jenkinsfile from GitHub) is created at start-up
ENV JAVA_OPTS="-Xmx512m -Djenkins.install.runSetupWizard=false"
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY init.groovy.d/ /usr/share/jenkins/ref/init.groovy.d/

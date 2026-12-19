<#
  Build and start Jenkins in Docker (container p5-jenkins) on the Minikube network "p5".

  - UI only on this computer: http://127.0.0.1:8095 (no setup wizard, no login: local demo only)
  - kubeconfig + Docker TLS certs of the p5 cluster are copied to D:\p5-data\jenkins (OUTSIDE the
    repository: they contain private keys) and mounted read-only
  - the job "p5-llm-deployment" is created at start-up; its Jenkinsfile comes from GitHub

  Usage: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\jenkins.ps1 [-Rebuild]
#>
param([switch] $Rebuild, [string] $Secrets = 'D:\p5-data\jenkins')
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'env.ps1')

if ($Rebuild -or -not (docker images -q p5-jenkins:local)) {
    docker build -t p5-jenkins:local (Join-Path $project 'jenkins')
    if ($LASTEXITCODE) { throw 'docker build failed' }
}

$kube = Join-Path $Secrets 'kube'; $certs = Join-Path $Secrets 'docker-certs'
New-Item -ItemType Directory -Force $kube, $certs | Out-Null
$ip = (minikube ip -p p5).Trim()
$cfg = (kubectl config view --minify --flatten --context p5) -join "`n"
$cfg = $cfg -replace 'server: https://127\.0\.0\.1:\d+', "server: https://${ip}:8443"
[IO.File]::WriteAllText((Join-Path $kube 'config'), $cfg + "`n")
foreach ($f in 'ca.pem', 'cert.pem', 'key.pem') {
    Copy-Item (Join-Path $env:MINIKUBE_HOME ".minikube\certs\$f") $certs -Force
}

if (docker ps -a --format '{{.Names}}' | Select-String -SimpleMatch -Quiet 'p5-jenkins') { docker rm -f p5-jenkins | Out-Null }
docker run -d --name p5-jenkins --restart unless-stopped `
    --network p5 --memory 1536m `
    -p 127.0.0.1:8095:8080 `
    -e P5_NODE_IP=$ip `
    -v p5-jenkins-home:/var/jenkins_home `
    -v "${kube}:/var/jenkins_home/.kube:ro" `
    -v "${certs}:/var/jenkins_home/.docker-p5:ro" `
    p5-jenkins:local | Out-Null
if ($LASTEXITCODE) { throw 'docker run failed' }

Write-Host 'Waiting for Jenkins ...'
for ($i = 0; $i -lt 60; $i++) {
    try { if ((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8095/login -TimeoutSec 5).StatusCode -eq 200) { break } } catch { }
    Start-Sleep 5
}
docker exec p5-jenkins kubectl get nodes
Write-Host 'Jenkins is up: http://127.0.0.1:8095/job/p5-llm-deployment/'

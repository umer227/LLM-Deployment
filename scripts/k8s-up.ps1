<#
  Create / start the Minikube cluster of Project 5 (profile "p5", own MINIKUBE_HOME + KUBECONFIG on D:).
  Usage: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\k8s-up.ps1
#>
param([string] $Memory = '5600mb', [int] $Cpus = 4)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1')

minikube start -p p5 --driver=docker --cpus=$Cpus --memory=$Memory --disk-size=25g `
    --kubernetes-version=v1.34.0 --container-runtime=docker --addons=registry --addons=metrics-server
if ($LASTEXITCODE) { throw 'minikube start failed' }
minikube status -p p5
kubectl get nodes -o wide

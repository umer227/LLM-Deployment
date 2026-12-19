# Dot-source in a PowerShell window before any minikube/kubectl command of Project 5:
#   . .\scripts\env.ps1
# Uses an own minikube home + kubeconfig, so the old clusters (profile "mlops" in D:\mlproject\minikube)
# and ~/.kube/config are never touched.
$env:MINIKUBE_HOME = 'D:\p5-data\minikube'
$env:KUBECONFIG    = 'D:\p5-data\kube\config'
$env:HF_HOME       = 'D:\Mlops project 5\.cache\hf'
$env:PIP_CACHE_DIR = 'D:\Mlops project 5\.cache\pip'
$env:MLFLOW_TRACKING_URI = 'http://127.0.0.1:5050'
New-Item -ItemType Directory -Force $env:MINIKUBE_HOME, (Split-Path $env:KUBECONFIG) | Out-Null

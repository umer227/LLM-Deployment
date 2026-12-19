<#
  Copy what the cluster needs but what must not be in an image or in git onto the p5 node:
    /data/p5-models  <- Qwen2.5-1.5B-Instruct GGUF Q4_K_M (.cache\models, 1.1 GB)
    /data/p5-mlflow  <- MLflow DB + artifacts (experiments, registered model) from .\mlflow-data
  The minikube node of profile "p5" is the Docker container "p5".
  Usage: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\k8s-seed.ps1 [-SkipModels]
#>
param([switch] $SkipModels)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent

docker exec p5 mkdir -p /data/p5-models /data/p5-mlflow
if (-not $SkipModels) {
    docker cp (Join-Path $project '.cache\models\Qwen2.5-1.5B-Instruct-GGUF') p5:/data/p5-models/
    if ($LASTEXITCODE) { throw 'copy of model weights failed' }
}
docker cp (Join-Path $project 'mlflow-data\.') p5:/data/p5-mlflow/
if ($LASTEXITCODE) { throw 'copy of MLflow data failed' }
docker exec p5 sh -c 'chmod -R a+rwX /data/p5-mlflow /data/p5-models && du -sh /data/p5-models /data/p5-mlflow'

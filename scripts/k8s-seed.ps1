<#
  Copy what the cluster needs but what must not be in an image or in git onto the p5 node:
    /data/p5-models  <- Qwen2.5-1.5B-Instruct GGUF Q4_K_M (.cache\models, 1.1 GB)
    /data/p5-mlflow  <- MLflow DB + artifacts (experiments, registered model) from .\mlflow-data
  The minikube node of profile "p5" is the Docker container "p5".
  'docker cp' into the node returned exit code 0 but wrote nothing (Docker 29 + minikube mounts), so
  the files are streamed as a tar archive through 'docker exec' (cmd.exe pipes are binary-safe).
  Usage: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\k8s-seed.ps1 [-SkipModels]
#>
param([switch] $SkipModels)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent

function Copy-ToNode([string] $src, [string] $dest, [string] $exclude = '') {
    $ex = if ($exclude) { "--exclude=$exclude" } else { '' }
    cmd /c "tar -cf - $ex -C `"$src`" . | docker exec -i p5 tar -xf - -C $dest"
    if ($LASTEXITCODE) { throw "copy of $src failed" }
}

docker exec p5 mkdir -p /data/p5-models/Qwen2.5-1.5B-Instruct-GGUF /data/p5-mlflow
if (-not $SkipModels) {
    Copy-ToNode (Join-Path $project '.cache\models\Qwen2.5-1.5B-Instruct-GGUF') '/data/p5-models/Qwen2.5-1.5B-Instruct-GGUF' '.cache'
}
Copy-ToNode (Join-Path $project 'mlflow-data') '/data/p5-mlflow'
docker exec p5 sh -c 'chmod -R a+rwX /data/p5-mlflow /data/p5-models && du -sh /data/p5-models /data/p5-mlflow && ls -la /data/p5-models/Qwen2.5-1.5B-Instruct-GGUF'

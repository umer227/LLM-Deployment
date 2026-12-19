<#
  Saves a screenshot of a web page (Kubeflow / MLflow UI) with headless Microsoft Edge.
  Uses a throw-away browser profile, so the normal Edge profile is not touched.

  .\capture_web.ps1 -Name fig12_kfp_ui -Url 'http://localhost:8080/#/pipelines'
#>
param(
    [Parameter(Mandatory)] [string] $Name,
    [Parameter(Mandatory)] [string] $Url,
    [int] $Width = 1440,
    [int] $Height = 860,
    [int] $WaitMs = 12000,
    [string] $OutDir = ''
)
$ErrorActionPreference = 'Stop'
if (-not $OutDir) { $OutDir = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\screenshots' }
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw 'Microsoft Edge not found' }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$png = Join-Path (Resolve-Path $OutDir).Path "$Name.png"
$profileDir = Join-Path $env:TEMP "edge-capture-profile"
Remove-Item $png -ErrorAction SilentlyContinue

$args = @(
    '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
    '--no-default-browser-check', "--user-data-dir=$profileDir",
    "--window-size=$Width,$Height", "--virtual-time-budget=$WaitMs",
    "--screenshot=$png", $Url
)
$p = Start-Process -FilePath $edge -ArgumentList $args -PassThru -WindowStyle Hidden
if (-not $p.WaitForExit(90000)) { $p | Stop-Process -Force; throw "Edge timed out: $Url" }
if (-not (Test-Path $png)) { throw "No screenshot written for $Url" }
Write-Output $png

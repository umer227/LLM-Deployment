<#
  Runs commands in a real Windows PowerShell console window and saves a
  screenshot of that window as PNG (for the assignment report).

  Example:
    .\capture.ps1 -Name fig01_versions -Commands 'docker --version','minikube version'
    powershell -NoProfile -ExecutionPolicy Bypass -File capture.ps1 -Name fig01 -CommandsFile cmds.txt
#>
param(
    [Parameter(Mandatory)] [string]   $Name,
    [string[]] $Commands = @(),
    [string]   $CommandsFile = '',      # one command per line (robust with powershell -File)
    [string] $Cwd = 'D:\Mlops project 5',
    [int]    $Cols = 140,
    [int]    $Rows = 36,
    [int]    $TimeoutSec = 1800,
    [string] $OutDir = ''
)

$ErrorActionPreference = 'Stop'
if ($CommandsFile) { $Commands = @(Get-Content -LiteralPath $CommandsFile -Encoding UTF8 | Where-Object { $_.Trim() }) }
if (-not $Commands) { throw 'no commands' }
if (-not $OutDir) { $OutDir = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\screenshots' }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
$work   = Join-Path $env:TEMP "capture_$Name"
New-Item -ItemType Directory -Force $work | Out-Null
$marker = Join-Path $work 'done.txt'
Remove-Item $marker -ErrorAction SilentlyContinue

# ---- build the script that the visible console will run -------------------
$sb = New-Object System.Text.StringBuilder
[void]$sb.AppendLine('$ErrorActionPreference = "Continue"')
[void]$sb.AppendLine('$Host.UI.RawUI.WindowTitle = "Windows PowerShell"')
[void]$sb.AppendLine('$Host.UI.RawUI.BackgroundColor = "Black"; $Host.UI.RawUI.ForegroundColor = "Gray"; Clear-Host')
[void]$sb.AppendLine("try { `$Host.UI.RawUI.BufferSize = New-Object Management.Automation.Host.Size($Cols, 5000) } catch {}")
[void]$sb.AppendLine("try { `$Host.UI.RawUI.WindowSize = New-Object Management.Automation.Host.Size($Cols, $Rows) } catch {}")
[void]$sb.AppendLine("Set-Location -LiteralPath '$Cwd'")
# Terraform's ANSI colour reset paints blue bands in the classic console: disable colour.
foreach ($tfCmd in 'init','validate','plan','apply','show','output','destroy') {
    [void]$sb.AppendLine("`$env:TF_CLI_ARGS_$tfCmd = '-no-color'")
}
foreach ($c in $Commands) {
    $shown = $c.Replace('"', '`"').Replace('$', '`$')
    [void]$sb.AppendLine("Write-Host -NoNewline (`"PS `" + (Get-Location).Path + `"> `"); Write-Host `"$shown`"")
    if ($c -match '^\s*\$\w+\s*=') { [void]$sb.AppendLine($c) }   # assignment: keep the value
    else { [void]$sb.AppendLine($c + ' | Out-Host') }
}
[void]$sb.AppendLine('Write-Host ""; Write-Host -NoNewline ("PS " + (Get-Location).Path + "> ")')
[void]$sb.AppendLine("Set-Content -LiteralPath '$marker' -Value done")
[void]$sb.AppendLine('Start-Sleep -Seconds 600')
$runner = Join-Path $work 'run.ps1'
Set-Content -LiteralPath $runner -Value $sb.ToString() -Encoding UTF8

# ---- window capture helper -------------------------------------------------
if (-not ('WinCap' -as [type])) {
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class WinCap {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int attr, out RECT r, int size);
    public static void Save(IntPtr h, string path) {
        RECT w; GetWindowRect(h, out w);
        RECT f; bool hasF = DwmGetWindowAttribute(h, 9, out f, Marshal.SizeOf(typeof(RECT))) == 0;
        int W = w.R - w.L, H = w.B - w.T;
        using (var bmp = new Bitmap(W, H, PixelFormat.Format32bppArgb)) {
            using (var g = Graphics.FromImage(bmp)) {
                IntPtr hdc = g.GetHdc();
                PrintWindow(h, hdc, 2);
                g.ReleaseHdc(hdc);
            }
            Rectangle crop = hasF
                ? new Rectangle(f.L - w.L, f.T - w.T, f.R - f.L, f.B - f.T)
                : new Rectangle(0, 0, W, H);
            using (var outBmp = bmp.Clone(crop, bmp.PixelFormat)) outBmp.Save(path, ImageFormat.Png);
        }
    }
}
'@
}
[void][WinCap]::SetProcessDPIAware()

# ---- run it in a real console window --------------------------------------
$p = Start-Process powershell.exe -PassThru -WindowStyle Normal `
        -ArgumentList '-NoLogo', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$runner`""
$deadline = (Get-Date).AddSeconds($TimeoutSec)
while (-not (Test-Path $marker)) {
    if ((Get-Date) -gt $deadline) { $p | Stop-Process -Force; throw "Timed out: $Name" }
    if ($p.HasExited) { throw "Console exited early: $Name" }
    Start-Sleep -Milliseconds 500
}
Start-Sleep -Milliseconds 800
$p.Refresh()
$h = $p.MainWindowHandle
[void][WinCap]::ShowWindow($h, 9)   # restore if minimised
Start-Sleep -Milliseconds 400
$png = Join-Path $OutDir "$Name.png"
[WinCap]::Save($h, $png)
$p | Stop-Process -Force
Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
Write-Output $png

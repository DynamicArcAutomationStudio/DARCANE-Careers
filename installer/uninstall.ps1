<#
.SYNOPSIS
    Removes DArcane Careers that was installed with install.ps1. Your files in %USERPROFILE%\DarcaneCareers are kept.
#>
$ErrorActionPreference = "Continue"
$AppRoot = Join-Path $env:LOCALAPPDATA "DarcaneCareers"
$DataDir = Join-Path $env:USERPROFILE "DarcaneCareers"
$StartMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "DArcane Careers"

Write-Host "This removes the DArcane Careers program, its Start menu items and its daily run."
Write-Host "Your tracker, sites list and settings in $DataDir are KEPT."
$answer = Read-Host "Continue? (y/n)"
if ($answer -notmatch "^(y|yes)$") { Write-Host "Nothing was removed."; exit 0 }

schtasks /Delete /TN DarcaneCareers /F 2>$null | Out-Null
if (Test-Path $StartMenu) { Remove-Item -Recurse -Force $StartMenu }
Set-Location $env:USERPROFILE
if (Test-Path $AppRoot) { Remove-Item -Recurse -Force $AppRoot }
Write-Host "DArcane Careers has been removed. Your files are still in $DataDir; delete that folder yourself if you no longer need them."
Read-Host "Press Enter to close"

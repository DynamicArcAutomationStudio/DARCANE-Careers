<#
.SYNOPSIS
    Installs or updates DArcane Careers for the current Windows user. No administrator rights needed.

.DESCRIPTION
    - Needs Python 3.11 or newer: https://www.python.org/downloads/
    - The program goes to   %LOCALAPPDATA%\DarcaneCareers   (replaced on every update)
    - Your files go to      %USERPROFILE%\DarcaneCareers    (never touched by updates or uninstall)
    - Adds a "DArcane Careers" folder to the Start menu: Setup, Run now, My DArcane Careers files, Uninstall
    - Runs DArcane Careers Setup at the end, unless -NoSetup is given

    Run it again at any time to update to the newest version.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1

.EXAMPLE
    # install from a downloaded copy instead of from GitHub (offline)
    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Source C:\Downloads\DArcane-Careers-main
#>
param(
    [string]$Version = "latest",
    [string]$Source = "",
    [switch]$NoSetup
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # makes downloads much faster in Windows PowerShell 5
$Repo = "DynamicArcAutomationStudio/DArcane-Careers"
$AppRoot = Join-Path $env:LOCALAPPDATA "DarcaneCareers"
$AppDir = Join-Path $AppRoot "app"
$Venv = Join-Path $AppRoot "venv"
$DataDir = Join-Path $env:USERPROFILE "DarcaneCareers"
$StartMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "DArcane Careers"

function Say([string]$Text) { Write-Host $Text }
function Step([string]$Text) { Write-Host ""; Write-Host "== $Text" -ForegroundColor Cyan }
function Fail([string]$Text) {
    Write-Host ""
    Write-Host "DArcane Careers was not installed." -ForegroundColor Red
    Write-Host $Text
    Write-Host "The user guide's Troubleshooting section explains the common messages."
    exit 1
}

# --------------------------------------------------------------------------- 1. Python
function Find-Python {
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) { $candidates += , @("py", "-3") }
    if (Get-Command python -ErrorAction SilentlyContinue) { $candidates += , @("python") }
    if (Get-Command python3 -ErrorAction SilentlyContinue) { $candidates += , @("python3") }
    foreach ($c in $candidates) {
        $exe = $c[0]
        $pre = @()
        if ($c.Count -gt 1) { $pre = @($c[1..($c.Count - 1)]) }
        try {
            $out = & $exe @pre -c "import sys; print(sys.executable); print('%d.%d' % sys.version_info[:2])" 2>$null
        } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $out -and $out.Count -ge 2) {
            if ([version]$out[1] -ge [version]"3.11") { return $out[0] }
            Say "Found Python $($out[1]) at $($out[0]), but DArcane Careers needs 3.11 or newer."
        }
    }
    return $null
}

Step "Checking for Python 3.11 or newer"
$SystemPython = Find-Python
if (-not $SystemPython) {
    Fail ("Python 3.11 or newer was not found.`n" +
          "1. Install it from https://www.python.org/downloads/  (tick 'Add python.exe to PATH').`n" +
          "2. Close this window, open a new one, and run the installer again.")
}
Say "Using $SystemPython"

# --------------------------------------------------------------------------- 2. Program files
function Get-SourceFolder {
    if ($Source) {
        if (Test-Path $Source -PathType Leaf) { return Expand-Zip $Source }
        return (Resolve-Path $Source).Path
    }
    if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "..\app\jobhunt.py"))) {
        return (Resolve-Path (Join-Path $PSScriptRoot "..")).Path   # running from a downloaded copy
    }
    if ($Repo -like "__*") { Fail "This copy of the installer has no GitHub address. Use -Source with a downloaded copy." }
    $zipUrl = $null
    if ($Version -eq "latest") {
        try {
            $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" -Headers @{ "User-Agent" = "darcane-careers-installer" }
            $zipUrl = "https://github.com/$Repo/archive/refs/tags/$($rel.tag_name).zip"
            Say "Newest version: $($rel.tag_name)"
        } catch {
            Say "No published release found; using the newest code from the main branch."
            $zipUrl = "https://github.com/$Repo/archive/refs/heads/main.zip"
        }
    } else {
        $zipUrl = "https://github.com/$Repo/archive/refs/tags/$Version.zip"
    }
    $zip = Join-Path $env:TEMP "darcane-careers-download.zip"
    Say "Downloading $zipUrl"
    try { Invoke-WebRequest -Uri $zipUrl -OutFile $zip -UseBasicParsing }
    catch { Fail "The download failed: $($_.Exception.Message)`nCheck your internet connection, or download the code yourself and use -Source." }
    return Expand-Zip $zip
}

function Expand-Zip([string]$Zip) {
    $dest = Join-Path $env:TEMP ("darcane-careers-src-" + [guid]::NewGuid().ToString("N"))
    Expand-Archive -Path $Zip -DestinationPath $dest -Force
    $inner = Get-ChildItem $dest -Directory | Where-Object { Test-Path (Join-Path $_.FullName "app\jobhunt.py") } | Select-Object -First 1
    if ($inner) { return $inner.FullName }
    if (Test-Path (Join-Path $dest "app\jobhunt.py")) { return $dest }
    Fail "The downloaded file does not contain DArcane Careers (no app\jobhunt.py inside)."
}

Step "Getting the DArcane Careers program files"
$Src = Get-SourceFolder
New-Item -ItemType Directory -Force -Path $AppRoot | Out-Null
if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
Copy-Item -Recurse -Force (Join-Path $Src "app") $AppDir
Copy-Item -Force (Join-Path $Src "requirements.txt") $AppRoot
Copy-Item -Force (Join-Path $Src "LICENSE") $AppRoot
Copy-Item -Force (Join-Path $Src "installer\uninstall.ps1") $AppRoot
Say "Program files are in $AppDir"

# --------------------------------------------------------------------------- 3. Libraries
# A private Python environment (venv) keeps the app's libraries apart from anything else.
# Some company PCs block programs started from user folders; then we fall back to installing
# the libraries for the current user with the main Python, which those PCs usually allow.
Step "Installing the libraries DArcane Careers uses (first time: a minute or two)"
$RunPython = $null
try {
    if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) { & $SystemPython -m venv $Venv 2>&1 | Out-Null }
    $venvPython = Join-Path $Venv "Scripts\python.exe"
    $probe = & $venvPython -c "print('ok')" 2>$null
    if ($LASTEXITCODE -eq 0 -and $probe -eq "ok") { $RunPython = $venvPython }
} catch { }
$pipArgs = @("-m", "pip", "install", "--disable-pip-version-check", "--upgrade", "-r", (Join-Path $AppRoot "requirements.txt"))
if ($RunPython) {
    & $RunPython @pipArgs
} else {
    Say "A private environment could not run on this PC (often a company security policy)."
    Say "Installing the libraries for your user account instead."
    $RunPython = $SystemPython
    & $RunPython @pipArgs --user
}
if ($LASTEXITCODE -ne 0) { Fail "Installing the libraries failed. The messages above say why (often no internet or a proxy)." }
Set-Content -Path (Join-Path $AppRoot "python-path.txt") -Value $RunPython -Encoding UTF8

# --------------------------------------------------------------------------- 4. Start menu
Step "Adding DArcane Careers to the Start menu"
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
New-Item -ItemType Directory -Force -Path $StartMenu | Out-Null
$shell = New-Object -ComObject WScript.Shell
$Icon = Join-Path $AppDir "assets\darcane.ico"
function Add-Shortcut([string]$Name, [string]$Target, [string]$Arguments, [string]$Description, [switch]$Badge) {
    $lnk = $shell.CreateShortcut((Join-Path $StartMenu "$Name.lnk"))
    $lnk.TargetPath = $Target
    $lnk.Arguments = $Arguments
    $lnk.WorkingDirectory = $DataDir
    $lnk.Description = $Description
    if ($Badge -and (Test-Path $Icon)) { $lnk.IconLocation = "$Icon,0" }
    $lnk.Save()
}
$script = Join-Path $AppDir "jobhunt.py"
# Setup opens a window, so it starts with pythonw.exe (no console) when this Python can show windows (Tk).
$RunPythonW = Join-Path (Split-Path $RunPython) "pythonw.exe"
$hasTk = $false
try {
    & $RunPython -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('_tkinter') else 1)"
    $hasTk = ($LASTEXITCODE -eq 0)
} catch { }
if ($hasTk -and (Test-Path $RunPythonW)) {
    Add-Shortcut "DArcane Careers Setup" $RunPythonW "`"$script`" setup" "Change what DArcane Careers looks for" -Badge
} else {
    Say "This Python has no Tk, so Setup will ask its questions in a console window."
    Say "For the Setup window, reinstall Python from python.org with 'tcl/tk and IDLE' ticked."
    Add-Shortcut "DArcane Careers Setup" $RunPython "`"$script`" --pause setup" "Change what DArcane Careers looks for" -Badge
}
Add-Shortcut "DArcane Careers Run now" $RunPython "`"$script`" --pause run" "Check all career sites now" -Badge
Add-Shortcut "My DArcane Careers files" "$env:WINDIR\explorer.exe" "`"$DataDir`"" "Your tracker, sites list and settings"
Add-Shortcut "Uninstall DArcane Careers" "powershell.exe" "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $AppRoot 'uninstall.ps1')`"" "Remove the program (keeps your files)"

# --------------------------------------------------------------------------- 5. Done
$ver = & $RunPython $script --version
Step "$ver is installed"
Say "Start menu: DArcane Careers > DArcane Careers Setup / DArcane Careers Run now / My DArcane Careers files"
Say "Your files: $DataDir"
if (-not $NoSetup) {
    Say ""
    Say "Starting DArcane Careers Setup..."
    & $RunPython $script setup
}

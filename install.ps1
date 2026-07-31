$ErrorActionPreference = "Stop"
$NexusVersion = "0.5.0-alpha.32"
$NexusPackageVersion = "0.5.0a32"
$SourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $SourceDir

Write-Host ""
Write-Host "◆ NEXUS // INSTALL $NexusVersion · WINDOWS" -ForegroundColor Magenta
Write-Host ""
Write-Host "01 PACKAGE // VERIFYING" -ForegroundColor Cyan
Write-Host "   Account, provider, and workspace choices are configured inside NEXUS on first launch."

$PythonCommand = Get-Command py -ErrorAction SilentlyContinue
if ($PythonCommand) {
    $PythonExe = $PythonCommand.Source
    $PythonArgs = @("-3")
} else {
    $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PythonCommand) {
        throw "Python 3.11 or newer is required."
    }
    $PythonExe = $PythonCommand.Source
    $PythonArgs = @()
}

& $PythonExe @PythonArgs -c "import sys; assert sys.version_info >= (3,11), 'NEXUS requires Python 3.11 or newer'; print('02 ENVIRONMENT // PYTHON ' + sys.version.split()[0] + ' READY')"
if ($LASTEXITCODE -ne 0) { throw "Python version check failed." }

$Machine = $env:PROCESSOR_ARCHITECTURE.ToLowerInvariant()
switch ($Machine) {
    "amd64" { $Arch = "amd64" }
    "arm64" { $Arch = "arm64" }
    default { throw "Unsupported Windows architecture: $Machine" }
}

$Wheel = Join-Path $SourceDir "wheels\nexus_termux_agent-$NexusPackageVersion-py3-none-any.whl"
$Native = Join-Path $SourceDir "bin\nexus-ui-windows-$Arch.exe"
if (-not (Test-Path $Wheel -PathType Leaf)) { throw "Bundled wheel is missing: $Wheel" }
if (-not (Test-Path $Native -PathType Leaf)) { throw "Bundled native interface is missing: $Native" }

$NexusRoot = if ($env:NEXUS_HOME) { $env:NEXUS_HOME } else { Join-Path $env:USERPROFILE ".nexus" }
$VenvRoot = Join-Path $NexusRoot "venvs"
$Stamp = Get-Date -Format "yyyyMMddTHHmmss"
$NewVenv = Join-Path $VenvRoot "$NexusVersion-$Stamp-$PID"
$InstallBin = if ($env:NEXUS_INSTALL_BIN) { $env:NEXUS_INSTALL_BIN } else { Join-Path $env:USERPROFILE ".local\bin" }
$Launcher = Join-Path $InstallBin "nexus.cmd"

New-Item -ItemType Directory -Force -Path $VenvRoot, $InstallBin | Out-Null
try {
    Write-Host "03 RUNTIME // STAGING" -ForegroundColor Cyan
    & $PythonExe @PythonArgs -m venv --system-site-packages $NewVenv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the NEXUS runtime." }
    $StagePython = Join-Path $NewVenv "Scripts\python.exe"
    $StageNexus = Join-Path $NewVenv "Scripts\nexus.exe"
    & $StagePython -c "import httpx, platformdirs, prompt_toolkit, rich, typer, yaml" 2>$null
    if ($LASTEXITCODE -eq 0) {
        & $StagePython -m pip install --disable-pip-version-check --upgrade --force-reinstall --no-deps $Wheel
    } else {
        Write-Host "Local dependencies are incomplete; attempting an online dependency install." -ForegroundColor Yellow
        & $StagePython -m pip install --disable-pip-version-check --upgrade $Wheel
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not install NEXUS dependencies; the previous installation remains active." }
    $Libexec = Join-Path $NewVenv "libexec"
    New-Item -ItemType Directory -Force -Path $Libexec | Out-Null
    Copy-Item $Native (Join-Path $Libexec "nexus-ui.exe") -Force

    Write-Host "04 INTEGRITY // VERIFYING" -ForegroundColor Cyan
    $ReportedVersion = (& $StageNexus version).Trim()
    if ($ReportedVersion -ne $NexusVersion) { throw "Core version mismatch: $ReportedVersion" }
    $NativeVersion = (& (Join-Path $Libexec "nexus-ui.exe") --version).Trim()
    if ($NativeVersion -ne $NexusVersion) { throw "Native version mismatch: $NativeVersion" }
    $Components = (& $StageNexus components --json | ConvertFrom-Json)
    if ($Components.status -ne "verified") { throw "Core/native component verification failed." }

    $LauncherTemp = "$Launcher.new"
    "@echo off`r`n`"$StageNexus`" %*`r`n" | Set-Content -Path $LauncherTemp -Encoding Ascii
    Move-Item $LauncherTemp $Launcher -Force

    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $PathEntries = @($UserPath -split ";" | Where-Object { $_ })
    if ($PathEntries -notcontains $InstallBin) {
        $UpdatedPath = (($PathEntries + $InstallBin) -join ";")
        [Environment]::SetEnvironmentVariable("Path", $UpdatedPath, "User")
        $env:Path = "$env:Path;$InstallBin"
    }
} catch {
    if (Test-Path $NewVenv) {
        Remove-Item -Recurse -Force $NewVenv
    }
    throw
}

Write-Host ""
Write-Host "◆ NEXUS // INSTALLED" -ForegroundColor Magenta
Write-Host "Open a new terminal, enter any repository, and run: nexus"
Write-Host "First launch opens the guided NEXUS setup interface."
Write-Host "Authorize an official account: nexus auth login codex"

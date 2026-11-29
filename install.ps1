# REVMAMAD 5 alpha installer for Windows PowerShell and PowerShell 7.
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $HOME 'Revmamad-v5-alpha-win'),
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$version = '5.0.0-alpha.1'
$archiveName = "REVMAMAD-v$version.zip"
$archiveRoot = "Revmamad-v$version"
$archiveHash = '797fbb96d3cd5ee94f3b08daf8c7127251de62404c9fd84f6a0ebca5f57843da'
$archiveUrl = "https://github.com/matinmt3/proxycl/releases/download/v$version/$archiveName"

function Test-SupportedPython($Executable, [string[]]$PythonArgs = @()) {
    try {
        & $Executable @PythonArgs -c 'import sys; raise SystemExit(not (sys.version_info >= (3, 12)))'
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

function Find-Python {
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($launcher -and (Test-SupportedPython $launcher.Source @('-3'))) {
        return @{Path = $launcher.Source; Args = @('-3')}
    }
    $paths = @()
    $command = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($command -and $command.Source -notlike '*\Microsoft\WindowsApps\python.exe') {
        $paths += $command.Source
    }
    # Per-user CPython is available here before an updated PATH reaches this shell.
    foreach ($pythonVersion in '314', '313', '312') {
        $paths += Join-Path $env:LOCALAPPDATA "Programs\Python\Python$pythonVersion\python.exe"
    }
    foreach ($path in $paths) {
        if ((Test-Path -LiteralPath $path -PathType Leaf) -and (Test-SupportedPython $path)) {
            return @{Path = $path; Args = @()}
        }
    }
}

$target = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InstallDir)
$target = [IO.Path]::GetFullPath($target).TrimEnd('\')
$parent = [IO.Path]::GetDirectoryName($target)
if (!$parent -or $target -notmatch '^[A-Za-z]:\\') { throw 'Choose an installation folder on a local Windows drive.' }
[IO.Directory]::CreateDirectory($parent) | Out-Null

# Hold a per-folder lock while moving the application or preparing its environment.
$identity = [Security.Cryptography.SHA256]::Create()
try {
    $targetHash = [BitConverter]::ToString($identity.ComputeHash([Text.Encoding]::UTF8.GetBytes($target.ToUpperInvariant()))).Replace('-', '')
} finally {
    $identity.Dispose()
}
$mutex = [Threading.Mutex]::new($false, "Local\REVMAMAD-$targetHash")
$stage = $null
$locked = $false
try {
    try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (!$locked) { throw 'An installation is already running for this folder.' }

    $marker = Join-Path $target '.revmamad-windows-release'
    $ready = Join-Path $target '.revmamad-windows-ready'
    if (Test-Path -LiteralPath $target) {
        if (!(Test-Path -LiteralPath $marker -PathType Leaf) -or
            (Get-Content -LiteralPath $marker -Raw).Trim() -ne $archiveHash) {
            throw "This folder already exists: $target. Rerun with -InstallDir to choose a different folder."
        }
    }

    $venvPython = Join-Path $target '.venv\Scripts\python.exe'
    $launcherPath = Join-Path $target 'launcher.py'
    $existing = (Test-Path -LiteralPath $ready -PathType Leaf) -and
                (Test-Path -LiteralPath $venvPython -PathType Leaf) -and
                (Test-SupportedPython $venvPython)

    if (!$existing) {
        $python = Find-Python
        if (!$python) {
            $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
            if (!$winget) { throw 'Install Python 3.12 or newer from https://www.python.org/downloads/windows/ and retry.' }
            Write-Host 'Installing Python 3.14 for your Windows account using WinGet...'
            & $winget.Source install --id Python.Python.3.14 --exact --source winget --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
            $python = Find-Python
            if (!$python) { throw 'Python is unavailable. Install Python 3.12 or newer, open a new PowerShell window and retry.' }
        }

        if (!(Test-Path -LiteralPath $target)) {
            $stage = Join-Path $parent ('.revmamad-stage-' + [Guid]::NewGuid().ToString('N'))
            [IO.Directory]::CreateDirectory($stage) | Out-Null
            $archive = Join-Path $stage $archiveName
            Write-Host "Downloading REVMAMAD $version from GitHub..."
            for ($attempt = 1; $attempt -le 3; $attempt++) {
                try {
                    Invoke-WebRequest -UseBasicParsing -Uri $archiveUrl -OutFile $archive -TimeoutSec 60
                    break
                } catch {
                    if ($attempt -eq 3) { throw }
                    Start-Sleep -Seconds $attempt
                }
            }
            $hasher = [Security.Cryptography.SHA256]::Create()
            try {
                $actualHash = [BitConverter]::ToString($hasher.ComputeHash([IO.File]::ReadAllBytes($archive))).Replace('-', '')
            } finally {
                $hasher.Dispose()
            }
            if ($actualHash -ne $archiveHash) {
                throw 'The ZIP checksum differs from the published version.'
            }
            if (-not ('System.IO.Compression.ZipFile' -as [type])) {
                Add-Type -AssemblyName System.IO.Compression.FileSystem
            }
            [IO.Compression.ZipFile]::ExtractToDirectory($archive, $stage)
            $source = Join-Path $stage $archiveRoot
            Set-Content -LiteralPath (Join-Path $source '.revmamad-windows-release') -Value $archiveHash -Encoding Ascii
            [IO.Directory]::Move($source, $target)
        }

        $baseArgs = $python.Args
        & $python.Path @baseArgs -m venv (Join-Path $target '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the application virtual environment. Fix the Python error and retry.' }
        & $venvPython -m pip install --disable-pip-version-check --no-input --only-binary=:all: -r (Join-Path $target 'requirements-lite.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check the pip error and rerun this installer.' }
        & $venvPython $launcherPath selftest
        if ($LASTEXITCODE -ne 0) { throw 'The application self-test failed. Check its output and retry.' }
        Set-Content -LiteralPath $ready -Value $version -Encoding Ascii
    }
} finally {
    try {
        if ($stage -and (Test-Path -LiteralPath $stage -PathType Container)) {
            # Only remove the staging directory created by this invocation.
            $item = Get-Item -LiteralPath $stage -Force
            $resolvedParent = (Resolve-Path -LiteralPath $parent).ProviderPath
            $resolvedStage = (Resolve-Path -LiteralPath $stage).ProviderPath
            if ([IO.Path]::GetDirectoryName($resolvedStage) -eq $resolvedParent -and
                $item.Name -match '^\.revmamad-stage-[0-9a-f]{32}$' -and
                !($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                Remove-Item -LiteralPath $resolvedStage -Recurse -Force
            }
        }
    } finally {
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

$quotedTarget = $target.Replace("'", "''")
Write-Host "REVMAMAD $version is installed at $target"
Write-Host "Run again: cd '$quotedTarget'; .\.venv\Scripts\python.exe launcher.py"
if (!$NoLaunch) {
    & $venvPython $launcherPath
    if ($LASTEXITCODE -ne 0) { throw "REVMAMAD exited with code $LASTEXITCODE." }
}

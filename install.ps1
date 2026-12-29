# REVMAMAD 5 ZIP installer for Windows PowerShell and PowerShell 7.
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $HOME 'Revmamad-v5-beta4-win'),
    [string]$ArchivePath,
    [string]$ArchiveSHA256,
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
# Direct runs request only this release. The wrapper supplies its own pinned ZIP and SHA.
$version = '5.0.0-beta.4'
$archiveName = "REVMAMAD-v$version.zip"
$archiveUrl = "https://github.com/matinmt3/proxycl/releases/download/v$version/$archiveName"
$archiveHash = $null

function Get-ReleaseDigest {
    $metadata = Invoke-RestMethod -Uri "https://api.github.com/repos/matinmt3/proxycl/releases/tags/v$version" -TimeoutSec 30
    $assets = @($metadata.assets | Where-Object { $_.name -ceq $archiveName -and $_.browser_download_url -ceq $archiveUrl -and $_.state -eq 'uploaded' })
    if ($metadata.draft -ne $false -or $metadata.tag_name -cne "v$version" -or $assets.Count -ne 1 -or
        $assets[0].digest -cnotmatch '^sha256:([a-f0-9]{64})$') {
        throw 'Missing or invalid matching release. Use -ArchivePath and -ArchiveSHA256 for a verified local ZIP.'
    }
    return $Matches[1]
}

# A local archive is accepted only with an explicit, independently trusted digest.
if ($PSBoundParameters.ContainsKey('ArchivePath') -or $PSBoundParameters.ContainsKey('ArchiveSHA256')) {
    if (!$ArchivePath -or $ArchiveSHA256 -notmatch '^[0-9a-f]{64}$') {
        throw 'Use -ArchivePath and -ArchiveSHA256 together with a trusted SHA-256 digest.'
    }
    $ArchivePath = (Resolve-Path -LiteralPath $ArchivePath -ErrorAction Stop).ProviderPath
    $archiveHash = $ArchiveSHA256.ToLowerInvariant()
}

function Get-ReleaseHash([string]$Path) {
    $hasher = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($Path)
    try { return [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace('-', '') }
    finally { $stream.Dispose(); $hasher.Dispose() }
}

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
    $installed = Test-Path -LiteralPath $target
    $previous = $null
    if ($installed) {
        if (!(Test-Path -LiteralPath $marker -PathType Leaf) -or
            ((Get-Item -LiteralPath $target -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "This folder already exists: $target. Rerun with -InstallDir to choose a different folder."
        }
        $previous = (Get-Content -LiteralPath $marker -Raw).Trim()
        if (!$ArchivePath) {
            $build = Join-Path $target 'BUILD.json'
            if ([IO.File]::Exists($build) -and (Get-Content -LiteralPath $build -Raw | ConvertFrom-Json).version -cne $version) {
                throw 'Different release installed. Use a verified ZIP to change versions.'
            }
            $archiveHash = $previous
        }
        if ($previous -notmatch '^[0-9a-f]{64}$') {
            throw 'Different release installed. Use Run-REVMAMAD.cmd or supply a verified ZIP to change versions.'
        }
    }

    $venvPython = Join-Path $target '.venv\Scripts\python.exe'
    $launcherPath = Join-Path $target 'launcher.py'
    $runtimeReady = (Test-Path -LiteralPath $ready -PathType Leaf) -and
                    (Test-Path -LiteralPath $venvPython -PathType Leaf) -and
                    (Test-SupportedPython $venvPython)
    if (!$runtimeReady -and $installed -and $previous -ne $archiveHash) {
        throw 'Repair the current environment with its original ZIP before upgrading.'
    }

    # Never use an installation marker as proof that the launcher still exists.
    $needArchive = $ArchivePath -or !$installed -or !(Test-Path -LiteralPath $launcherPath -PathType Leaf) -or
                   !(Test-Path -LiteralPath (Join-Path $target 'main.py') -PathType Leaf) -or
                   !(Test-Path -LiteralPath (Join-Path $target 'requirements-lite.txt') -PathType Leaf)
    # A missing dashboard asset or Python module also needs repair. Keep a complete
    # installation usable offline. Only the verified ZIP helper writes repair files.
    if (!$needArchive) {
        $manifest = Join-Path $target 'MANIFEST.sha256'
        $needArchive = ![IO.File]::Exists($manifest) -or ![IO.File]::Exists((Join-Path $target 'BUILD.json'))
        if (!$needArchive) {
            foreach ($line in [IO.File]::ReadLines($manifest)) {
                if ($line -notmatch '^([0-9a-f]{64})  ([a-z0-9_. /-]+)$' -or
                    $Matches[2] -match '(^|/)(\.{0,2})(/|$)' -or
                    ![IO.File]::Exists([IO.Path]::Combine($target, $Matches[2]))) {
                    $needArchive = $true
                    break
                }
            }
        }
    }
    if ($needArchive) {
        $stage = Join-Path $parent ('.revmamad-stage-' + [Guid]::NewGuid().ToString('N'))
        [IO.Directory]::CreateDirectory($stage) | Out-Null
        $archive = Join-Path $stage 'candidate.zip'
        if ($ArchivePath) {
            [IO.File]::Copy($ArchivePath, $archive)
        } else {
            $archiveHash = Get-ReleaseDigest
            if ($installed -and $previous -ne $archiveHash) { throw 'Installed ZIP differs. Use an explicit verified ZIP to change versions.' }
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
        }
        if ((Get-ReleaseHash $archive) -ne $archiveHash) {
            throw 'The ZIP checksum differs from the trusted SHA-256 digest.'
        }
        if (-not ('System.IO.Compression.ZipFile' -as [type])) {
            Add-Type -AssemblyName System.IO.Compression.FileSystem
        }
        $zip = [IO.Compression.ZipFile]::OpenRead($archive)
        try {
            if (!$zip.Entries.Count -or $zip.Entries.Count -gt 4096) { throw 'Invalid ZIP structure.' }
            $archiveRoot = $zip.Entries[0].FullName.Split('/')[0]
            if ($archiveRoot -cnotmatch '^Revmamad-v(\d+\.\d+\.\d+(?:-[a-z]+\.\d+)?)$') { throw 'Invalid ZIP version.' }
            if (!$ArchivePath -and $Matches[1] -cne $version) { throw 'Unexpected release version.' }
            $version = $Matches[1]
            $total = 0
            $members = @{}
            foreach ($entry in $zip.Entries) {
                $total += $entry.Length
                $parts = $entry.FullName.TrimEnd('/').Split('/')
                if ($total -gt 64MB -or $parts[0] -cne $archiveRoot -or
                    ($parts -notmatch '^[a-zA-Z0-9_.-][a-zA-Z0-9_. -]*$') -or ($parts -match '[. ]$') -or
                    ($parts.Count -gt 1 -and $parts[1] -in '.venv','.revmamad','.git','output','logs','.revmamad-windows-ready','.revmamad-windows-release','Run-REVMAMAD.cmd')) {
                    throw 'Unexpected release path or archive size.'
                }
                if ($entry.Name) {
                    $name = $entry.FullName.Substring($archiveRoot.Length+1)
                    if ($members.ContainsKey($name)) { throw 'Duplicate ZIP path.' }
                    $members[$name] = $true
                }
            }
        } finally { $zip.Dispose() }
        [IO.Compression.ZipFile]::ExtractToDirectory($archive, $stage)
        $source = Join-Path $stage $archiveRoot
        foreach ($name in 'BUILD.json','launcher.py','main.py','MANIFEST.sha256','requirements-lite.txt') {
            if (!$members.ContainsKey($name)) { throw "Missing release file: $name" }
        }
        if ((Get-Content -LiteralPath (Join-Path $source 'BUILD.json') -Raw | ConvertFrom-Json).version -cne $version) {
            throw 'Invalid release metadata.'
        }
        $members.Remove('MANIFEST.sha256')
        foreach ($line in [IO.File]::ReadAllLines((Join-Path $source 'MANIFEST.sha256'))) {
            if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'Invalid release manifest.' }
            $expected = $Matches[1]
            $name = $Matches[2]
            if (!$members.ContainsKey($name) -or (Get-ReleaseHash (Join-Path $source $name)) -ne $expected) {
                throw 'Release file checksum mismatch.'
            }
            $members.Remove($name)
        }
        if ($members.Count) { throw 'Unexpected files in release.' }
        if (!$installed) {
            Set-Content -LiteralPath (Join-Path $source '.revmamad-windows-release') -Value $archiveHash -Encoding Ascii
            # A newly extracted file can be open briefly on Windows. Retry only
            # sharing/access errors while the original destination stays absent.
            for ($attempt = 1; $attempt -le 6; $attempt++) {
                try {
                    [IO.Directory]::Move($source, $target)
                    break
                } catch {
                    $cause = $_.Exception.GetBaseException()
                    $code = $cause.HResult -band 0xffff
                    if ($code -notin @(5, 32, 33) -or $attempt -eq 6 -or
                        (Test-Path -LiteralPath $target) -or !(Test-Path -LiteralPath $source -PathType Container)) {
                        throw
                    }
                    Start-Sleep -Milliseconds (150 * $attempt)
                }
            }
        } elseif ($runtimeReady -and (Test-Path -LiteralPath (Join-Path $source 'utils\windows_release.py'))) {
            # Boot from the verified helper, even if the installed launcher is missing.
            & $venvPython -I -B (Join-Path $source 'utils\windows_release.py') $target $archive $archiveHash
            if ($LASTEXITCODE -ne 0) { throw 'Windows ZIP verification or update failed.' }
        } elseif ($previous -eq $archiveHash) {
            # Already released alpha ZIPs predate the Windows helper.
            foreach ($name in 'launcher.py','main.py','requirements-lite.txt') {
                $required = Join-Path $target $name
                if (!(Test-Path -LiteralPath $required)) { [IO.File]::Copy((Join-Path $source $name),$required) }
            }
        } else {
            throw 'Missing ZIP update support. Use a separate directory for this release.'
        }
    }

    if (!$runtimeReady) {
        $python = Find-Python
        if (!$python) {
            $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
            if (!$winget) { throw 'Install Python 3.12 or newer from https://www.python.org/downloads/windows/ and retry.' }
            Write-Host 'Installing Python 3.14 for your Windows account using WinGet...'
            & $winget.Source install --id Python.Python.3.14 --exact --source winget --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
            $python = Find-Python
            if (!$python) { throw 'Python is unavailable. Install Python 3.12 or newer, open a new PowerShell window and retry.' }
        }

        $baseArgs = $python.Args
        & $python.Path @baseArgs -m venv (Join-Path $target '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the application virtual environment. Fix the Python error and retry.' }
        & $venvPython -m pip install --disable-pip-version-check --no-input --only-binary=:all: -r (Join-Path $target 'requirements-lite.txt') 'httpx>=0.27,<0.30' 'httpcore>=1,<2'
        if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check the pip error and rerun this installer.' }
        & $venvPython $launcherPath selftest
        if ($LASTEXITCODE -ne 0) { throw 'The application self-test failed. Check its output and retry.' }
        Set-Content -LiteralPath $ready -Value $version -Encoding Ascii
    }
    $shortcut = Join-Path $target 'Run-REVMAMAD.cmd'
    if (!(Test-Path -LiteralPath $shortcut)) {
        [IO.File]::WriteAllLines($shortcut,[string[]]@('@echo off','cd /d "%~dp0"','".venv\Scripts\python.exe" "launcher.py" %*','exit /b %errorlevel%'),[Text.Encoding]::ASCII)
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
Write-Host "Offline shortcut: $shortcut"
Write-Host "Run again: cd '$quotedTarget'; .\.venv\Scripts\python.exe launcher.py"
if (!$NoLaunch) {
    & $venvPython $launcherPath
    if ($LASTEXITCODE -ne 0) { throw "REVMAMAD exited with code $LASTEXITCODE." }
}

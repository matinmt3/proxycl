# Use the installer from the verified release, scoped to this invocation.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $version = '5.0.0-beta.2'
    $sha256 = 'bf8c2ad1b6017e431d76860c23f7b9c4d93b6958a66fd7d145ebacf4ef321f13'
    $url = "https://github.com/matinmt3/proxycl/releases/download/v$version/REVMAMAD-v$version.zip"
    $destination = Join-Path $HOME 'Revmamad-v5-beta2-win'
    $archive = Join-Path ([IO.Path]::GetTempPath()) ("REVMAMAD-" + [guid]::NewGuid() + ".zip")
    try {
        Write-Host "Downloading REVMAMAD $version..."
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive -TimeoutSec 90
        Add-Type -AssemblyName System.IO.Compression
        $stream = [IO.File]::OpenRead($archive)
        try {
            $hasher = [Security.Cryptography.SHA256]::Create()
            try { $actual = [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace('-', '') }
            finally { $hasher.Dispose() }
            if ($actual -ne $sha256) { throw 'Release checksum mismatch. No installer was run.' }

            $stream.Position = 0
            $zip = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Read)
            try {
                $entry = $zip.GetEntry("Revmamad-v$version/install.ps1")
                if (!$entry) { throw 'The release does not contain the expected installer.' }
                $reader = [IO.StreamReader]::new($entry.Open(), [Text.Encoding]::UTF8)
                try { $installer = [scriptblock]::Create($reader.ReadToEnd()) }
                finally { $reader.Dispose() }
            } finally { $zip.Dispose() }
        } finally { $stream.Dispose() }

        & $installer -ArchivePath $archive -ArchiveSHA256 $sha256 -InstallDir $destination
    } finally {
        if (Test-Path -LiteralPath $archive -PathType Leaf) {
            Remove-Item -LiteralPath $archive -Force
        }
    }
}

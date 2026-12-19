# Native Herdr CLI bootstrap for Windows PowerShell 5.1 and later.
$script:DeskHerdrVersion = '0.9.5'
$script:DeskHerdrReleaseUri = 'https://github.com/herdrdev/herdr/releases/download/v0.9.5/herdr-windows-x86_64.zip'
# Published digest of the immutable release asset:
# https://api.github.com/repos/herdrdev/herdr/releases/assets/640898234
$script:DeskHerdrArchiveSha256 = 'd2c6c9c971c43a0bfdde8c692a9a1a7a45c3e4807cd01ae45662b4734fac1cbf'
$script:DeskHerdrBundleFiles = @(
    'herdr.exe', 'conpty/conpty.dll', 'conpty/herdr-conpty.json',
    'conpty/x64/OpenConsole.exe', 'conpty/arm64/OpenConsole.exe'
)

function Get-DeskHerdrVersion([string]$Executable) {
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf) -or
        [IO.Path]::GetExtension($Executable) -ine '.exe') { return $null }
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = $Executable
    $start.Arguments = '--version'
    $start.WorkingDirectory = [IO.Path]::GetDirectoryName($Executable)
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $process = New-Object Diagnostics.Process
    $process.StartInfo = $start
    try {
        if (-not $process.Start()) { return $null }
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(8000)) {
            try { $process.Kill(); $null = $process.WaitForExit(3000) } catch {}
            return $null
        }
        if ($process.ExitCode -eq 0 -and $stdout.Wait(1000) -and
            $stdout.Result -match '(?m)^\s*herdr\s+v?(\d+\.\d+\.\d+)(?:[+\s-]|$)') {
            return $Matches[1]
        }
    } catch { return $null } finally { $process.Dispose() }
    return $null
}

function Test-DeskHerdrBundle([string]$Directory, [switch]$Installed) {
    $marker = Join-Path $Directory '.team-desk-herdr.json'
    if ($Installed) {
        if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) { return $false }
        try { $manifest = Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json -ErrorAction Stop } catch { return $false }
        if ($manifest.archiveSha256 -ne $script:DeskHerdrArchiveSha256) { return $false }
    }
    foreach ($relative in $script:DeskHerdrBundleFiles) {
        $file = Join-Path $Directory $relative
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { return $false }
        $entry = Get-Item -LiteralPath $file -Force
        if ($entry.Length -eq 0 -or ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $false }
        if ($Installed) {
            $field = $manifest.files.PSObject.Properties[$relative]
            if (-not $field -or (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ine $field.Value) { return $false }
        }
    }
    return $true
}

function Receive-DeskHerdrArchive([string]$Destination) {
    $previous = $ProgressPreference
    $ProgressPreference = 'SilentlyContinue'
    try {
        Invoke-WebRequest -Uri $script:DeskHerdrReleaseUri -OutFile $Destination -UseBasicParsing -TimeoutSec 120 -ErrorAction Stop
    } finally { $ProgressPreference = $previous }
}

function Get-DeskHerdrCandidates {
    if ($env:LOCALAPPDATA) {
        Join-Path $env:LOCALAPPDATA 'Programs/Herdr/bin/herdr.exe'
    }
    Get-Command herdr.exe -CommandType Application -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Source }
}

function Get-DeskHerdrArchitecture {
    if ($env:PROCESSOR_ARCHITEW6432) { return $env:PROCESSOR_ARCHITEW6432 }
    return $env:PROCESSOR_ARCHITECTURE
}

function Resolve-DeskHerdrLocalPath([string]$Value, [string]$Description) {
    if ($Value -notmatch '^[a-zA-Z]:[\\/]') { throw "$Description must be an absolute local drive path." }
    return [IO.Path]::GetFullPath($Value)
}

function Ensure-DeskHerdr {
    [CmdletBinding()]
    param([string]$Executable, [string]$InstallRoot, [switch]$NoInstall)

    if ($Executable) {
        $preferred = Resolve-DeskHerdrLocalPath $Executable 'Herdr executable'
        $reported = Get-DeskHerdrVersion $preferred
        if (-not $reported -or [version]$reported -lt [version]$script:DeskHerdrVersion) {
            throw "Configured Herdr executable did not report a supported version ($($script:DeskHerdrVersion) or newer): $preferred"
        }
        Write-Host "Herdr verified ($reported)." -ForegroundColor Green
        return $preferred
    }
    if (-not $InstallRoot) {
        if (-not $env:LOCALAPPDATA) { throw 'Choose an explicit local Herdr installation folder.' }
        $InstallRoot = Join-Path $env:LOCALAPPDATA 'CyrusAsha/TeamDesk/tools/herdr'
    }
    $installPath = Resolve-DeskHerdrLocalPath $InstallRoot 'Herdr installation folder'
    $directory = Join-Path $installPath $script:DeskHerdrVersion
    $managed = Join-Path $directory 'herdr.exe'
    if ((Test-Path -LiteralPath $directory -PathType Container) -and (Test-DeskHerdrBundle $directory -Installed)) {
        $reported = Get-DeskHerdrVersion $managed
        if ($reported -eq $script:DeskHerdrVersion) {
            Write-Host "Herdr verified ($reported)." -ForegroundColor Green
            return $managed
        }
    }
    foreach ($candidate in @(Get-DeskHerdrCandidates | Select-Object -Unique)) {
        if (-not $candidate -or $candidate -ieq $managed -or $candidate -notmatch '^[a-zA-Z]:[\\/]') { continue }
        $reported = Get-DeskHerdrVersion $candidate
        if ($reported -and [version]$reported -ge [version]$script:DeskHerdrVersion) {
            Write-Host "Herdr verified ($reported)." -ForegroundColor Green
            return $candidate
        }
    }
    if ($NoInstall) { throw 'A verified native Herdr CLI was not found; dependency installation is disabled.' }
    if ((Get-DeskHerdrArchitecture) -ine 'AMD64') {
        throw 'Automatic native Herdr installation requires Windows x64. Set an absolute path to a supported Herdr executable on other architectures.'
    }
    if (Test-Path -LiteralPath $directory) {
        throw "The managed Herdr copy could not be verified: $directory. Keep or rename it manually before reinstalling."
    }
    $null = [IO.Directory]::CreateDirectory($installPath)
    $stage = Join-Path $installPath ('.team-desk-herdr-stage-' + [Guid]::NewGuid().ToString('N'))
    $null = [IO.Directory]::CreateDirectory($stage)
    try {
        $archive = Join-Path $stage 'herdr.zip'
        $extracted = Join-Path $stage 'bundle'
        Write-Host "Installing Herdr $($script:DeskHerdrVersion) from its official immutable release..."
        Receive-DeskHerdrArchive $archive
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256 -ErrorAction Stop).Hash -ine $script:DeskHerdrArchiveSha256) {
            throw 'Downloaded Herdr archive checksum did not match the official pinned release. It was not executed.'
        }
        Expand-Archive -LiteralPath $archive -DestinationPath $extracted -ErrorAction Stop
        if (-not (Test-DeskHerdrBundle $extracted)) { throw 'The Herdr archive did not include the complete Windows terminal runtime.' }
        $reported = Get-DeskHerdrVersion (Join-Path $extracted 'herdr.exe')
        if ($reported -ne $script:DeskHerdrVersion) { throw 'The staged Herdr executable could not report the pinned version.' }
        $hashes = @{}
        foreach ($relative in $script:DeskHerdrBundleFiles) {
            $hashes[$relative] = (Get-FileHash -LiteralPath (Join-Path $extracted $relative) -Algorithm SHA256).Hash
        }
        @{archiveSha256 = $script:DeskHerdrArchiveSha256; files = $hashes} |
            ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $extracted '.team-desk-herdr.json') -Encoding UTF8 -ErrorAction Stop
        if (Test-Path -LiteralPath $directory) { throw 'Another Herdr installation owns the target; rerun the launcher.' }
        [IO.Directory]::Move($extracted, $directory)
        Write-Host "Herdr installed and verified ($reported)." -ForegroundColor Green
        return $managed
    } finally {
        if ((Split-Path -Path ([IO.Path]::GetFullPath($stage)) -Parent) -eq $installPath.TrimEnd('\','/') -and
            (Split-Path -Path $stage -Leaf) -match '^\.team-desk-herdr-stage-[a-f0-9]{32}$' -and
            (Test-Path -LiteralPath $stage -PathType Container) -and
            -not ((Get-Item -LiteralPath $stage -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

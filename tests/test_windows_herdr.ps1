# Disposable, offline tests for the PowerShell Windows Herdr bootstrap.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../scripts/windows-herdr.ps1')

function Assert-Equal($Actual, $Expected, [string]$Label) {
    if ($Actual -ne $Expected) { throw "FAIL $Label (actual: $Actual; expected: $Expected)" }
}
function Assert-Throws([scriptblock]$Action, [string]$Message) {
    try { & $Action | Out-Null } catch {
        if ($_.Exception.Message -like "*$Message*") { return }
        throw "Unexpected error: $($_.Exception.Message)"
    }
    throw "Expected error: $Message"
}

$case = Join-Path ([IO.Path]::GetTempPath()) ('desk-herdr-fixture-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $case | Out-Null
try {
    $script:downloads = 0
    $script:launches = 0
    $script:herdrCandidate = ''
    $script:architecture = 'AMD64'
    $script:corrupt = $false
    function Get-DeskHerdrCandidates { if ($script:herdrCandidate) { $script:herdrCandidate } }
    function Get-DeskHerdrArchitecture { $script:architecture }
    function Get-DeskHerdrVersion([string]$Executable) {
        $script:launches++
        if ((Test-Path -LiteralPath $Executable -PathType Leaf) -and
            [IO.File]::ReadAllText($Executable).Trim() -eq 'harmless fixture') { return $script:DeskHerdrVersion }
    }
    function Receive-DeskHerdrArchive([string]$Destination) {
        $script:downloads++
        if ($script:corrupt) { 'not the pinned zip' | Set-Content -LiteralPath $Destination; return }
        Copy-Item -LiteralPath $script:archive -Destination $Destination -ErrorAction Stop
    }
    $bundle = Join-Path $case 'fixture'
    foreach ($relative in $script:DeskHerdrBundleFiles) {
        $fixture = Join-Path $bundle $relative
        $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($fixture))
        'harmless fixture' | Set-Content -LiteralPath $fixture
    }
    $script:archive = Join-Path $case 'fixture.zip'
    Compress-Archive -Path (Join-Path $bundle '*') -DestinationPath $script:archive
    $script:DeskHerdrArchiveSha256 = (Get-FileHash -LiteralPath $script:archive -Algorithm SHA256).Hash

    $dir = Join-Path $case 'chosen install root'
    Assert-Throws { Ensure-DeskHerdr -InstallRoot $dir -NoInstall } 'installation is disabled'
    Assert-Equal (Test-Path -LiteralPath $dir) $false 'no writes when disabled'
    $script:architecture = 'ARM64'
    Assert-Throws { Ensure-DeskHerdr -InstallRoot $dir } 'requires Windows x64'
    Assert-Equal $script:downloads 0 'no wrong architecture download'
    $script:architecture = 'AMD64'
    $preferred = Join-Path $bundle 'herdr.exe'
    $script:herdrCandidate = $preferred
    Assert-Equal (Ensure-DeskHerdr -InstallRoot $dir) $preferred 'reuse verified existing CLI'
    Assert-Equal (Ensure-DeskHerdr -Executable $preferred -InstallRoot $dir) $preferred 'explicit CLI'
    Assert-Equal $script:downloads 0 'no duplicate install'
    $script:herdrCandidate = ''
    $script:corrupt = $true
    $before = $script:launches
    Assert-Throws { Ensure-DeskHerdr -InstallRoot $dir } 'checksum did not match'
    Assert-Equal $script:launches $before 'unverified code not launched'
    Assert-Equal @(Get-ChildItem -LiteralPath $dir -Force).Count 0 'corrupt staging cleaned'
    $script:corrupt = $false
    $exe = Ensure-DeskHerdr -InstallRoot $dir
    Assert-Equal $exe (Join-Path $dir "$($script:DeskHerdrVersion)\herdr.exe") 'chosen drive install'
    Assert-Equal (Ensure-DeskHerdr -InstallRoot $dir -NoInstall) $exe 'verified managed reuse'
    Assert-Equal $script:downloads 2 'managed reuse does not download'
    $runtime = Join-Path ([IO.Path]::GetDirectoryName($exe)) 'conpty/conpty.dll'
    'changed fixture' | Set-Content -LiteralPath $runtime
    Assert-Throws { Ensure-DeskHerdr -InstallRoot $dir } 'managed Herdr copy could not be verified'
    Assert-Equal ([IO.File]::ReadAllText($runtime).Trim()) 'changed fixture' 'broken managed data not overwritten'
    Assert-Throws { Ensure-DeskHerdr -Executable 'herdr.exe' } 'absolute local drive path'
    'Windows Herdr installer tests passed.'
} finally {
    $parent = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\','/')
    $absolute = [IO.Path]::GetFullPath($case)
    if ([IO.Path]::GetDirectoryName($absolute) -eq $parent -and
        [IO.Path]::GetFileName($absolute) -match '^desk-herdr-fixture-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $absolute -Recurse -Force -ErrorAction SilentlyContinue
    }
}

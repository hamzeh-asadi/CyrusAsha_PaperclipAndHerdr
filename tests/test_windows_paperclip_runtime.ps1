$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../scripts/windows-paperclip.ps1')

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('desk runtime test ' + [guid]::NewGuid())
$origin = (Get-Location).Path
[IO.Directory]::CreateDirectory($fixture) | Out-Null
try {
    $manifest = Join-Path $fixture 'package.json'
    $lock = Join-Path $fixture 'package-lock.json'
    [IO.File]::WriteAllText($manifest,'{"dependencies":{"paperclipai":"2026.1106.0"}}')
    [IO.File]::WriteAllText($lock,'{"packages":{"":{},"node_modules/paperclipai":{"version":"2026.1106.0"}}}')
    function Test-Scenario([bool[]]$Outcomes, [int]$Installs, [string]$ErrorLike, [string]$BaseUrl = 'http://localhost:3100', [int]$LivePort = 0, [switch]$Uncertain, [switch]$ActivePostgres, [switch]$UncertainPostgres, [switch]$NoInstall) {
        $queue = [Collections.Queue]::new()
        foreach ($item in $Outcomes) { $queue.Enqueue($item) }
        $seen = @{ Installs = 0; Probes = 0 }
        function Get-DeskPaperclipToolchain { return @{ Node = (Get-Command node.exe -CommandType Application | Select-Object -First 1).Path; Npm = 'npm' } }
        function Test-DeskPaperclipTree([hashtable]$Tools, [string]$Expected) {
            if ($Expected -ne '2026.1106.0' -or (Get-Location).Path -ne $fixture) { throw 'Incorrect pin or cwd' }
            $seen.Probes++
            if ($queue.Count -eq 0) { throw 'Unexpected extra probe' }
            return $queue.Dequeue()
        }
        function Install-DeskPaperclipTree([hashtable]$Tools, [string]$Expected) { $seen.Installs++ }
        function Test-DeskPostgresRuntimeInUse([string]$ProjectRoot) {
            if ($UncertainPostgres) { return $null }
            return [bool]$ActivePostgres
        }
        function Test-LocalPaperclipListener([int]$Port) {
            if ($Uncertain) { return $null }
            return $Port -eq $LivePort
        }
        $failure = $null
        try { Confirm-DeskPaperclipRuntime -ProjectRoot $fixture -BaseUrl $BaseUrl -NoInstall:$NoInstall } catch { $failure = $_.Exception.Message }
        if (($ErrorLike -and $failure -notlike $ErrorLike) -or (-not $ErrorLike -and $failure)) { throw "Unexpected confirmation result: $failure" }
        if ($queue.Count -or $seen.Installs -ne $Installs -or (Get-Location).Path -ne $origin) { throw 'Wrong install count or location leak.' }
    }
    Test-Scenario -Outcomes @($true) -Installs 0 -LivePort 3100
    Test-Scenario -Outcomes @($false) -Installs 0 -NoInstall -ErrorLike '*Install / repair Paperclip explicitly*'
    Test-Scenario -Outcomes @($false) -Installs 0 -LivePort 3100 -ErrorLike '*listening on port 3100*'
    Test-Scenario -Outcomes @($false) -Installs 0 -BaseUrl 'http://127.0.0.1:41127' -LivePort 41127 -ErrorLike '*listening on port 41127*'
    Test-Scenario -Outcomes @($false) -Installs 0 -Uncertain -ErrorLike '*Cannot confirm that port 3100 is free*'
    Test-Scenario -Outcomes @($false) -Installs 0 -BaseUrl 'https://example.invalid' -ErrorLike '*requires a local HTTP or HTTPS API URL*'
    Test-Scenario -Outcomes @($false) -Installs 0 -ActivePostgres -ErrorLike '*embedded PostgreSQL*'
    Test-Scenario -Outcomes @($false) -Installs 0 -UncertainPostgres -ErrorLike '*embedded PostgreSQL*'
    Test-Scenario -Outcomes @($false,$true) -Installs 1
    Test-Scenario -Outcomes @($false,$false) -Installs 1 -ErrorLike '*could not be verified*'
    [IO.File]::WriteAllText($lock,'{"packages":{"":{},"node_modules/paperclipai":{"version":"2026.1105.0"}}}')
    Test-Scenario -Outcomes @() -Installs 0 -ErrorLike '*pin and package-lock.json disagree*'
    [IO.File]::Delete($lock)
    Test-Scenario -Outcomes @() -Installs 0 -ErrorLike '*lock.json must exist*'
} finally {
    if ((Split-Path -Parent $fixture) -ne ([IO.Path]::GetTempPath()).TrimEnd('\')) { throw 'Unsafe test cleanup path' }
    Remove-Item -LiteralPath $fixture -Recurse -Force
}
Write-Host 'Paperclip runtime bootstrap fixtures passed.'
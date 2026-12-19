# Windows PowerShell 5.1. No real Paperclip/Herdr process is started or stopped.
$ErrorActionPreference='Stop'
$project = Split-Path $PSScriptRoot -Parent
. (Join-Path $project 'scripts/windows-services.ps1')
. (Join-Path $project 'scripts/windows-paperclip.ps1')
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('desk service test ' + [guid]::NewGuid().ToString('N'))
$previousCount = $env:DESK_TEST_CHILD_LOG
$previousMode = $env:DESK_TEST_CHILD_RESULTS
$previousSupervised = $env:CYRUSASHA_DESK_SUPERVISED_RESTART
try {
    $null = [IO.Directory]::CreateDirectory($fixture)
    $env:DESK_TEST_CHILD_LOG = Join-Path $fixture 'dashboard-child.log'
    $env:CYRUSASHA_DESK_SUPERVISED_RESTART = 'original'
    $launcher = Join-Path $fixture 'child.exe'
    Add-Type -OutputAssembly $launcher -OutputType ConsoleApplication -TypeDefinition @"
using System;
using System.IO;
class Child {
    static int Main(string[] args) {
        var path = Environment.GetEnvironmentVariable("DESK_TEST_CHILD_LOG");
        int n = File.Exists(path) ? File.ReadAllLines(path).Length : 0;
        if (Environment.GetEnvironmentVariable("CYRUSASHA_DESK_SUPERVISED_RESTART") != "1") return 71;
        File.AppendAllText(path, String.Join("|", args) + "\n");
        string[] outcomes = Environment.GetEnvironmentVariable("DESK_TEST_CHILD_RESULTS").Split(',');
        return int.Parse(outcomes[Math.Min(n,outcomes.Length-1)]);
    }
}
"@
    $env:DESK_TEST_CHILD_RESULTS = '75,0'
    $answer = Invoke-DeskDashboardChild -Python $launcher -AppFile 'fixture-app.py' -OpenBrowser
    $calls = [IO.File]::ReadAllLines($env:DESK_TEST_CHILD_LOG)
    if ($answer -ne 0 -or $calls.Length -ne 2 -or $calls[0] -ne 'fixture-app.py|--open-browser' -or
        $calls[1] -ne 'fixture-app.py') { throw 'The owned child was not relaunched once without duplicate browser.' }
    if ($env:CYRUSASHA_DESK_SUPERVISED_RESTART -ne 'original') { throw 'Supervisor environment leaked.' }

    [IO.File]::Delete($env:DESK_TEST_CHILD_LOG)
    $env:DESK_TEST_CHILD_RESULTS = '1,0'
    $answer = Invoke-DeskDashboardChild -Python $launcher -AppFile 'fixture-app.py'
    if ($answer -ne 1 -or [IO.File]::ReadAllLines($env:DESK_TEST_CHILD_LOG).Length -ne 1) {
        throw 'Ordinary dashboard failure must remain a failure, never restart.'
    }
    [IO.File]::Delete($env:DESK_TEST_CHILD_LOG)
    $env:DESK_TEST_CHILD_RESULTS = '75'
    $answer = Invoke-DeskDashboardChild -Python $launcher -AppFile 'fixture-app.py'
    if ($answer -ne 75 -or [IO.File]::ReadAllLines($env:DESK_TEST_CHILD_LOG).Length -ne 3) {
        throw 'Repeated restart limit not enforced.'
    }

    if ((Test-DeskHealthEndpoint 'http://user:private@localhost:3100' 'paperclip') -ne 'invalid-endpoint' -or
        (Test-DeskHealthEndpoint 'https://example.invalid' 'paperclip') -ne 'external-not-probed') {
        throw 'Diagnostic must not use credentials or contact an external service.'
    }

    $data = Join-Path $fixture 'Data'
    $subdir = Join-Path $data 'dashboard'
    $null = [IO.Directory]::CreateDirectory($subdir)
    [IO.File]::WriteAllText((Join-Path $data '.team-desk-storage.json'),'{}')
    $envfile = Join-Path $subdir '.env'
    [IO.File]::WriteAllLines($envfile,@('PAPERCLIP_API_KEY=fixture-never-echo','PAPERCLIP_API_URL=https://example.invalid'))
    $hash = (Get-FileHash -LiteralPath $envfile).Hash
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()
    $ps51 = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
    $setup = Join-Path $project 'setup-dashboard.ps1'
    $pg = Join-Path $fixture 'missing.json'
    $json = & $ps51 -NoProfile -File $setup -DiagnoseServices -ServiceJson -DataRoot $data -DashboardPort $port -ConfigPath $pg
    if ($LASTEXITCODE -ne 0 -or $json -match 'fixture-never-echo') { throw 'Diagnostic failed or exposed private config.' }
    $cmdJson = @(& (Join-Path $project 'setup-dashboard.cmd') -DiagnoseServices -ServiceJson -DataRoot $data -DashboardPort $port -ConfigPath $pg)
    if ($LASTEXITCODE -ne 0 -or $cmdJson.Count -ne 1 -or $cmdJson[0] -notmatch '^\{.*\}$') {
        throw 'CMD diagnostic output must be one raw JSON result without pause or status messages.'
    }
    $report = $json | ConvertFrom-Json
    if ((($cmdJson[0] | ConvertFrom-Json).mode -ne $report.mode)) { throw 'CMD report did not match PowerShell.' }
    if ($report.version -ne 1 -or $report.mode -ne 'read-only' -or $report.data -ne 'prepared' -or
        $report.paperclipApi -ne 'external-not-probed' -or $report.postgres -ne 'config-not-found' -or
        $report.dashboard -ne 'stopped' -or (Get-FileHash -LiteralPath $envfile).Hash -ne $hash) {
        throw 'Diagnostic status mismatch or data changed.'
    }
} finally {
    $env:DESK_TEST_CHILD_LOG = $previousCount
    $env:DESK_TEST_CHILD_RESULTS = $previousMode
    $env:CYRUSASHA_DESK_SUPERVISED_RESTART = $previousSupervised
    $absolute = [IO.Path]::GetFullPath($fixture)
    if ((Split-Path -Parent $absolute) -eq ([IO.Path]::GetTempPath()).TrimEnd('\') -and
        (Split-Path -Leaf $absolute) -match '^desk service test [a-f0-9]{32}$' -and
        (Test-Path -LiteralPath $absolute -PathType Container)) {
        Remove-Item -LiteralPath $absolute -Recurse -Force
    }
}
Write-Host 'Windows diagnostic and owned restart fixtures passed.'

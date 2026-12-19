# Read-only checks. Diagnostics must not import app.py (settings migration) or touch lock files.

function Get-DeskServiceSettings([string]$DataRoot, [string]$PaperclipUrl, [int]$DashboardPort) {
    $known = @{}
    if ($DataRoot) {
        $source = Join-Path $DataRoot 'dashboard/.env'
        if (Test-Path -LiteralPath $source -PathType Leaf) {
            foreach ($line in [IO.File]::ReadLines($source)) {
                if ($line -match '^\s*(PAPERCLIP_API_URL|DASHBOARD_PORT|HERDR_DESK_EXE)\s*=(.*)$') {
                    $known[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'")
                }
            }
        }
        $saved = Join-Path $DataRoot 'dashboard/state/settings.json'
        if (Test-Path -LiteralPath $saved -PathType Leaf) {
            $doc = Get-Content -LiteralPath $saved -Raw | ConvertFrom-Json -ErrorAction Stop
            if ($doc.paperclip.url -and -not $PaperclipUrl) { $PaperclipUrl = $doc.paperclip.url }
            if ($doc.herdr.executable) { $known.HERDR_DESK_EXE = $doc.herdr.executable }
        }
    }
    if (-not $PaperclipUrl) {
        $PaperclipUrl = if ($known.PAPERCLIP_API_URL) { $known.PAPERCLIP_API_URL } elseif ($env:PAPERCLIP_API_URL) {
            $env:PAPERCLIP_API_URL
        } else { 'http://127.0.0.1:3100' }
    }
    if (-not $DashboardPort) {
        $raw = if ($known.DASHBOARD_PORT) { $known.DASHBOARD_PORT } elseif ($env:DASHBOARD_PORT) { $env:DASHBOARD_PORT } else { '8000' }
        if (-not [int]::TryParse($raw, [ref]$DashboardPort) -or $DashboardPort -lt 1 -or $DashboardPort -gt 65535) {
            throw 'Invalid Team Desk port.'
        }
    }
    $herdr = if ($known.ContainsKey('HERDR_DESK_EXE')) { $known.HERDR_DESK_EXE } else { $env:HERDR_DESK_EXE }
    return @{Paperclip=$PaperclipUrl; DeskPort=$DashboardPort; HerdrExecutable=$herdr}
}

function Test-DeskHealthEndpoint([string]$BaseUrl, [ValidateSet('paperclip','dashboard')][string]$Service) {
    $base = $null
    if (-not [Uri]::TryCreate($BaseUrl, [UriKind]::Absolute, [ref]$base) -or
        $base.Scheme -notin @('http','https') -or $base.UserInfo -or $base.Query -or $base.Fragment -or
        $base.AbsolutePath -ne '/') { return 'invalid-endpoint' }
    # This local repair tool never follows redirects or connects to remote hosts.
    if (-not $base.IsLoopback) { return 'external-not-probed' }
    $path = if ($Service -eq 'paperclip') { 'api/health' } else { 'health' }
    $request = [Net.HttpWebRequest]::Create([Uri]::new($base, $path))
    $request.Proxy = $null
    $request.AllowAutoRedirect = $false
    $request.Timeout = 3000
    $request.ReadWriteTimeout = 3000
    $response = $null
    try {
        $response = $request.GetResponse()
        if ([int]$response.StatusCode -ne 200) { return 'unexpected-response' }
        if ($response.ContentLength -gt 8192) { return 'unexpected-response' }
        $buffer = New-Object char[] 8193
        $reader = [IO.StreamReader]::new($response.GetResponseStream())
        try {
            $count = $reader.ReadBlock($buffer, 0, $buffer.Length)
            if ($count -eq $buffer.Length) { return 'unexpected-response' }
            $body = [string]::new($buffer, 0, $count) | ConvertFrom-Json -ErrorAction Stop
        } finally { $reader.Dispose() }
        if ($Service -eq 'dashboard') {
            if ($body.status -eq 'ok' -and $body.paperclip -is [bool]) { return 'live' }
        } elseif ($body.status -eq 'ok') { return 'live' }
        elseif ($body.status -eq 'starting') { return 'starting' }
        return 'unexpected-response'
    } catch [Net.WebException] {
        if ($_.Exception.Response) {
            $_.Exception.Response.Dispose()
            return 'unexpected-response'
        }
        if ($_.Exception.Status -eq [Net.WebExceptionStatus]::Timeout) {
            $listener = Test-LocalPaperclipListener -Port $base.Port
            if ($null -ne $listener -and -not $listener) { return 'stopped' }
            return 'timed-out'
        }
        if ($_.Exception.Status -eq [Net.WebExceptionStatus]::ConnectFailure) {
            $listener = Test-LocalPaperclipListener -Port $base.Port
            if ($null -eq $listener) { return 'listener-unverified' }
            if ($listener) { return 'listener-not-verified' }
            return 'stopped'
        }
        return 'probe-failed'
    } catch { return 'unexpected-response' }
    finally { if ($response) { $response.Dispose() } }
}

function Get-DeskHerdrSessionCheck([string]$Executable) {
    $si = New-Object Diagnostics.ProcessStartInfo
    $si.FileName = $Executable
    $si.Arguments = 'session list --json'
    $si.UseShellExecute = $false
    $si.CreateNoWindow = $true
    $si.RedirectStandardOutput = $true
    $si.RedirectStandardError = $true
    $si.StandardOutputEncoding = [Text.Encoding]::UTF8
    foreach ($key in @($si.EnvironmentVariables.Keys)) {
        if ($key -like 'PAPERCLIP_*') { $si.EnvironmentVariables.Remove($key) }
    }
    $probe = $null
    try {
        $probe = [Diagnostics.Process]::Start($si)
        $stdout = $probe.StandardOutput.ReadToEndAsync()
        $null = $probe.StandardError.ReadToEndAsync()
        if (-not $probe.WaitForExit(5000)) {
            # This is our local discovery command, not a server or its session.
            try { $probe.Kill() } catch {}
            return @{status='probe-timeout'; running=0; stopped=0; unreachable=0}
        }
        if ($probe.ExitCode -ne 0 -or -not $stdout.Wait(1000) -or $stdout.Result.Length -gt 1048576) {
            throw 'Session list unavailable'
        }
        $record = $stdout.Result | ConvertFrom-Json -ErrorAction Stop
        if ($null -eq $record.sessions -or $record.sessions -isnot [Array]) { throw 'Unexpected session report' }
        $running = 0; $stopped = 0; $unreachable = 0
        foreach ($session in $record.sessions) {
            if ($session.running -isnot [bool]) { throw 'Unexpected session state' }
            if ($session.connection_error) { $unreachable++ }
            elseif ($session.running) { $running++ }
            else { $stopped++ }
        }
        $status = if ($running) { 'live' } elseif ($unreachable) { 'unreachable' } else { 'stopped' }
        return @{status=$status; running=$running; stopped=$stopped; unreachable=$unreachable}
    } catch { return @{status='probe-failed'; running=0; stopped=0; unreachable=0} }
    finally { if ($probe) { $probe.Dispose() } }
}

function Get-DeskServiceReport([string]$DataRoot, [string]$PaperclipUrl, [int]$DashboardPort,
    [string]$PythonExe, [string]$PythonVersion, [string]$ConfigPath) {
    $report = [ordered]@{version=1; mode='read-only';
        config='ok'; data='not-selected'; python='unavailable'; node='unavailable';
        paperclipCli='unchecked'; paperclipApi='unchecked'; dashboard='unchecked';
        postgres='unchecked'; herdrCli='unavailable'; herdrSessions=$null }
    try {
        if ($DataRoot) {
            $DataRoot = [Environment]::ExpandEnvironmentVariables($DataRoot.Trim().Trim('"'))
            if ($DataRoot -notmatch '^[a-zA-Z]:[\\/]') { throw 'Use an absolute local DataRoot.' }
            $report.data = if (Test-Path -LiteralPath (Join-Path $DataRoot '.team-desk-storage.json') -PathType Leaf) {
                'prepared'
            } else { 'not-prepared' }
        }
        $config = Get-DeskServiceSettings $DataRoot $PaperclipUrl $DashboardPort
    } catch { $report.config = 'invalid'; $config = $null }
    try {
        $null = Resolve-DashboardPython -PythonExe $PythonExe -PythonVersion $PythonVersion
        $report.python = 'verified'
    } catch {}
    try {
        $tools = Get-DeskPaperclipToolchain
        $report.node = 'verified'
        try {
            $pin = Get-DeskPaperclipPin $tools.Node
            $report.paperclipCli = if (Test-DeskPaperclipTree -Tools $tools -Expected $pin) { 'verified' } else { 'missing-or-broken' }
        } catch { $report.paperclipCli = 'invalid-lockfile' }
    } catch {}
    if ($config) {
        $report.paperclipApi = Test-DeskHealthEndpoint $config.Paperclip paperclip
        $report.dashboard = Test-DeskHealthEndpoint "http://127.0.0.1:$($config.DeskPort)" dashboard
        if ($DataRoot) {
            try {
                $herdr = Ensure-DeskHerdr -Executable $config.HerdrExecutable -InstallRoot (Join-Path $DataRoot 'tools/herdr') -NoInstall 6>$null
                $report.herdrCli = 'verified'
                $report.herdrSessions = Get-DeskHerdrSessionCheck $herdr
            } catch { if ($config.HerdrExecutable) { $report.herdrCli = 'invalid-configured-executable' } }
        } else {
            foreach ($candidate in @(Get-DeskHerdrCandidates)) {
                $candidateVersion = Get-DeskHerdrVersion $candidate
                if ($candidateVersion -and [version]$candidateVersion -ge [version]$script:DeskHerdrVersion) {
                    $report.herdrCli = 'verified'
                    $report.herdrSessions = Get-DeskHerdrSessionCheck $candidate
                    break
                }
            }
        }
    }
    $previousHome = $env:PAPERCLIP_HOME
    try {
        if ($DataRoot -and $report.data -eq 'prepared') { $env:PAPERCLIP_HOME = Join-Path $DataRoot 'paperclip' }
        $report.postgres = Get-PaperclipDbCheck -ConfigPath $ConfigPath 6>$null
    } catch { $report.postgres = 'probe-failed' }
    finally { $env:PAPERCLIP_HOME = $previousHome }
    return $report
}

$script:DeskDashboardOwnerSource = Join-Path $PSScriptRoot 'windows-dashboard-owner.cs'

function Invoke-DeskDashboardChild([string]$Python, [string]$AppFile, [switch]$OpenBrowser) {
    # The foreground child is owned by this invocation. No PID files, process-name
    # lookup, service discovery or external stop is used to restart.
    if (-not ('TeamDesk.Windows.DashboardOwner' -as [type])) {
        Add-Type -Path $script:DeskDashboardOwnerSource -ErrorAction Stop
    }
    $previous = $env:CYRUSASHA_DESK_SUPERVISED_RESTART
    $env:CYRUSASHA_DESK_SUPERVISED_RESTART = '1'
    $rapidRestarts = 0
    try {
        do {
            $begin = [Diagnostics.Stopwatch]::StartNew()
            $code = [TeamDesk.Windows.DashboardOwner]::Run($Python, $AppFile, (Get-Location).ProviderPath, [bool]$OpenBrowser)
            if ($code -ne 75) { return $code }
            if ($begin.Elapsed.TotalSeconds -ge 30) { $rapidRestarts = 0 }
            $rapidRestarts++
            if ($rapidRestarts -gt 2) {
                Write-Host 'Dashboard requested too many rapid restarts. No Paperclip, PostgreSQL or Herdr process was stopped.'
                return 75
            }
            $OpenBrowser = $false
            Write-Host 'Restarting the same Team Desk dashboard only...'
        } while ($true)
    } finally { $env:CYRUSASHA_DESK_SUPERVISED_RESTART = $previous }
}

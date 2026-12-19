$script:DeskPaperclipVerifiedRoot = $null

function Get-DeskPaperclipToolchain {
    # Select the first application on PATH, as npm and the launcher will.
    $node = Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $node) { throw 'Paperclip needs Node.js 24 LTS (24.15+) or 26+. Install Node and reopen this terminal.' }
    $versionString = & $node.Path -p 'process.versions.node'
    $version = $null
    if ($LASTEXITCODE -ne 0 -or -not [version]::TryParse([string]$versionString, [ref]$version) -or
        $version -lt [version]'24.15.0' -or $version.Major -eq 25) {
        throw "Node version '$versionString' is not supported by the locked Paperclip dependencies. Use Node 24 LTS (24.15+) or 26+."
    }
    $npm = Get-Command npm.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $npm) { throw 'npm.cmd is not in PATH. Check the Node.js installation and reopen this terminal.' }
    $npmVersionString = & $npm.Path --version
    $npmVersion = $null
    if ($LASTEXITCODE -ne 0 -or -not [version]::TryParse([string]$npmVersionString, [ref]$npmVersion) -or
        $npmVersion -lt [version]'11.16.0') {
        throw "npm version '$npmVersionString' is not supported. Update to npm 11.16+ for locked install-script support."
    }
    return @{ Node = $node.Path; Npm = $npm.Path }
}

function Get-DeskPaperclipPin([string]$Node) {
    # Windows PowerShell 5.1 cannot deserialize the empty root key in an npm
    # lockfile ("packages": {"": {...}}). Use the already-validated Node.
    $read = 'const fs=require("node:fs"); const read=(file)=>JSON.parse(fs.readFileSync(file,"utf8").replace(/^\uFEFF/,"")); const name="paperclipai"; const p=read("package.json").dependencies?.[name]; const l=read("package-lock.json").packages?.["node_modules/"+name]?.version; process.stdout.write(JSON.stringify({expected:p,locked:l}));'
    try {
        $previous = $env:DESK_PAPERCLIP_PIN_SCRIPT
        $env:DESK_PAPERCLIP_PIN_SCRIPT = $read
        try { $pins = & $Node -e 'eval(process.env.DESK_PAPERCLIP_PIN_SCRIPT)' 2>$null }
        finally { $env:DESK_PAPERCLIP_PIN_SCRIPT = $previous }
        if ($LASTEXITCODE -ne 0) { throw 'Manifest parse failed' }
        $parsed = $pins | ConvertFrom-Json -ErrorAction Stop
    } catch { throw 'Paperclip package.json and package-lock.json must exist and be readable. Restore them from the project checkout.' }
    if ($parsed.expected -notmatch '^\d+\.\d+\.\d+$' -or $parsed.locked -cne $parsed.expected) {
        throw 'The Paperclip package pin and package-lock.json disagree. Restore the matching lockfile; refusing an unlocked installation.'
    }
    return $parsed.expected
}

function Test-DeskPaperclipTree([hashtable]$Tools, [string]$Expected) {
    $shim = 'node_modules/.bin/paperclipai.cmd'
    $cli = 'node_modules/paperclipai/dist/index.js'
    if (-not ((Test-Path -LiteralPath $shim -PathType Leaf) -and (Test-Path -LiteralPath $cli -PathType Leaf))) { return $false }
    try {
        $installed = (Get-Content -LiteralPath 'node_modules/paperclipai/package.json' -Raw -ErrorAction Stop |
            ConvertFrom-Json -ErrorAction Stop).version
        if ($installed -cne $Expected) { return $false }
        # Local-only dependency check enforces the repository overrides. The
        # absolute npm.cmd is the one validated above, not npm.ps1.
        & $Tools.Npm ls paperclipai @paperclipai/server better-auth @vercel/cli-config cross-spawn dompurify uuid ws zod --all --json *> $null
        if ($LASTEXITCODE -ne 0) { return $false }
        $actual = & $Tools.Node $cli --version 2>$null
        return ($LASTEXITCODE -eq 0 -and ([string]$actual).Trim() -ceq $Expected)
    } catch { return $false }
}

function Install-DeskPaperclipTree([hashtable]$Tools, [string]$Expected) {
    Write-Host "Installing the locked Paperclip $Expected runtime (first download may take several minutes)..."
    & $Tools.Npm ci | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Paperclip installation failed (npm ci exit code $LASTEXITCODE). See npm's output above; Paperclip was not started." }
}

function Test-DeskPostgresRuntimeInUse([string]$ProjectRoot) {
    $prefix = [IO.Path]::GetFullPath((Join-Path $ProjectRoot 'node_modules')).TrimEnd('\','/') + '\'
    foreach ($process in @(Get-Process -Name 'postgres','postmaster' -ErrorAction SilentlyContinue)) {
        try { $exe = $process.Path } catch { return $null }
        if (-not $exe) { return $null }
        if ($exe.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Confirm-DeskPaperclipRuntime(
    [Parameter(Mandatory)][string]$ProjectRoot,
    [string]$BaseUrl = 'http://localhost:3100',
    [switch]$NoInstall
) {
    $root = (Get-Item -LiteralPath $ProjectRoot -ErrorAction Stop).FullName
    Push-Location -LiteralPath $root
    try {
        $tools = Get-DeskPaperclipToolchain
        $expected = Get-DeskPaperclipPin -Node $tools.Node
        if (-not (Test-DeskPaperclipTree -Tools $tools -Expected $expected)) {
            if ($NoInstall) { throw 'Paperclip dependencies were not verified. Use Install / repair Paperclip explicitly. Nothing was started.' }
            # npm ci replaces node_modules. Never repair over an active
            # listener, or when the OS cannot confirm that the ports are free.
            $uri = $null
            if (-not [uri]::TryCreate($BaseUrl, [UriKind]::Absolute, [ref]$uri) -or
                -not $uri.IsLoopback -or $uri.Scheme -notin @('http', 'https')) {
                throw 'Paperclip runtime repair requires a local HTTP or HTTPS API URL. Configure a loopback address or run with -ExistingOnly for external Paperclip.'
            }
            foreach ($port in @(3100, $uri.Port | Select-Object -Unique)) {
                $listening = Test-LocalPaperclipListener -Port $port
                if ($null -eq $listening) {
                    throw "Cannot confirm that port $port is free. No files were changed; check the local Paperclip service before retrying."
                }
                if ($listening) {
                    throw "A service is listening on port $port and may be using Paperclip. Stop it before repairing dependencies. No files were changed."
                }
            }
            $embeddedActive = Test-DeskPostgresRuntimeInUse -ProjectRoot $root
            if ($null -eq $embeddedActive -or $embeddedActive) {
                throw 'Cannot prove embedded PostgreSQL is not using the project runtime. No dependencies or database files were changed.'
            }
            Install-DeskPaperclipTree -Tools $tools -Expected $expected
            if (-not (Test-DeskPaperclipTree -Tools $tools -Expected $expected)) {
                throw "Paperclip $expected installation could not be verified: the locked tree or executable version check failed. Paperclip was not started."
            }
        }
        $script:DeskPaperclipVerifiedRoot = $root
        Write-Host "Paperclip CLI $expected verified."
    } finally { Pop-Location }
}

function Start-LocalPaperclip([string]$ProjectRoot) {
    $root = (Get-Item -LiteralPath $ProjectRoot -ErrorAction Stop).FullName
    # The Windows launcher may already verify this runtime before starting
    # services. Keep verification separate from API readiness.
    if ($script:DeskPaperclipVerifiedRoot -ne $root) {
        Confirm-DeskPaperclipRuntime -ProjectRoot $root
    }
    Write-Host 'Starting Paperclip: npm.cmd start (logs in this console)'
    # Only fixed commands go through cmd; user paths/URLs are never interpolated.
    Start-PaperclipCommand -ProjectRoot $root
}

function Start-PaperclipCommand([string]$ProjectRoot) {
    # Retain the original process handle: Windows PowerShell 5.1's
    # Start-Process -PassThru can lose ExitCode on a quickly exiting child.
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $env:ComSpec
    $info.Arguments = '/d /c npm.cmd start'
    $info.WorkingDirectory = $ProjectRoot
    $info.UseShellExecute = $false # inherit the console; no redirected pipe to fill
    return [Diagnostics.Process]::Start($info)
}

function Get-PaperclipState([string]$PythonExe, [string]$AppFile, [string]$BaseUrl, [int]$TimeoutSec) {
    # Use the dashboard's HTTP client, including its loopback proxy bypass and no-redirect policy.
    $state = & $PythonExe $AppFile --probe-paperclip $BaseUrl --probe-timeout $TimeoutSec
    if ($LASTEXITCODE -ne 0 -or $state -notin 'ok','starting','timeout','refused') {
        throw "Cannot verify $BaseUrl/api/health. Check the probe error above; not starting another server."
    }
    return $state
}

function Test-LocalPaperclipListener([int]$Port = 3100) {
    # Check the OS, not a guessed error string: a timeout can mean either a slow
    # existing listener or no service at all.
    try {
        foreach ($endpoint in [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()) {
            if ($endpoint.Port -eq $Port) { return $true }
        }
        return $false
    } catch { return $null } # unknown is not evidence that a timed-out port is free
}

function Wait-PaperclipReady([string]$BaseUrl, [string]$PythonExe, [string]$AppFile, [string]$ProjectRoot, [int]$StartupTimeout, [switch]$ExistingOnly, [switch]$RequireOwnedStart) {
    $managed = -not $ExistingOnly -and $BaseUrl -in 'http://127.0.0.1:3100', 'http://localhost:3100'
    $proc = $null
    $lastState = 'not probed'
    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($true) {
        if ($proc -and $proc.HasExited) {
            $code = $proc.ExitCode
            $reason = if ($null -eq $code) { 'exit code unavailable' } else { "code $code" }
            throw "Paperclip exited ($reason). See the first server error above. For a PostgreSQL reuse refusal, run .\setup-dashboard.cmd -DiagnosePostgres. Do not remove postmaster.pid or start a second instance."
        }
        $remaining = $StartupTimeout - $timer.Elapsed.TotalSeconds
        if ($remaining -le 0) {
            $hint = if ($managed) { 'Inspect port 3100 with Get-NetTCPConnection -LocalPort 3100 -State Listen.' } else { 'Check the configured host/port.' }
            throw "Paperclip not ready at $BaseUrl/api/health after $StartupTimeout seconds (last probe: $lastState). $hint Check the Paperclip console. Dashboard was not started."
        }
        $seconds = [Math]::Min(5, [int][Math]::Ceiling($remaining))
        $state = Get-PaperclipState -PythonExe $PythonExe -AppFile $AppFile -BaseUrl $BaseUrl -TimeoutSec $seconds
        if ($state -eq 'ok') {
            if ($managed -and $RequireOwnedStart -and -not $proc) {
                throw "A Paperclip service is already responding at $BaseUrl. Its data folder cannot be verified. Stop it and retry, or use -ExistingOnly only if you intend to reuse it."
            }
            return
        }
        if ($state -ne $lastState) { Write-Host "Waiting for Paperclip at $BaseUrl/api/health (probe: $state)..." }
        $lastState = $state
        if (-not $proc -and $state -in 'refused','timeout') {
            if ($managed) {
                $inUse = Test-LocalPaperclipListener
                $mayStart = if ($null -eq $inUse) { $state -eq 'refused' } else { -not $inUse }
                if ($mayStart) {
                    $proc = Start-LocalPaperclip -ProjectRoot $ProjectRoot
                    $timer.Restart() # npm ci happens before startup and is not part of the readiness timeout
                }
            } elseif ($state -eq 'refused') {
                throw "No Paperclip at $BaseUrl. Start that instance yourself or correct -PaperclipUrl. Not starting a local duplicate."
            }
        }
        $delay = [Math]::Min(2000, [Math]::Max(0, $StartupTimeout * 1000 - [int]$timer.ElapsedMilliseconds))
        Start-Sleep -Milliseconds ([int]$delay)
    }
}

# Windows launcher. CLI arguments override dashboard/.env; other keys are preserved.
param(
    [string]$PaperclipUrl,
    [string]$CompanyId,
    [string]$DashboardHost,
    [ValidateRange(1, 65535)][int]$DashboardPort,
    [ValidateRange(1, 3600)][int]$StartupTimeout = 180,
    [switch]$NoBrowser,
    [string]$PythonExe,
    [ValidatePattern('^3\.\d+$')][string]$PythonVersion,
    [switch]$ExistingOnly,
    [switch]$DiagnosePostgres,
    [string]$ConfigPath,
    [string]$DataRoot,
    [ValidateSet('Run','Migrate','Backup','Restore')][string]$StorageAction = 'Run',
    [string]$BackupPath,
    [switch]$StartFresh,
    [switch]$NoRememberDataRoot,
    [Alias('RepairDependencies')][switch]$CheckDependencies,
    [switch]$DiagnoseServices,
    [switch]$ServiceJson,
    [switch]$OpenHerdr,
    [switch]$WithoutHerdr,
    [switch]$ChooseDataFolder,
    [ValidateSet('en','fa')][string]$Language = 'en',
    [switch]$NoDependencyRepair
)
$ErrorActionPreference = 'Stop'

Push-Location -LiteralPath $PSScriptRoot
try {
    if ($ServiceJson -and -not $DiagnoseServices) { throw '-ServiceJson requires -DiagnoseServices.' }
    if ($OpenHerdr -or $DiagnoseServices) {
        if (($OpenHerdr -and $DiagnoseServices) -or $DiagnosePostgres -or $CheckDependencies -or
            $StorageAction -ne 'Run' -or $StartFresh) {
            throw 'Use -DiagnoseServices and -OpenHerdr separately from repair, storage or database-only diagnosis.'
        }
        . (Join-Path $PSScriptRoot 'scripts/windows-python.ps1')
        . (Join-Path $PSScriptRoot 'scripts/windows-herdr.ps1')
        . (Join-Path $PSScriptRoot 'scripts/windows-paperclip.ps1')
        . (Join-Path $PSScriptRoot 'scripts/windows-postgres-check.ps1')
        . (Join-Path $PSScriptRoot 'scripts/windows-services.ps1')
        if (-not $DataRoot) {
            $DataRoot = if ($env:CYRUSASHA_DESK_DATA_ROOT) { $env:CYRUSASHA_DESK_DATA_ROOT }
                else { [Environment]::GetEnvironmentVariable('CYRUSASHA_DESK_DATA_ROOT','User') }
        }
        if ($OpenHerdr) {
            if (-not $DataRoot -or $ConfigPath) { throw '-OpenHerdr requires an existing Team Desk data folder, not a PostgreSQL config.' }
            $DataRoot = Resolve-DeskHerdrLocalPath ([Environment]::ExpandEnvironmentVariables($DataRoot.Trim().Trim('"'))) 'Team Desk data folder'
            if (-not (Test-Path -LiteralPath (Join-Path $DataRoot '.team-desk-storage.json') -PathType Leaf)) {
                throw 'The selected Team Desk data folder is not prepared.'
            }
            $configuration = Get-DeskServiceSettings $DataRoot $PaperclipUrl $DashboardPort
            $binary = Ensure-DeskHerdr -Executable $configuration.HerdrExecutable -InstallRoot (Join-Path $DataRoot 'tools/herdr') -NoInstall
            Write-Host 'Opening Herdr only. Start the desired CLI agent in its terminal, then refresh Find sessions in Team Desk.'
            $receipt = Join-Path $DataRoot 'dashboard/workspace-service/unclean.json'
            $session = $null
            if (Test-Path -LiteralPath $receipt -PathType Leaf) {
                try {
                    $owner = Get-Content -LiteralPath $receipt -Raw | ConvertFrom-Json
                    if ($owner.herdrSession -cmatch '^team-desk-[a-f0-9]{12}$') {
                        $inventory = (& $binary session list --json | Out-String) | ConvertFrom-Json
                        if ($LASTEXITCODE -eq 0 -and @($inventory.sessions | Where-Object {
                            $_.name -ceq $owner.herdrSession -and $_.running -eq $true
                        }).Count) { $session = $owner.herdrSession }
                    }
                } catch { Write-Host 'Could not verify a managed Herdr session; opening Herdr normally.' }
            }
            if ($session) { & $binary --session $session } else { & $binary }
            exit $LASTEXITCODE
        }
        $params = @{DataRoot=$DataRoot; PaperclipUrl=$PaperclipUrl; DashboardPort=$DashboardPort;
            PythonExe=$PythonExe; PythonVersion=$PythonVersion; ConfigPath=$ConfigPath}
        $report = Get-DeskServiceReport @params
        if ($ServiceJson) { $report | ConvertTo-Json -Depth 4 -Compress }
        else {
            Write-Host 'SERVICE CHECK (read-only; this did not start, stop or repair any service)'
            foreach ($row in $report.GetEnumerator()) {
                $value = $row.Value
                if ($value -is [System.Collections.IDictionary]) { $value = $value | ConvertTo-Json -Compress }
                Write-Host "$($row.Key): $value"
            }
            if ($report.paperclipCli -eq 'missing-or-broken' -or $report.herdrCli -eq 'unavailable') {
                Write-Host 'Use -RepairDependencies from the existing data root to verify/repair local runtimes. Active listeners will not be stopped.'
            }
            if ($report.herdrSessions.status -eq 'stopped') {
                Write-Host 'Herdr is installed but no local session is running. Run -OpenHerdr and start one recognized agent before using Linked mode.'
            }
            if ($report.postgres -in 'invalid-pid-file','pid-not-running','listener-owner-differs','probe-failed') {
                Write-Host 'Use -DiagnosePostgres for detail. This launcher does not delete lock files or restart PostgreSQL.'
            }
        }
        exit 0
    }
    if ($CheckDependencies -and ($DiagnosePostgres -or $StorageAction -ne 'Run' -or $ExistingOnly)) {
        throw '-CheckDependencies is a separate local-runtime check and cannot be combined with -ExistingOnly or storage operations.'
    }
    if ($DiagnosePostgres) {
        . (Join-Path $PSScriptRoot 'scripts/windows-postgres-check.ps1')
        Write-Host 'Read-only check. No setup, start/stop, repair or changes to data or lock files.'
        $result = Get-PaperclipDbCheck -ConfigPath $ConfigPath
        Write-Host "DB-CHECK: $result"
        Write-Host 'See docs/SETUP.en.md or docs/SETUP.fa.md (PostgreSQL). A match is not permission to start a second server.'
        exit 0 # a diagnostic report, not a readiness decision
    }
    if ($PSBoundParameters.ContainsKey('ConfigPath')) { throw '-ConfigPath requires -DiagnosePostgres or -DiagnoseServices.' }
    . (Join-Path $PSScriptRoot 'scripts/windows-python.ps1')
    . (Join-Path $PSScriptRoot 'scripts/windows-paperclip.ps1')
    $runtime = Resolve-DashboardPython -PythonExe $PythonExe -PythonVersion $PythonVersion
    $python = $runtime.Executable
    $appFile = Join-Path $PSScriptRoot 'dashboard/app.py'
    Write-Host "Using Python $($runtime.Version): $python"

    $currentDataRoot = [Environment]::GetEnvironmentVariable('CYRUSASHA_DESK_DATA_ROOT', 'User')
    if (-not $currentDataRoot -or ($NoRememberDataRoot -and $env:CYRUSASHA_DESK_DATA_ROOT)) {
        $currentDataRoot = $env:CYRUSASHA_DESK_DATA_ROOT
    }
    $allowStorageRecoveryPrompt = $PSBoundParameters.Count -eq 0 -and
        [Environment]::UserInteractive -and -not [Console]::IsInputRedirected
    if (-not $DataRoot) { $DataRoot = $currentDataRoot }
    if (-not $DataRoot -and $ChooseDataFolder) {
        Add-Type -AssemblyName System.Windows.Forms
        $picker = New-Object Windows.Forms.FolderBrowserDialog
        $picker.Description = if ($Language -eq 'fa') { 'پوشه‌ای برای داده‌ها انتخاب کنید که خارج از پوشهٔ برنامه باشد.' } else { 'Choose a private folder for Team Desk data, outside the app folder.' }
        $picker.ShowNewFolderButton = $true
        try {
            if ($picker.ShowDialog() -ne [Windows.Forms.DialogResult]::OK) {
                Write-Host 'Folder selection canceled. Nothing was started or changed.'
                exit 0
            }
            $DataRoot = $picker.SelectedPath
        } finally { $picker.Dispose() }
    }
    if (-not $DataRoot) { $DataRoot = Read-Host 'Choose an absolute local data folder outside the source repository' }
    if ([string]::IsNullOrWhiteSpace($DataRoot)) { throw 'No storage path selected. Nothing was started.' }
    $DataRoot = [Environment]::ExpandEnvironmentVariables($DataRoot.Trim().Trim('"'))
    $storageTool = Join-Path $PSScriptRoot 'dashboard/storage_root.py'
    $pgCtl = Join-Path $PSScriptRoot 'node_modules/@embedded-postgres/windows-x64/native/bin/pg_ctl.exe'
    $oldHome = if ($env:PAPERCLIP_HOME) { $env:PAPERCLIP_HOME } else { Join-Path $HOME '.paperclip' }
    $migrationSource = if ($currentDataRoot) { $currentDataRoot } else { $oldHome }
    $migrationAction = if ($currentDataRoot) { 'relocate' } else { 'migrate' }
    if($StorageAction -ne 'Run'){
        $other = if ($StorageAction -eq 'Migrate') { $migrationSource } else { $BackupPath }
        if (-not $other) { throw 'Provide -BackupPath for Backup or Restore.' }
        $action = if ($StorageAction -eq 'Migrate') { $migrationAction } else { $StorageAction.ToLowerInvariant() }
        $storageArgs = @($action, $DataRoot, '--other', $other, '--pg-ctl', $pgCtl)
        if ($StorageAction -eq 'Restore') {
            $storageArgs += '--desktop-guard'
            if ($currentDataRoot) { $storageArgs += @('--active-root', $currentDataRoot) }
            else { $storageArgs += @('--legacy-home', $oldHome) }
        }
        & $python $storageTool @storageArgs
        if ($LASTEXITCODE -ne 0) { throw 'Storage operation failed. No new storage path was activated.' }
        if ($StorageAction -ne 'Backup' -and -not $NoRememberDataRoot) {
            [Environment]::SetEnvironmentVariable('CYRUSASHA_DESK_DATA_ROOT', (Get-Item -LiteralPath $DataRoot).FullName, 'User')
        }
        exit 0
    }
    if ($CheckDependencies) {
        # Validate the destination without preparing, moving or activating a data store.
        $selected = & $python -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from storage_root import physical_location; print(physical_location(sys.argv[2]))' (Split-Path $storageTool -Parent) $DataRoot
        if ($LASTEXITCODE -or -not $selected) { throw 'A separate local dependency folder could not be validated.' }
        $DataRoot = [string]$selected
        if (-not (Test-Path -LiteralPath (Join-Path $DataRoot '.team-desk-storage.json') -PathType Leaf)) {
            throw '-CheckDependencies requires a prepared Team Desk data folder. For a new folder use normal setup.'
        }
    } elseif (-not (Test-Path -LiteralPath (Join-Path $DataRoot '.team-desk-storage.json')) -and -not $StartFresh -and
        ($currentDataRoot -or (Test-Path -LiteralPath (Join-Path $oldHome 'instances')) -or (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'dashboard/state')) -or
         (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'dashboard/.env')))) {
        if ($ChooseDataFolder) {
            Add-Type -AssemblyName System.Windows.Forms
            $question = if ($Language -eq 'fa') {
                @('داده‌های قبلی میز کار پیدا شد.',
                  'Yes: داده‌های قبلی را به پوشهٔ انتخاب‌شده کپی کن. ابتدا میز کار قبلی را ببندید.',
                  'No: یک فضای خالی بساز. داده‌های قبلی دست‌نخورده می‌مانند.',
                  'Cancel: انصراف؛ هیچ چیز تغییر نمی‌کند.') -join [Environment]::NewLine
            } else {
                @('Existing Team Desk data was found.',
                  'Yes: copy the existing data to the selected folder (close the running apps first).',
                  'No: start with an empty workspace, keeping the original data untouched.',
                  'Cancel: keep everything as it is.') -join [Environment]::NewLine
            }
            $caption = if ($Language -eq 'fa') { 'میز کار تیمی | داده‌های قبلی' } else { 'Team Desk - Existing data' }
            $answer = [Windows.Forms.MessageBox]::Show($question, $caption,
                'YesNoCancel', 'Question', 'Button3')
            $choice = switch ($answer.ToString()) { 'Yes' { 'M' }; 'No' { 'N' }; default { '' } }
        } else {
            $choice = Read-Host 'Existing local data found. Close both apps, then type M to copy it, N to start fresh, or Enter to cancel'
        }
        if ($choice -eq 'M') {
            & $python $storageTool $migrationAction $DataRoot --other $migrationSource --pg-ctl $pgCtl
        } elseif ($choice -eq 'N') {
            & $python $storageTool setup $DataRoot
        } else { throw 'Cancelled; no storage was changed.' }
    } else {
        & $python $storageTool setup $DataRoot
    }
    $storageExit = $LASTEXITCODE
    if ($storageExit -eq 78 -and $allowStorageRecoveryPrompt) {
        Write-Host "Incomplete data folder: $DataRoot"
        Write-Host 'The launcher will not modify that folder, create an empty workspace, or switch paths automatically.'
        Write-Host 'Looking for complete Team Desk data folders nearby...'
        $rawCandidates = & $python $storageTool discover-recovery $DataRoot
        $recoveryCandidates = @()
        if ($LASTEXITCODE -eq 0 -and $rawCandidates) {
            $recoveryCandidates = @($rawCandidates | ConvertFrom-Json | Where-Object { $_ })
        }
        if ($recoveryCandidates.Count) {
            for ($i = 0; $i -lt $recoveryCandidates.Count; $i++) {
                Write-Host ("  [{0}] {1}" -f ($i + 1), $recoveryCandidates[$i])
            }
        } else { Write-Host 'No complete data folder was found nearby. Restore a backup with manage-storage.cmd, or enter a prepared folder.' }
        while ($storageExit -ne 0) {
            $choice = Read-Host 'Select a listed number, B to enter another folder, or Enter to cancel'
            if ([string]::IsNullOrWhiteSpace($choice)) { throw 'Cancelled. The saved path is unchanged; nothing was started.' }
            [int]$index = 0
            if ([int]::TryParse($choice, [ref]$index) -and $index -ge 1 -and $index -le $recoveryCandidates.Count) {
                $DataRoot = $recoveryCandidates[$index - 1]
            } elseif ($choice -eq 'B') {
                $folder = Read-Host 'Enter the absolute path to an existing Team Desk data folder (Enter returns to the menu)'
                if ([string]::IsNullOrWhiteSpace($folder)) { continue }
                $DataRoot = [Environment]::ExpandEnvironmentVariables($folder.Trim().Trim('"'))
            } else {
                Write-Host 'Choose a number shown above, B, or Enter.'
                continue
            }
            & $python $storageTool open $DataRoot
            $storageExit = $LASTEXITCODE
            if ($storageExit -eq 1) { Write-Host 'Choose a prepared data folder, or cancel and restore a backup with manage-storage.cmd.' }
        }
    }
    if ($storageExit -eq 78) {
        Write-Host "Incomplete data folder: $DataRoot"
        throw 'Use -DataRoot with a verified prepared data folder, or restore a complete backup with manage-storage.cmd. Nothing was started.'
    }
    if ($storageExit -ne 0) { throw 'Storage setup did not complete. Nothing was started.' }
    if (-not $CheckDependencies) { $DataRoot = (Get-Item -LiteralPath $DataRoot).FullName }
    $env:CYRUSASHA_DESK_DATA_ROOT = $DataRoot
    $env:PAPERCLIP_HOME = Join-Path $DataRoot 'paperclip'
    $env:CYRUSASHA_DESK_WORK_DIR = Join-Path $DataRoot 'work'
    Write-Host "Private data folder: $DataRoot"
    $envFile = Join-Path $DataRoot 'dashboard/.env'
    $exists = Test-Path -LiteralPath $envFile
    $source = if ($exists) { $envFile } else { Join-Path $PSScriptRoot 'dashboard/.env.example' }
    $updates = @{}
    $keys = @{ PaperclipUrl='PAPERCLIP_API_URL'; CompanyId='PAPERCLIP_COMPANY_ID'; DashboardHost='DASHBOARD_HOST'; DashboardPort='DASHBOARD_PORT' }
    foreach ($name in $keys.Keys) {
        if ($PSBoundParameters.ContainsKey($name)) {
            $value = [string]$PSBoundParameters[$name]
            if ($value -match '[\r\n]') { throw "$name must be a single line." }
            $updates[$keys[$name]] = $value
        }
    }
    # Keep comments, API key, Herdr map and all unspecified settings on reruns.
    $lines = @(foreach ($line in [IO.File]::ReadAllLines($source)) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=' -and $updates.ContainsKey($Matches[1])) { continue }
        $line
    })
    foreach ($key in $updates.Keys) { $lines += "$key=$($updates[$key])" }
    $baseUrl = $env:PAPERCLIP_API_URL
    $herdrExe = $env:HERDR_DESK_EXE
    foreach ($line in $lines) {
        if ($line -match '^\s*PAPERCLIP_API_URL\s*=(.*)$') { $baseUrl = $Matches[1].Trim().Trim('"').Trim("'") }
    }
    # The saved UI override wins over .env; only read the non-secret executable field.
    foreach ($line in $lines) {
        if ($line -match '^\s*HERDR_DESK_EXE\s*=\s*(.+)$') { $herdrExe = $Matches[1].Trim().Trim('"').Trim("'") }
    }
    $deskSettings = Join-Path $DataRoot 'dashboard/state/settings.json'
    if (Test-Path -LiteralPath $deskSettings) {
        try {
            $deskSettingsDoc = Get-Content -LiteralPath $deskSettings -Raw | ConvertFrom-Json
            $savedHerdr = $deskSettingsDoc.herdr.executable
            if ($savedHerdr) { $herdrExe = $savedHerdr }
        } catch { Write-Host 'Saved dashboard settings could not be parsed; checking the configured Herdr executable instead.' }
    }
    if (-not $baseUrl) { $baseUrl = 'http://127.0.0.1:3100' }
    $baseUrl = $baseUrl.TrimEnd('/')
    $uri = [uri]$baseUrl
    if (-not $uri.IsAbsoluteUri -or $uri.Scheme -notin 'http','https' -or $uri.UserInfo -or $uri.Query -or $uri.Fragment) {
        throw 'PAPERCLIP_API_URL must be an HTTP(S) base URL without credentials, query or fragment.'
    }

    . (Join-Path $PSScriptRoot 'scripts/windows-services.ps1')
    if (-not $WithoutHerdr) {
        . (Join-Path $PSScriptRoot 'scripts/windows-herdr.ps1')
        $herdrPath = Ensure-DeskHerdr -Executable $herdrExe -InstallRoot (Join-Path $DataRoot 'tools/herdr') -NoInstall:$NoDependencyRepair
        $env:HERDR_DESK_EXE = $herdrPath
        $env:Path = (Split-Path -Parent $herdrPath) + [IO.Path]::PathSeparator + $env:Path
    } else {
        Write-Host 'Herdr prerequisite explicitly skipped; use manual operation if Herdr is unavailable.'
    }
    if ($CheckDependencies) {
        $guardUrl = if ($uri.IsLoopback) { $baseUrl } else { 'http://127.0.0.1:3100' }
        Confirm-DeskPaperclipRuntime -ProjectRoot $PSScriptRoot -BaseUrl $guardUrl
        Write-Host 'Dependency check complete. No server or dashboard was started; the saved data folder is unchanged.'
        exit 0
    }

    if (-not $ExistingOnly -and $uri.Scheme -eq 'http' -and $uri.Host -in 'localhost','127.0.0.1' -and
        $uri.AbsolutePath -eq '/') {
        $serviceConfig = Get-DeskServiceSettings $DataRoot $baseUrl $DashboardPort
        $port = if ($DashboardPort) { $DashboardPort } else { $serviceConfig.DeskPort }
        if (-not $port) { $port = 8000 }
        $tools = Get-DeskPaperclipToolchain
        Confirm-DeskPaperclipRuntime -ProjectRoot $PSScriptRoot -BaseUrl $baseUrl -NoInstall:$NoDependencyRepair
        if (-not $exists -or $updates.Count) { [IO.File]::WriteAllLines($envFile, [string[]]$lines) }
        $argsManaged = @('-B', (Join-Path $PSScriptRoot 'scripts/windows-workspace.py'), '--root', $DataRoot,
            '--node', $tools.Node, '--url', $baseUrl, '--api-port', $uri.Port, '--desk-port', $port, '--timeout', $StartupTimeout)
        if (-not $WithoutHerdr) { $argsManaged += @('--herdr', $herdrPath) }
        if (-not $NoBrowser) { $argsManaged += '--browser' }
        if (-not $NoRememberDataRoot) { $argsManaged += '--remember' }
        & $python @argsManaged
        exit $LASTEXITCODE
    }
    if ($NoDependencyRepair) { throw 'Verified-only startup requires the owned local HTTP workspace. No service was started.' }
    if ($ExistingOnly -or -not $uri.IsLoopback) {
        Write-Host 'Using the configured Paperclip service; local installation skipped.'
    }
    # Readiness checks for a live responder before Start-LocalPaperclip may perform npm ci.
    Wait-PaperclipReady -BaseUrl $baseUrl -PythonExe $python -AppFile $appFile -ProjectRoot $PSScriptRoot -StartupTimeout $StartupTimeout -ExistingOnly:$ExistingOnly -RequireOwnedStart
    Write-Host "Paperclip ready at $baseUrl. The dashboard uses the only company, or the configured PAPERCLIP_COMPANY_ID."
    if (-not $exists -or $updates.Count) { [IO.File]::WriteAllLines($envFile, [string[]]$lines) }
    if (-not $NoRememberDataRoot) { [Environment]::SetEnvironmentVariable('CYRUSASHA_DESK_DATA_ROOT', $DataRoot, 'User') }

    . (Join-Path $PSScriptRoot 'scripts/windows-services.ps1')
    $dashboardExit = Invoke-DeskDashboardChild -Python $python -AppFile $appFile -OpenBrowser:(-not $NoBrowser)
    exit $dashboardExit
} catch {
    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    Pop-Location
}

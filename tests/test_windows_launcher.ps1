# Offline Windows PowerShell 5.1 regression: powershell.exe -NoProfile -File tests/test_windows_launcher.ps1
# No Python, PyManager, npm, network, or changes to the machine's Python registrations required.
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$id = [guid]::NewGuid().ToString()
$fixture = Join-Path ([IO.Path]::GetTempPath()) "Paperclip launcher test $id"
$registry = "HKCU:\Software\PaperclipLauncherTest-$id"
$oldEnv = @{}
foreach ($name in 'Path','LOCALAPPDATA','ProgramFiles','ProgramFiles(x86)','ProgramW6432','SystemDrive','PAPERCLIP_HOME','CYRUSASHA_DESK_DATA_ROOT','CYRUSASHA_DESK_WORK_DIR','HERDR_DESK_EXE','DESK_TEST_GATE_ROOT','DESK_TEST_HERDR_FAILURE') {
    $oldEnv[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

try {
    New-Item -ItemType Directory -Path $fixture | Out-Null
    $template = Join-Path $fixture 'shim.exe'
    Add-Type -OutputType ConsoleApplication -OutputAssembly $template -TypeDefinition @'
using System;
using System.IO;
class Shim {
    static int Main(string[] args) {
        string exe = typeof(Shim).Assembly.Location;
        File.AppendAllText(exe + ".calls", string.Join("|", args) + "\n");
        if (args.Length == 4 && args[0] == "-I" && args[1] == "-S" && args[2] == "-c" && args[3].Contains("sys.executable")) {
            if (!File.Exists(exe + ".json")) return 2;
            string json = File.ReadAllText(exe + ".json");
            Console.WriteLine(System.Text.RegularExpressions.Regex.Replace(json, @"[^\x00-\x7f]", m => @"\u" + ((int)m.Value[0]).ToString("x4")));
            return 0;
        }
        if (args.Length == 5 && args[0] == "-B" && args[1] == "-c" && args[2].Contains("physical_location")) {
            Console.WriteLine(args[4]);
            return 0;
        }
        if (args.Length >= 3 && Path.GetFileName(args[0]) == "storage_root.py" && args[1] == "setup") {
            Directory.CreateDirectory(Path.Combine(args[2], "dashboard"));
            return 0;
        }
        if (args.Length > 2 && args[0] == "-B" && Path.GetFileName(args[1]) == "windows-workspace.py") return 0;
        if (args.Length == 5 && File.Exists(args[0]) && args[1] == "--probe-paperclip" && args[3] == "--probe-timeout") {
            Console.WriteLine("ok");
            return 0;
        }
        return args.Length == 1 && File.Exists(args[0]) && Path.GetFileName(args[0]) == "app.py" ? 0 : 3;
    }
}
'@
    function New-TestPython([string]$Dir, [int[]]$Version, [string]$Reports, [string]$Name = 'python.exe') {
        New-Item -ItemType Directory -Path $Dir -Force | Out-Null
        $exe = Join-Path $Dir $Name
        Copy-Item -LiteralPath $template -Destination $exe
        if (-not $Reports) { $Reports = $exe }
        [IO.File]::WriteAllText("$exe.json", (@{executable=$Reports; version=$Version} | ConvertTo-Json -Compress))
        return $exe
    }

    # Isolate PATH and the ordinary fallback directories from any real installations.
    $env:LOCALAPPDATA = Join-Path $fixture 'User Data'
    $env:ProgramFiles = Join-Path $fixture 'Program Files'
    ${env:ProgramFiles(x86)} = $env:ProgramFiles
    $env:ProgramW6432 = $env:ProgramFiles
    $env:SystemDrive = $fixture
    $real314 = New-TestPython "$fixture\Real Python 314" (3,14,4)
    $front314 = New-TestPython "$fixture\Python on PATH" (3,14,4) $real314
    $old = New-TestPython "$fixture\Old on PATH" (3,9,19)
    $fallback315 = New-TestPython "$env:LOCALAPPDATA\Programs\Python\Python315" (3,15,0)
    $registered = New-TestPython "$fixture\Registered off PATH" (3,15,1)
    $store = New-TestPython "$env:LOCALAPPDATA\Microsoft\WindowsApps" (3,99,0)
    $manager = New-TestPython "$env:ProgramFiles\PyManager" (3,99,0) -Name 'py.exe'
    $env:Path = ((@($store,$manager,$old,$front314) | ForEach-Object { Split-Path $_ -Parent }) -join ';')

    # A private PEP 514 tree: try both the default install directory and ExecutablePath.
    $key = "$registry\PythonCore\3.15\InstallPath"
    New-Item -Path $key -Value (Split-Path $registered -Parent) -Force | Out-Null
    . (Join-Path $project 'scripts/windows-python.ps1')
    $readRegistry = ${function:Get-RegisteredPythonPaths}
    & {
        function Get-RegisteredPythonPaths { & $readRegistry -Roots $registry }
        if ((Resolve-DashboardPython).Executable -ne $registered) { throw 'Missed a newer, off-PATH registry install' }
        New-ItemProperty -LiteralPath $key -Name ExecutablePath -Value $registered -PropertyType String | Out-Null
        Set-Item -LiteralPath $key -Value "$fixture\Missing directory"
        if ((Resolve-DashboardPython).Executable -ne $registered) { throw 'Ignored the PEP 514 ExecutablePath' }
        Remove-ItemProperty -LiteralPath $key -Name ExecutablePath
        if ((Resolve-DashboardPython).Executable -ne $fallback315) { throw 'Missed the per-user Python315 directory' }
        $selected = Resolve-DashboardPython -PythonVersion '3.14'
        if ($selected.Executable -ne $real314 -or $selected.Version -ne [version]'3.14.4') { throw 'Did not use sys.executable for the requested minor' }
        if ((Resolve-DashboardPython -PythonExe $real314).Executable -ne $real314) { throw 'Ignored an explicit path' }
        foreach ($invalid in @(@{PythonExe=$old}, @{PythonExe=$manager}, @{PythonExe=$store},
                              @{PythonExe="$fixture\missing.exe"}, @{PythonExe=$real314;PythonVersion='3.15'})) {
            $failed = $false
            try { $null = Resolve-DashboardPython @invalid } catch { $failed = $_.Exception.Message -like 'No working Python*' }
            if (-not $failed) { throw 'Accepted an invalid explicit interpreter or silently fell back' }
        }
    }
    if ((Test-Path "$store.calls") -or (Test-Path "$manager.calls")) { throw 'Invoked a Store alias or py.exe' }

    # Entry-point integration: same real executable probes Paperclip and starts dashboard/app.py.
    $setup = Join-Path $fixture 'setup-dashboard.ps1'
    Copy-Item (Join-Path $project 'setup-dashboard.ps1') $setup
    Copy-Item (Join-Path $project 'scripts') $fixture -Recurse
    $dashboard = Join-Path $fixture 'dashboard'
    New-Item -ItemType Directory -Path $dashboard | Out-Null
    $appFile = Join-Path $dashboard 'app.py'
    [IO.File]::WriteAllText($appFile, '')
    [IO.File]::WriteAllText("$dashboard\.env.example", "# keep this comment`r`n")
    $dataRoot=Join-Path $fixture 'data root outside source'
    & $setup -DataRoot $dataRoot -StartFresh -NoRememberDataRoot -PythonExe $front314 -PythonVersion '3.14' -PaperclipUrl 'http://localhost:3200' -ExistingOnly -WithoutHerdr -NoBrowser
    if ($LASTEXITCODE -ne 0) { throw 'Setup failed with an explicit interpreter' }
    $calls = [IO.File]::ReadAllLines("$real314.calls")
    if ($calls -notcontains "$appFile|--probe-paperclip|http://localhost:3200|--probe-timeout|5" -or $calls[-1] -ne $appFile) {
        throw 'Wrong executable, URL or arguments for readiness/dashboard launch'
    }
    $saved = [IO.File]::ReadAllLines("$dataRoot\dashboard\.env")
    if ($saved -notcontains '# keep this comment' -or $saved -notcontains 'PAPERCLIP_API_URL=http://localhost:3200') { throw 'Lost .env settings' }
    if ($env:PAPERCLIP_HOME -ne (Join-Path $dataRoot 'paperclip')) { throw 'Wrong Paperclip storage path' }
    if ($env:CYRUSASHA_DESK_WORK_DIR -ne (Join-Path $dataRoot 'work')) { throw 'Wrong private work path' }
    # Fixture functions prove that the user entry point gates startup, not just the helper.
    $env:DESK_TEST_GATE_ROOT = $fixture
    $gate = Join-Path $fixture 'deps.calls'
    @'
function Ensure-DeskHerdr([string]$Executable,[string]$InstallRoot) {
    Add-Content -LiteralPath (Join-Path $env:DESK_TEST_GATE_ROOT 'deps.calls') -Value 'herdr'
    if ($env:DESK_TEST_HERDR_FAILURE) { throw 'Herdr blocked by test fixture.' }
    if ((Split-Path -Leaf $InstallRoot) -ne 'herdr') { throw 'Unexpected managed Herdr location' }
    return (Join-Path $InstallRoot 'herdr.exe')
}
'@ | Set-Content -LiteralPath (Join-Path $fixture 'scripts/windows-herdr.ps1')
    @'
function Get-DeskPaperclipToolchain { return @{Node=(Join-Path $env:DESK_TEST_GATE_ROOT 'synthetic node.exe')} }
function Confirm-DeskPaperclipRuntime([string]$ProjectRoot, [string]$BaseUrl) {
    Add-Content -LiteralPath (Join-Path $env:DESK_TEST_GATE_ROOT 'deps.calls') -Value 'paperclip'
}
function Wait-PaperclipReady([string]$BaseUrl,[string]$PythonExe,[string]$AppFile,[string]$ProjectRoot,[int]$StartupTimeout,[switch]$ExistingOnly,[switch]$RequireOwnedStart) {
    if (-not $ExistingOnly) { Confirm-DeskPaperclipRuntime -ProjectRoot $ProjectRoot -BaseUrl $BaseUrl }
    Add-Content -LiteralPath (Join-Path $env:DESK_TEST_GATE_ROOT 'deps.calls') -Value 'api'
}
'@ | Set-Content -LiteralPath (Join-Path $fixture 'scripts/windows-paperclip.ps1')
    [IO.File]::WriteAllText((Join-Path $dataRoot '.team-desk-storage.json'), '{}')
    & $setup -CheckDependencies -DataRoot $dataRoot -NoRememberDataRoot -PythonExe $front314 -NoBrowser
    if ($LASTEXITCODE -ne 0 -or ((Get-Content -LiteralPath $gate) -join ',') -ne 'herdr,paperclip') {
        throw 'Dependency-only mode did not validate both runtimes without starting service.'
    }
    Clear-Content -LiteralPath $gate
    & $setup -DataRoot $dataRoot -NoRememberDataRoot -PythonExe $front314 -NoBrowser
    if ($LASTEXITCODE -ne 0 -or ((Get-Content -LiteralPath $gate) -join ',') -ne 'herdr,paperclip') {
        throw 'Managed setup did not verify runtimes before calling its supervisor.'
    }
    $supervisorCall = [IO.File]::ReadAllLines("$real314.calls")[-1]
    if ($supervisorCall -notlike '-B|*windows-workspace.py|--root|*|--node|*|--url|http://localhost:3200|*|--herdr|*herdr.exe' -or
        $supervisorCall -like '*--remember*' -or $supervisorCall -like '*--browser*') {
        throw 'Wrong supervisor delegation or lost no-remember/no-browser flags.'
    }
    if ($env:HERDR_DESK_EXE -notlike "$dataRoot*herdr.exe") { throw 'Verified Herdr not forwarded to dashboard' }
    Clear-Content -LiteralPath $gate
    $env:DESK_TEST_HERDR_FAILURE = '1'
    & $setup -DataRoot $dataRoot -NoRememberDataRoot -PythonExe $front314 -NoBrowser
    if ($LASTEXITCODE -eq 0 -or ((Get-Content -LiteralPath $gate) -join ',') -ne 'herdr') {
        throw 'Launcher continued despite missing verified Herdr.'
    }
    Write-Host 'Windows interpreter discovery, dependency gates and launch tests passed.'
} finally {
    foreach ($name in $oldEnv.Keys) { [Environment]::SetEnvironmentVariable($name, $oldEnv[$name], 'Process') }
    if (Test-Path -LiteralPath $registry) { Remove-Item -LiteralPath $registry -Recurse -Force }
    if (Test-Path -LiteralPath $fixture) { Remove-Item -LiteralPath $fixture -Recurse -Force }
}
exit 0

param(
    [ValidateSet('en','fa')][string]$Language,
    [string]$DataRoot, [switch]$IncludeHerdr,
    [ValidateSet('Status','InstallPaperclip','InstallHerdr','StartPaperclip','StartFull','OpenHerdr','OpenDashboard','StartDashboard','StopWorkspace','RestartWorkspace','VerifyUi')][string]$Operation
)
$ErrorActionPreference = 'Stop'
# Match the GUI reader when this script runs as a redirected Windows PowerShell worker.
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$project = Split-Path -Parent $PSScriptRoot
$launcher = Join-Path $project 'setup-dashboard.ps1'
$ps = Join-Path $PSHOME 'powershell.exe'
if (-not (Test-Path -LiteralPath $ps -PathType Leaf)) {
    $ps = Join-Path $env:WINDIR 'System32/WindowsPowerShell/v1.0/powershell.exe'
}
. (Join-Path $PSScriptRoot 'windows-herdr.ps1')

function Resolve-ServiceRoot([string]$Path, [switch]$Prepared) {
    if (-not $Path) { if ($Prepared) { throw 'Choose a prepared data folder first.' }; return }
    $absolute = Resolve-DeskHerdrLocalPath ($Path.Trim()) 'Team Desk data folder'
    if (($absolute -match '^[a-zA-Z]:\\$' -or $absolute -match '[\x00-\x1f"]') -or $absolute.StartsWith($project.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $absolute.TrimEnd('\') -ieq $project.TrimEnd('\')) { throw 'Select a local data folder outside the source checkout.' }
    if ($Prepared) {
        . (Join-Path $PSScriptRoot 'windows-python.ps1')
        $python = (Resolve-DashboardPython).Executable
        $code = 'import sys; sys.path.insert(0, sys.argv[1]); from storage_root import physical_location; print(physical_location(sys.argv[2]))'
        $resolved = & $python -B -c $code (Join-Path $project 'dashboard') $absolute
        if ($LASTEXITCODE -ne 0 -or -not $resolved) { throw 'Could not validate the selected data folder.' }
        $absolute = ([string]$resolved).Trim()
        if (-not (Test-Path -LiteralPath (Join-Path $absolute '.team-desk-storage.json') -PathType Leaf)) {
            throw 'Choose a prepared Team Desk data folder. Use Storage Manager for a new folder or restore.'
        }
    }
    return $absolute.TrimEnd('\')
}
function Quote-ServiceArgument([string]$Value) {
    if ($Value -match '[\x00-\x1f"]') { throw 'Invalid character in process argument.' }
    return '"' + [regex]::Replace($Value, '\\+$', '$0$0') + '"'
}

if (-not $Language) {
    $savedLanguage = [Environment]::GetEnvironmentVariable('CYRUSASHA_DESK_LANGUAGE','User')
    $Language = if ($savedLanguage -in 'en','fa') { $savedLanguage }
                elseif ([Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName -eq 'fa') { 'fa' }
                else { 'en' }
}
$fa = $Language -eq 'fa'
function Tr([string]$English, [string]$Persian) { if ($fa) { return $Persian }; return $English }
function Get-DeskLaunchDecision([string]$Dashboard, [string]$Paperclip) {
    if ($Dashboard -eq 'live' -and $Paperclip -in 'live','external-not-probed') { return 'Open' }
    if ($Dashboard -eq 'stopped' -and $Paperclip -eq 'stopped') { return 'Start' }
    return 'Block'
}
if ($Operation -and $Operation -ne 'VerifyUi') {
    try {
        if ($Operation -eq 'Status') {
            $parameters = @{DiagnoseServices=$true; ServiceJson=$true}
            if ($DataRoot) { $parameters.DataRoot = Resolve-ServiceRoot $DataRoot }
            & $launcher @parameters
            exit $LASTEXITCODE
        }
        . (Join-Path $PSScriptRoot 'windows-paperclip.ps1')
        . (Join-Path $PSScriptRoot 'windows-services.ps1')
        if ($Operation -in 'StopWorkspace','RestartWorkspace') {
            $DataRoot = Resolve-ServiceRoot $DataRoot -Prepared
            $cfg = Get-DeskServiceSettings $DataRoot
            . (Join-Path $PSScriptRoot 'windows-python.ps1')
            $python = (Resolve-DashboardPython).Executable
            $env:PYTHONIOENCODING = 'utf-8'
            $control = Join-Path $PSScriptRoot 'workspace-control.py'
            $mode = & $python -B $control $DataRoot $cfg.DeskPort
            if ($LASTEXITCODE -ne 0 -or $mode -notin 'paperclip-only','paperclip-herdr') {
                throw (Tr 'Could not verify shutdown of this workspace. No new service was started.' 'توقف این فضای کاری تأیید نشد. سرویس تازه‌ای راه نیفتاد.')
            }
            if ($Operation -eq 'StopWorkspace') { exit 0 }
            & $launcher -DataRoot $DataRoot -NoRememberDataRoot -WithoutHerdr:($mode -eq 'paperclip-only') -Language $Language
            exit $LASTEXITCODE
        }
        if ($Operation -in 'OpenDashboard','StartDashboard') {
            $DataRoot = Resolve-ServiceRoot $DataRoot
            if (-not $DataRoot) { throw (Tr 'Choose a data folder first.' 'ابتدا پوشهٔ داده‌ها را انتخاب کنید.') }
            $cfg = Get-DeskServiceSettings $DataRoot
            $base = "http://127.0.0.1:$($cfg.DeskPort)"
            $dashboardState = Test-DeskHealthEndpoint $base dashboard
            $paperclipState = Test-DeskHealthEndpoint ($cfg.Paperclip.TrimEnd('/') + '/') paperclip
            switch (Get-DeskLaunchDecision $dashboardState $paperclipState) {
                Open {
                    if (-not (Test-Path -LiteralPath (Join-Path $DataRoot '.team-desk-storage.json') -PathType Leaf)) {
                        throw (Tr 'Select the data folder of the running dashboard.' 'پوشهٔ داده‌های داشبوردی را که باز است انتخاب کنید.')
                    }
                    Start-Process -FilePath "$base/?lang=$Language"
                    exit 0
                }
                Start {
                    if ($Operation -ne 'StartDashboard') { throw (Tr 'The dashboard stopped. Click Open Dashboard again to start it.' 'داشبورد متوقف شد. دوباره «باز کردن داشبورد» را بزنید تا راه بیفتد.') }
                    if ($cfg.Paperclip -notmatch '^http://(?:127\.0\.0\.1|localhost)(?::[0-9]+)?/?$') {
                        throw (Tr 'Use a local Paperclip address to start this workspace.' 'برای راه‌اندازی این فضای کاری، آدرس محلی Paperclip لازم است.')
                    }
                    $env:CYRUSASHA_DESK_LAUNCH_LANGUAGE = $Language
                    & $launcher -DataRoot $DataRoot -ChooseDataFolder -WithoutHerdr:(-not $IncludeHerdr) -Language $Language
                    exit $LASTEXITCODE
                }
                default {
                    throw (Tr 'The services did not pass the startup check. No second instance was started.' 'وضعیت سرویس‌ها تأیید نشد؛ برای محافظت از داده‌ها نسخهٔ دوم اجرا نشد.')
                }
            }
        }
        $DataRoot = Resolve-ServiceRoot $DataRoot -Prepared
        $cfg = Get-DeskServiceSettings $DataRoot
        switch ($Operation) {
            InstallPaperclip {
                . (Join-Path $PSScriptRoot 'windows-paperclip.ps1')
                Confirm-DeskPaperclipRuntime -ProjectRoot $project -BaseUrl $cfg.Paperclip 6>$null
            }
            InstallHerdr {
                $null = Ensure-DeskHerdr -Executable $cfg.HerdrExecutable -InstallRoot (Join-Path $DataRoot 'tools/herdr') 6>$null
            }
            OpenHerdr { & $launcher -DataRoot $DataRoot -OpenHerdr; exit $LASTEXITCODE }
            { $_ -in 'StartPaperclip','StartFull' } {
                $uri = $null
                if (-not [Uri]::TryCreate($cfg.Paperclip, [UriKind]::Absolute, [ref]$uri) -or
                    $uri.Scheme -ne 'http' -or $uri.Host -notin 'localhost','127.0.0.1' -or
                    $uri.AbsolutePath -ne '/' -or $uri.UserInfo -or $uri.Query -or $uri.Fragment) {
                    throw 'Managed startup needs a local HTTP Paperclip address; no remote connection was made.'
                }
                & $launcher -DataRoot $DataRoot -NoRememberDataRoot -NoDependencyRepair -WithoutHerdr:($Operation -eq 'StartPaperclip')
                exit $LASTEXITCODE
            }
        }
        exit 0
    } catch {
        # Keep the precise trusted helper reason on the local desktop only.
        [Console]::Error.WriteLine($_.Exception.Message)
        exit 1
    }
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
if (-not $DataRoot) {
    $DataRoot = [Environment]::GetEnvironmentVariable('CYRUSASHA_DESK_DATA_ROOT','User')
    if (-not $DataRoot) { $DataRoot = $env:CYRUSASHA_DESK_DATA_ROOT }
}

$form = New-Object Windows.Forms.Form
$form.Text = Tr 'Team Desk | Service Manager' 'تیم‌دسک | مدیریت سرویس‌ها'
$form.StartPosition = 'CenterScreen'
$form.ClientSize = [Drawing.Size]::new(600,456)
$form.MinimumSize = [Drawing.Size]::new(510,430)
$form.Font = [Drawing.Font]::new('Segoe UI', 10)
$ink = [Drawing.Color]::FromArgb(18,38,57)
$quiet = [Drawing.Color]::FromArgb(71,91,108)
$line = [Drawing.Color]::FromArgb(209,221,230)
$gold = [Drawing.Color]::FromArgb(244,199,111)
$heroBackground = [Drawing.Color]::FromArgb(17,43,65)
$form.ForeColor = $ink
$form.BackColor = [Drawing.Color]::FromArgb(238,244,248)
$form.AutoScaleDimensions = [Drawing.SizeF]::new(96,96)
$form.AutoScaleMode = 'Dpi'
if ($fa) { $form.RightToLeft = 'Yes'; $form.RightToLeftLayout = $true }
$layout = New-Object Windows.Forms.FlowLayoutPanel
$layout.Dock = 'Fill'; $layout.FlowDirection = 'TopDown'; $layout.WrapContents = $false
$layout.AutoScroll = $true; $layout.Padding = [Windows.Forms.Padding]::new(22,14,22,16)
$form.Controls.Add($layout)
function Add-Label([object]$Parent, [string]$Text) {
    $label = New-Object Windows.Forms.Label
    $label.AutoSize = $true; $label.MaximumSize = [Drawing.Size]::new(560,0); $label.Text = $Text
    $label.Margin = [Windows.Forms.Padding]::new(4,6,4,4)
    $Parent.Controls.Add($label)
    return $label
}
function Add-Row {
    $row = New-Object Windows.Forms.FlowLayoutPanel
    $row.AutoSize = $true; $row.WrapContents = $false
    $layout.Controls.Add($row)
    return $row
}
function Add-Button([object]$Row, [string]$Text, [scriptblock]$Handler) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $Text; $button.AutoSize = $true; $button.UseVisualStyleBackColor = $true
    $button.MinimumSize = [Drawing.Size]::new(112,40)
    $button.FlatStyle = 'Flat'; $button.UseVisualStyleBackColor = $false
    $button.BackColor = [Drawing.Color]::White; $button.ForeColor = $ink
    $button.FlatAppearance.BorderColor = $line
    $button.FlatAppearance.MouseOverBackColor = [Drawing.Color]::FromArgb(227,238,248)
    $button.FlatAppearance.MouseDownBackColor = [Drawing.Color]::FromArgb(212,229,244)
    $button.Cursor = [Windows.Forms.Cursors]::Hand
    $button.Padding = [Windows.Forms.Padding]::new(7,2,7,2)
    $button.Add_Click($Handler); $Row.Controls.Add($button)
    return $button
}
$script:translations = @()
function Bind-Text($Control,[string]$English,[string]$Persian,[string]$Property='Text') {
    $script:translations += @{control=$Control; en=$English; fa=$Persian; property=$Property}
}
$languageRow = Add-Row
$languageRow.Margin = [Windows.Forms.Padding]::new(0,0,0,8)
$persianButton = Add-Button $languageRow 'فارسی' { Switch-DeskLanguage fa }
$englishButton = Add-Button $languageRow 'English' { Switch-DeskLanguage en }
foreach($button in @($persianButton,$englishButton)){
    $button.MinimumSize = [Drawing.Size]::new(84,36)
}
$hero = New-Object Windows.Forms.FlowLayoutPanel
$hero.AutoSize = $true; $hero.AutoSizeMode = 'GrowAndShrink'; $hero.WrapContents = $false
$hero.FlowDirection = 'TopDown'; $hero.BackColor = $heroBackground
$hero.Padding = [Windows.Forms.Padding]::new(18,16,18,14)
$hero.Margin = [Windows.Forms.Padding]::new(0,0,0,10)
$layout.Controls.Add($hero)
$brandRow = New-Object Windows.Forms.FlowLayoutPanel
$brandRow.AutoSize = $true; $brandRow.WrapContents = $false
$brandRow.Margin = [Windows.Forms.Padding]::new(0,0,0,3)
$hero.Controls.Add($brandRow)
$mark = New-Object Windows.Forms.PictureBox
$mark.Size = [Drawing.Size]::new(48,48)
$mark.SizeMode = 'Zoom'; $mark.TabStop = $false
$mark.Margin = [Windows.Forms.Padding]::new(2,2,10,2)
$mark.AccessibleName = 'Cyrus Asha Tech'
$markFile = Join-Path $project 'dashboard/brand/desk-mark.png'
$brandImage = $null
$deskIcon = $null
if (Test-Path -LiteralPath $markFile -PathType Leaf) {
    $source = [Drawing.Image]::FromFile($markFile)
    try { $brandImage = [Drawing.Bitmap]::new($source) } finally { $source.Dispose() }
    $mark.Image = $brandImage
    $brandRow.Controls.Add($mark)
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
namespace TeamDesk.Windows {
    public static class BrandIconHandle {
        [DllImport("user32.dll")] public static extern bool DestroyIcon(IntPtr handle);
    }
}
"@
    $iconBitmap = [Drawing.Bitmap]::new($brandImage, [Drawing.Size]::new(32,32))
    try {
        $iconHandle = $iconBitmap.GetHicon()
        $borrowed = [Drawing.Icon]::FromHandle($iconHandle)
        try { $deskIcon = $borrowed.Clone(); $form.Icon = $deskIcon }
        finally {
            $borrowed.Dispose()
            [void][TeamDesk.Windows.BrandIconHandle]::DestroyIcon($iconHandle)
        }
    } finally { $iconBitmap.Dispose() }
}
$title = Add-Label $brandRow ''
$title.ForeColor = [Drawing.Color]::White
$title.Font = [Drawing.Font]::new('Segoe UI', 23, [Drawing.FontStyle]::Bold)
$title.Margin = [Windows.Forms.Padding]::new(2,3,2,2)
Bind-Text $form 'Team Desk | Service Manager' 'میز کار تیمی | مدیریت سرویس‌ها'
Bind-Text $title 'Team Desk' 'میز کار تیمی'
$intro = Add-Label $hero ''
$intro.ForeColor = [Drawing.Color]::FromArgb(215,230,241)
$intro.Margin = [Windows.Forms.Padding]::new(3,6,3,4)
Bind-Text $intro 'Use one button. Team Desk starts if needed, then opens in your browser.' 'فقط یک دکمه را بزنید. اگر میز کار خاموش باشد، راه می‌افتد و در مرورگر باز می‌شود.'
$launchRow = Add-Row
$launchRow.Margin = [Windows.Forms.Padding]::new(0,0,0,3)
$openDashboard = Add-Button $launchRow '' {
    if (-not $folder.Text -and -not (Choose-DeskFolder)) { return }
    $action = if ($script:current.dashboard -eq 'live' -and $folder.Text -ceq $script:observedRoot) { 'OpenDashboard' } else { 'StartDashboard' }
    Invoke-Worker $action
}
$openDashboard.MinimumSize = [Drawing.Size]::new(290,52)
$openDashboard.AutoSize = $false
$openDashboard.Margin = [Windows.Forms.Padding]::new(0)
$openDashboard.FlatAppearance.BorderColor = [Drawing.Color]::FromArgb(186,133,46)
$openDashboard.FlatAppearance.MouseOverBackColor = [Drawing.Color]::FromArgb(252,219,152)
$openDashboard.FlatAppearance.MouseDownBackColor = [Drawing.Color]::FromArgb(229,180,86)
$openDashboard.BackColor = $gold
$openDashboard.ForeColor = $ink
$openDashboard.Font = [Drawing.Font]::new('Segoe UI',12,[Drawing.FontStyle]::Bold)
$form.AcceptButton = $openDashboard
Bind-Text $openDashboard 'Open Dashboard' 'باز کردن داشبورد'
$info = Add-Label $layout ''
$info.ForeColor = $quiet
$info.Margin = [Windows.Forms.Padding]::new(1,3,0,12)
$row = Add-Row
$storage = Add-Button $row '' {
    try {
        $manager = Join-Path $PSScriptRoot 'windows-storage-manager.ps1'
        $children = @('-NoProfile','-STA','-ExecutionPolicy','Bypass','-File',$manager,'-Language',$Language)
        Start-Process -FilePath $ps -ArgumentList (($children | ForEach-Object { Quote-ServiceArgument $_ }) -join ' ') -WindowStyle Hidden
    } catch { Show-LaunchDetail $_.Exception.Message }
}
Bind-Text $storage 'Storage Manager' 'مدیریت داده‌ها و پشتیبان'
$stopWorkspace = Add-Button $row '' { Confirm-WorkspaceAction StopWorkspace }
$restartWorkspace = Add-Button $row '' { Confirm-WorkspaceAction RestartWorkspace }
Bind-Text $stopWorkspace 'Stop Workspace' 'توقف سرویس‌ها'
Bind-Text $restartWorkspace 'Restart Workspace' 'راه‌اندازی دوباره'
$advanced = New-Object Windows.Forms.CheckBox
$advanced.AutoSize = $true
$advanced.Margin = [Windows.Forms.Padding]::new(3,12,4,3)
$advanced.ForeColor = $quiet
$layout.Controls.Add($advanced)
Bind-Text $advanced 'Advanced options' 'گزینه‌های پیشرفته'
$script:advancedRows = @()
$folderLabel = Add-Label $layout ''
$script:advancedRows += $folderLabel
Bind-Text $folderLabel 'Workspace data folder' 'پوشهٔ داده‌های فضای کاری'
$row = Add-Row; $script:advancedRows += $row
$folder = New-Object Windows.Forms.TextBox
$folder.Width = 375; $folder.RightToLeft = 'No'; $folder.Text = $DataRoot
Bind-Text $folder 'Workspace data folder' 'پوشهٔ داده‌های فضای کاری' 'AccessibleName'
$row.Controls.Add($folder)
$browse = Add-Button $row '' { if (Choose-DeskFolder) { Invoke-Status } }
Bind-Text $browse 'Browse…' 'انتخاب پوشه…'
function Choose-DeskFolder {
    $picker = New-Object Windows.Forms.FolderBrowserDialog
    $picker.Description = Tr 'Choose a private data folder outside the app folder.' 'پوشه‌ای برای داده‌ها انتخاب کنید که خارج از پوشهٔ برنامه باشد.'
    $picker.ShowNewFolderButton = $true
    if ([IO.Directory]::Exists($folder.Text)) { $picker.SelectedPath = $folder.Text }
    try {
        if ($picker.ShowDialog($form) -ne 'OK') { return $false }
        $folder.Text = $picker.SelectedPath
        return $true
    } finally { $picker.Dispose() }
}
$paperclip = Add-Label $layout ''
$herdr = Add-Label $layout ''
$desk = Add-Label $layout ''
$toolchain = Add-Label $layout ''
$script:advancedRows += @($paperclip,$herdr,$desk,$toolchain)
$row = Add-Row; $script:advancedRows += $row
$refresh = Add-Button $row '' { Invoke-Status }
$installPaperclip = Add-Button $row '' { Confirm-Install InstallPaperclip 'Paperclip' }
$installHerdr = Add-Button $row '' { Confirm-Install InstallHerdr 'Herdr' }
Bind-Text $refresh 'Refresh status' 'به‌روزرسانی وضعیت'
Bind-Text $installPaperclip 'Install / repair Paperclip' 'نصب یا تعمیر Paperclip'
Bind-Text $installHerdr 'Install / repair Herdr' 'نصب یا تعمیر Herdr'
$row = Add-Row; $script:advancedRows += $row
$withHerdr = New-Object Windows.Forms.CheckBox
$withHerdr.AutoSize = $true
$withHerdr.Checked = [Environment]::GetEnvironmentVariable('CYRUSASHA_DESK_WITH_HERDR','User') -eq '1'
$withHerdr.Add_CheckedChanged({
    if ($Operation -eq 'VerifyUi') { return }
    try {
        $value = if ($withHerdr.Checked) { '1' } else { '0' }
        [Environment]::SetEnvironmentVariable('CYRUSASHA_DESK_WITH_HERDR',$value,'User')
    } catch {}
})
$layout.Controls.Add($withHerdr); $script:advancedRows += $withHerdr
Bind-Text $withHerdr 'Also start Herdr when opening the dashboard' 'هنگام باز کردن داشبورد، Herdr هم راه‌اندازی شود'
$row = Add-Row; $script:advancedRows += $row
$startPaperclip = Add-Button $row '' { Invoke-Worker StartPaperclip }
$startFull = Add-Button $row '' { Invoke-Worker StartFull }
$openHerdr = Add-Button $row '' { Invoke-Worker OpenHerdr }
Bind-Text $startPaperclip 'Start without Herdr' 'شروع بدون Herdr'
Bind-Text $startFull 'Start with Herdr' 'شروع با Herdr'
Bind-Text $openHerdr 'Open Herdr terminal only' 'فقط باز کردن پایانهٔ Herdr'
$advanced.Add_CheckedChanged({ foreach ($control in $script:advancedRows) { $control.Visible = $advanced.Checked } })
foreach ($control in $script:advancedRows) { $control.Visible = $false }
function Describe([string]$Value) {
    switch ($Value) {
        verified { Tr 'verified' 'تأیید شد' }
        live { Tr 'online' 'آنلاین' }
        starting { Tr 'starting' 'در حال اجرا' }
        stopped { Tr 'stopped' 'متوقف' }
        ready { Tr 'ready' 'آماده' }
        unavailable { Tr 'not available' 'در دسترس نیست' }
        'missing-or-broken' { Tr 'not installed or failed verification' 'نصب نشده یا تأیید نشد' }
        'external-not-probed' { Tr 'external (not probed)' 'بیرونی (بررسی نشده)' }
        'not-selected' { Tr 'no folder selected' 'پوشه انتخاب نشده' }
        'unchecked' { Tr 'not checked' 'بررسی نشده' }
        'probe-failed' { Tr 'check failed' 'بررسی ناموفق' }
        'probe-timeout' { Tr 'check timed out' 'مهلت بررسی تمام شد' }
        'timed-out' { Tr 'check timed out' 'مهلت بررسی تمام شد' }
        'listener-not-verified' { Tr 'port in use by an unverified service' 'پورت در اختیار سرویس تأییدنشده است' }
        'listener-unverified' { Tr 'port could not be verified' 'وضعیت پورت تأیید نشد' }
        'unreachable' { Tr 'not responding' 'پاسخ نمی‌دهد' }
        'invalid-endpoint' { Tr 'invalid address' 'آدرس نامعتبر' }
        'unexpected-response' { Tr 'unexpected response' 'پاسخ نامعتبر' }
        'invalid-lockfile' { Tr 'invalid dependency lockfile' 'فایل قفل وابستگی‌ها نامعتبر است' }
        'invalid-configured-executable' { Tr 'invalid executable in settings' 'مسیر برنامه در تنظیمات نامعتبر است' }
        'not-prepared' { Tr 'not prepared' 'آماده نشده' }
        default { if ($Value) { $Value } else { '—' } }
    }
}
$script:jobs = @{}
$script:current = $null
$script:observedRoot = ''
$script:autoTicks = 0
$script:notice = 'welcome'
$script:pollTick = 0
$script:launchDetail = ''
function Set-DeskGeometry {
    $bodyWidth = [Math]::Max(340, $layout.ClientSize.Width - $layout.Padding.Horizontal - 20)
    $hero.MinimumSize = [Drawing.Size]::new($bodyWidth,0)
    $hero.MaximumSize = [Drawing.Size]::new($bodyWidth,0)
    $intro.MaximumSize = [Drawing.Size]::new($bodyWidth - $hero.Padding.Horizontal - 10,0)
    $info.MaximumSize = [Drawing.Size]::new($bodyWidth - 4,0)
    $openDashboard.Width = $bodyWidth
    $folder.Width = [Math]::Min(375,$bodyWidth - 155)
}
function Render-ServiceText {
    $s = $script:current
    $paperclip.Text = "Paperclip: $(Describe $s.paperclipCli)  |  API: $(Describe $s.paperclipApi)"
    $herdr.Text = "Herdr: $(Describe $s.herdrCli)  |  $(Tr 'Sessions' 'نشست‌ها'): $(Describe $s.herdrSessions.status)"
    $desk.Text = "$(Tr 'Team Desk' 'میز کار تیمی'): $(Describe $s.dashboard)  |  PostgreSQL: $(Describe $s.postgres)"
    $toolchain.Text = "Node.js: $(Describe $s.node)  |  Python: $(Describe $s.python)"
    $info.Text = switch ($script:notice) {
        opening { Tr 'Starting Team Desk. The dashboard opens when it is ready.' 'میز کار در حال راه‌اندازی است. داشبورد پس از آماده شدن باز می‌شود.' }
        stopping { Tr 'Stopping this workspace safely. No other apps will be touched.' 'در حال توقف امن سرویس‌های همین فضای کاری. برنامه‌های دیگر دست‌نخورده می‌مانند.' }
        restarting { Tr 'Restarting this workspace after a clean shutdown.' 'پس از توقف کامل، همین فضای کاری دوباره راه‌اندازی می‌شود.' }
        checking { Tr 'Checking services…' 'در حال بررسی سرویس‌ها…' }
        ready { Tr 'Team Desk is ready. Click Open Dashboard to return to it.' 'میز کار آماده است. برای بازگشت، «باز کردن داشبورد» را بزنید.' }
        terminal { Tr 'Herdr terminal opened. You can start a CLI agent there.' 'پایانهٔ Herdr باز شد. می‌توانید یک ایجنت خط فرمان را آنجا اجرا کنید.' }
        ended { Tr 'The workspace stopped. Use Open Dashboard to start it again.' 'فضای کاری متوقف شد. برای شروع دوباره «باز کردن داشبورد» را بزنید.' }
        failed { Tr 'The action did not complete. See the details below.' 'عملیات کامل نشد. جزئیات را در پایین ببینید.' }
        report { Tr 'Could not read the service status. You can still try Open Dashboard.' 'وضعیت سرویس‌ها خوانده نشد. هنوز می‌توانید «باز کردن داشبورد» را بزنید.' }
        default { Tr 'If this is your first time, we will ask where to keep your data.' 'اگر اولین بار است، برنامه می‌پرسد داده‌ها را کجا نگه دارد.' }
    }
    if ($script:notice -eq 'failed' -and $script:launchDetail) { $info.Text += [Environment]::NewLine + $script:launchDetail }
}
function Set-Notice([string]$State) { $script:notice = $State; Render-ServiceText }
function Show-LaunchDetail([string]$Detail) { $script:launchDetail = $Detail; Set-Notice failed }
function Set-DeskLanguage([string]$NewLanguage) {
    $script:Language = $NewLanguage
    $script:fa = $NewLanguage -eq 'fa'
    $form.SuspendLayout()
    try {
        $direction = if ($script:fa) { 'Yes' } else { 'No' }
        $form.RightToLeft = $direction; $form.RightToLeftLayout = $script:fa
        $brandRow.RightToLeft = $direction; $languageRow.RightToLeft = $direction
        $persianButton.BackColor = if ($script:fa) { $heroBackground } else { [Drawing.Color]::White }
        $englishButton.BackColor = if ($script:fa) { [Drawing.Color]::White } else { $heroBackground }
        $persianButton.ForeColor = if ($script:fa) { [Drawing.Color]::White } else { $ink }
        $englishButton.ForeColor = if ($script:fa) { $ink } else { [Drawing.Color]::White }
        foreach($b in @($persianButton,$englishButton)) {
            $b.FlatAppearance.MouseOverBackColor = if ($b.BackColor -eq $heroBackground) { [Drawing.Color]::FromArgb(37,69,94) } else { [Drawing.Color]::FromArgb(227,238,248) }
            $b.FlatAppearance.MouseDownBackColor = $b.FlatAppearance.MouseOverBackColor
        }
        foreach ($pair in $script:translations) { $pair.control.($pair.property) = $pair[$NewLanguage] }
        Render-ServiceText
    } finally { $form.ResumeLayout($true) }
}
function Switch-DeskLanguage([string]$NewLanguage) {
    Set-DeskLanguage $NewLanguage
    try { [Environment]::SetEnvironmentVariable('CYRUSASHA_DESK_LANGUAGE',$NewLanguage,'User') } catch {}
}
function Set-Controls {
    $exclusive = $script:jobs.ContainsKey('InstallPaperclip') -or $script:jobs.ContainsKey('InstallHerdr')
    $starting = $script:jobs.ContainsKey('StartPaperclip') -or $script:jobs.ContainsKey('StartFull') -or $script:jobs.ContainsKey('StartDashboard')
    $reopen = $script:current.dashboard -eq 'live' -and $folder.Text -ceq $script:observedRoot
    $lifecycle = $script:jobs.ContainsKey('StopWorkspace') -or $script:jobs.ContainsKey('RestartWorkspace')
    $stopWorkspace.Enabled = $reopen -and -not $exclusive -and -not $starting -and -not $lifecycle
    $restartWorkspace.Enabled = $stopWorkspace.Enabled
    if ($lifecycle) { $exclusive = $true }
    $openDashboard.Enabled = -not $exclusive -and (-not $starting -or $reopen) -and -not $script:jobs.ContainsKey('OpenDashboard')
    $withHerdr.Enabled = -not $starting -and -not $exclusive
    $target = $script:current
    $canUse = $target -and $target.data -eq 'prepared' -and $target.config -eq 'ok' -and
        $folder.Text -ceq $script:observedRoot -and -not $exclusive
    $installPaperclip.Enabled = $canUse -and -not $starting -and $target.node -eq 'verified' -and $target.paperclipApi -eq 'stopped'
    $installHerdr.Enabled = $canUse -and -not $starting
    $openHerdr.Enabled = $canUse -and $target.herdrCli -eq 'verified' -and -not $script:jobs.ContainsKey('OpenHerdr')
    $startPaperclip.Enabled = $canUse -and -not $starting -and $target.python -eq 'verified' -and
        $target.paperclipCli -eq 'verified' -and $target.paperclipApi -eq 'stopped' -and $target.dashboard -eq 'stopped'
    $startFull.Enabled = $startPaperclip.Enabled -and $target.herdrCli -eq 'verified'
    $browse.Enabled = -not $exclusive -and -not $starting
    $folder.ReadOnly = -not $browse.Enabled
    $refresh.Enabled = -not $exclusive -and -not $script:jobs.ContainsKey('Status')
}
function Confirm-WorkspaceAction([string]$Action) {
    $message = if ($Action -eq 'RestartWorkspace') {
        Tr 'Restart this workspace? Running agent sessions may be interrupted.' 'این فضای کاری دوباره راه‌اندازی شود؟ نشست‌های در حال اجرا ممکن است متوقف شوند.'
    } else {
        Tr 'Stop this workspace? Running agent sessions may be interrupted. You can then change the storage folder.' 'سرویس‌های این فضای کاری متوقف شوند؟ نشست‌های در حال اجرا ممکن است قطع شوند. بعد از توقف می‌توانید مسیر داده‌ها را عوض کنید.'
    }
    if ([Windows.Forms.MessageBox]::Show($form, $message, $form.Text, 'YesNo', 'Question', 'Button2') -eq 'Yes') {
        Invoke-Worker $Action
    }
}
function Confirm-Install([string]$Action,[string]$Name) {
    $message = Tr "Verify $Name and download or repair only if needed? This does not start or stop services." "برای تأیید $Name و دانلود یا ترمیم فقط در صورت نیاز ادامه می‌دهید؟ هیچ سرویسی اجرا یا متوقف نمی‌شود."
    if ([Windows.Forms.MessageBox]::Show($form, $message, $form.Text, 'YesNo', 'Question', 'Button2') -eq 'Yes') { Invoke-Worker $Action }
}
function Invoke-Status { if (-not $script:jobs.ContainsKey('Status')) { Invoke-Worker Status } }
function Invoke-Worker([string]$Action) {
    try {
        if ($script:jobs.ContainsKey($Action)) { return }
        $chosen = $folder.Text
        $root = Resolve-ServiceRoot $chosen
        $argsList = @('-NoProfile','-STA','-NonInteractive','-ExecutionPolicy','Bypass','-File',$PSCommandPath,'-Operation',$Action,'-Language',$Language)
        if ($root) { $argsList += @('-DataRoot',$root) }
        if ($Action -eq 'StartDashboard' -and $withHerdr.Checked) { $argsList += '-IncludeHerdr' }
        $si = New-Object Diagnostics.ProcessStartInfo
        $si.FileName = $ps; $si.WorkingDirectory = $project
        $si.Arguments = ($argsList | ForEach-Object { Quote-ServiceArgument $_ }) -join ' '
        $interactive = $Action -eq 'OpenHerdr'
        if ($interactive) {
            Start-Process -FilePath $ps -ArgumentList $si.Arguments -WorkingDirectory $project
            Set-Notice terminal
            $script:autoTicks = 10
            return
        }
        $si.UseShellExecute = $false; $si.CreateNoWindow = $true
        $si.RedirectStandardOutput = $true; $si.RedirectStandardError = $true
        $si.StandardOutputEncoding = [Text.Encoding]::UTF8
        $si.StandardErrorEncoding = [Text.Encoding]::UTF8
        $si.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
        $proc = [Diagnostics.Process]::Start($si)
        $script:jobs[$Action] = @{process=$proc; stdout=$proc.StandardOutput.ReadToEndAsync();
            stderr=$proc.StandardError.ReadToEndAsync(); root=$chosen}
        if ($Action -eq 'StopWorkspace') { Set-Notice stopping }
        elseif ($Action -eq 'RestartWorkspace') { Set-Notice restarting }
        elseif ($Action -in 'StartPaperclip','StartFull','StartDashboard') { Set-Notice opening }
        elseif ($Action -ne 'Status' -or $script:notice -eq 'welcome') { Set-Notice checking }
    } catch { Show-LaunchDetail $_.Exception.Message }
    Set-Controls
}
$folder.Add_TextChanged({ Set-Controls })
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 1000
$timer.Add_Tick({
    foreach ($key in @($script:jobs.Keys)) {
        $job = $script:jobs[$key]
        if (-not $job.process.HasExited -or -not $job.stdout.IsCompleted -or -not $job.stderr.IsCompleted) { continue }
        $script:jobs.Remove($key)
        $code = $job.process.ExitCode; $job.process.Dispose()
        if ($code -ne 0) {
            $detail = ([string]$job.stderr.Result).Trim()
            if (-not $detail) {
                $detail = @(([string]$job.stdout.Result -split '[\r\n]+') | Where-Object { $_.StartsWith('[ERROR]') } | Select-Object -Last 1) -join ''
            }
            if ($detail.Length -gt 300) { $detail = $detail.Substring(0,300) + '…' }
            Show-LaunchDetail $detail
            $script:autoTicks = 0
            continue
        }
        if ($key -eq 'Status') {
            try {
                if ($folder.Text -cne $job.root) { continue }
                $script:current = $job.stdout.Result | ConvertFrom-Json
                $script:observedRoot = $job.root
                if ($script:current.dashboard -eq 'live' -and $script:notice -in 'opening','restarting','checking','welcome','ended') { Set-Notice ready }
                elseif ($script:current.dashboard -eq 'stopped' -and $script:notice -eq 'ready') { Set-Notice ended }
                elseif ($script:notice -eq 'checking') { Set-Notice welcome }
                else { Render-ServiceText }
            } catch { if ($script:notice -ne 'opening') { Set-Notice report } }
        } elseif ($key -in 'InstallPaperclip','InstallHerdr') { Invoke-Status }
        elseif ($key -eq 'OpenDashboard') { Set-Notice ready }
        else { Set-Notice ended; Invoke-Status }
    }
    $script:pollTick++
    if (($script:jobs.ContainsKey('StartDashboard') -or $script:jobs.ContainsKey('StartFull') -or
         $script:jobs.ContainsKey('StartPaperclip') -or $script:jobs.ContainsKey('RestartWorkspace')) -and $script:pollTick % 5 -eq 0) { Invoke-Status }
    if ($script:autoTicks -gt 0) {
        $script:autoTicks--
        if ($script:autoTicks % 5 -eq 0) { Invoke-Status }
    }
    Set-Controls
})
Set-DeskLanguage $Language
$layout.Add_SizeChanged({ Set-DeskGeometry })
Set-DeskGeometry
$form.Add_Shown({ Invoke-Status; $timer.Start(); $openDashboard.Focus() })
$form.Add_FormClosed({ $timer.Stop(); $timer.Dispose() })
Set-Controls
if ($Operation -eq 'VerifyUi') {
    if ($startPaperclip.Enabled -or $startFull.Enabled -or $installPaperclip.Enabled -or $openHerdr.Enabled) {
        throw 'Service controls must be disabled before verified status.'
    }
    # Exercise readiness rules using synthetic statuses only; no workers start.
    $folder.Text = 'X:\Team Desk Test'
    $script:observedRoot = $folder.Text
    $script:current = [pscustomobject]@{data='prepared'; config='ok'; node='verified'; python='verified';
        paperclipCli='verified'; paperclipApi='stopped'; dashboard='stopped'; herdrCli='unavailable'}
    Set-Controls
    if (-not $startPaperclip.Enabled -or $startFull.Enabled -or $openHerdr.Enabled) {
        throw 'Paperclip-only start must not depend on Herdr.'
    }
    $script:current.herdrCli = 'verified'
    Set-Controls
    if (-not $startFull.Enabled -or -not $openHerdr.Enabled) { throw 'Verified idle Herdr should be available.' }
    $script:current.paperclipApi = 'listener-not-verified'
    Set-Controls
    if ($startPaperclip.Enabled -or $startFull.Enabled -or $installPaperclip.Enabled -or -not $openHerdr.Enabled) {
        throw 'An occupied Paperclip port must block changes to Paperclip but not Herdr terminal.'
    }
    $folder.Text = 'X:\Different Workspace'
    if ($openHerdr.Enabled -or $installHerdr.Enabled) { throw 'A changed path requires a fresh status check.' }
    if (-not $openDashboard.Enabled -or $form.AcceptButton -ne $openDashboard -or $advanced.Checked) { throw 'The one-click action must be primary.' }
    if ((Get-DeskLaunchDecision live live) -ne 'Open' -or (Get-DeskLaunchDecision stopped stopped) -ne 'Start' -or
        (Get-DeskLaunchDecision listener-not-verified stopped) -ne 'Block' -or (Get-DeskLaunchDecision stopped live) -ne 'Block') {
        throw 'Invalid dashboard-open routes.'
    }
    if ($stopWorkspace.Enabled -or $restartWorkspace.Enabled) { throw 'Offline workspace cannot be stopped.' }
    $folder.Text = $script:observedRoot
    $script:current.dashboard = 'live'
    Set-Controls
    if (-not $stopWorkspace.Enabled -or -not $restartWorkspace.Enabled) { throw 'Live workspace controls not available.' }
    $script:jobs['StopWorkspace'] = @{}
    Set-Controls
    if ($stopWorkspace.Enabled -or $restartWorkspace.Enabled -or $openDashboard.Enabled) { throw 'Parallel lifecycle actions are unsafe.' }
    $script:jobs.Remove('StopWorkspace')
    $originalLanguage = $Language
    Set-DeskLanguage en
    if ($openDashboard.Text -cne 'Open Dashboard' -or $form.RightToLeft -ne 'No') { throw 'English UI failed.' }
    Set-DeskLanguage fa
    if ($openDashboard.Text -cne 'باز کردن داشبورد' -or $form.RightToLeft -ne 'Yes') { throw 'Persian UI failed.' }
    Set-DeskLanguage $originalLanguage
    if (-not $mark.Image -or -not $deskIcon -or $mark.Width -ne 48 -or $mark.Height -ne 48 -or $openDashboard.Height -lt 48) {
        throw 'Expected the shared 48px brand and an accessible primary button.'
    }
    $titleText = $title.Text; $form.Dispose()
    Write-Output "Verified native WinForms controls ($Language): $titleText"
} else { [void]$form.ShowDialog() }

if ($deskIcon) { $deskIcon.Dispose() }
if ($brandImage) { $brandImage.Dispose() }
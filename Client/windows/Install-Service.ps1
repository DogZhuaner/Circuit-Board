param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$name = 'CircuitBoardGateway'
$display = 'Circuit Board Local Gateway'
$reg = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\$name"
$links = @([Environment]::GetFolderPath('CommonDesktopDirectory'), [Environment]::GetFolderPath('CommonPrograms')) | ForEach-Object { Join-Path $_ '接线检测本地网关.lnk' }
$studentLinks = @([Environment]::GetFolderPath('CommonDesktopDirectory'), [Environment]::GetFolderPath('CommonPrograms')) | ForEach-Object { Join-Path $_ '接线实训学生端.lnk' }
$startup = Join-Path ([Environment]::GetFolderPath('Startup')) '接线实训学生端.lnk'
$studentLinks += $startup
$exe = Join-Path $root 'CircuitBoardGateway.exe'
$sc = Join-Path $env:SystemRoot 'System32\sc.exe'
function Remove-Gateway {
    $service = Get-CimInstance Win32_Service -Filter "Name='$name'"
    if ($service) {
        if ($service.PathName -ne ('"' + $exe + '" --service')) { throw 'The existing service belongs to another application.' }
        Stop-Service $name -ErrorAction Stop
        & $sc delete $name
        if ($LASTEXITCODE) { throw 'Could not delete service.' }
    }
    foreach ($file in ($links + $studentLinks)) { if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file } }
    if (Test-Path $reg) { Remove-Item $reg -Recurse }
}
if ($Uninstall) {
    if ($root -ne (Join-Path $env:ProgramFiles 'CircuitBoardGateway')) { throw 'Unexpected install location.' }
    Remove-Gateway
    Set-Location $env:TEMP
    Remove-Item -LiteralPath $root -Recurse -Force
    return
}
if (Get-Service $name -ErrorAction SilentlyContinue) { throw 'Service already installed.' }
$homeDir = [IO.File]::ReadAllText((Join-Path $root 'client-home.txt')).Trim()
$state = Join-Path $env:ProgramData $name
$prereqs = Join-Path $root 'prerequisites'
function Install-Runtime($filename, $arguments) {
    $p = Start-Process -FilePath (Join-Path $prereqs $filename) -ArgumentList $arguments -Wait -PassThru
    if ($p.ExitCode -notin 0,3010) { throw "$filename failed with code $($p.ExitCode)" }
}
$vc = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
if (!$vc.Installed -or $vc.Minor -lt 40) {
    Install-Runtime 'vc_redist.x64.exe' '/install /quiet /norestart'
}
if (!(Test-Path "$([Environment]::GetFolderPath('ProgramFilesX86'))\Microsoft\EdgeWebView\Application\*\msedgewebview2.exe")) {
    Install-Runtime 'webview2.exe' '/silent /install'
}
Remove-Item -LiteralPath $prereqs -Recurse -Force
foreach ($dir in 'data\rules','weights','image') {
    [IO.Directory]::CreateDirectory((Join-Path $homeDir $dir)) | Out-Null
}
foreach ($file in 'local_gateway_config.json','data\label.csv','data\rules\长动.json','weights\hand_and_switch.pt') {
    $target = Join-Path $homeDir $file
    if (!(Test-Path -LiteralPath $target)) { [IO.File]::Copy((Join-Path "$root\defaults" $file), $target) }
}
Remove-Item -LiteralPath "$root\defaults" -Recurse -Force
function Grant-Access($path, $permission) {
    & icacls.exe $path /grant "*S-1-5-19:${permission}" | Out-Null
    if ($LASTEXITCODE) { throw "Could not grant service access to $path" }
}
Grant-Access $homeDir '(OI)(CI)(RX)'
# The interactive console saves settings using a temporary file and atomic rename.
$ownerSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& icacls.exe $homeDir /grant ("*" + $ownerSid + ':(RX,WD)') | Out-Null
if ($LASTEXITCODE) { throw 'Could not allow local configuration saves.' }
& icacls.exe "$homeDir\local_gateway_config.json" /grant ("*" + $ownerSid + ':(M)') | Out-Null
if ($LASTEXITCODE) { throw 'Could not grant access to settings.' }
[IO.Directory]::CreateDirectory($state) | Out-Null
Grant-Access $state '(RX)'
foreach ($dir in 'logs','vision') {
    $path = Join-Path $state $dir
    [IO.Directory]::CreateDirectory($path) | Out-Null
    Grant-Access $path '(OI)(CI)(M)'
}
foreach ($dir in 'data','image') { Grant-Access (Join-Path $homeDir $dir) '(OI)(CI)(M)' }
$key = Join-Path $homeDir 'exam-score.key'
if (Test-Path $key) { Grant-Access $key '(R)' }
$created = $false
try {
    & $sc create $name binPath= ('\"' + $exe + '\" --service') start= auto obj= 'NT AUTHORITY\LocalService' DisplayName= $display
    if ($LASTEXITCODE) { throw 'Service registration failed.' }
    $created = $true
    & $sc failure $name reset= 86400 actions= restart/10000/restart/30000/none/0
    if ($LASTEXITCODE) { throw 'Could not configure recovery.' }
    Start-Service $name
    $ready = $false
    for ($i=0; $i -lt 25; $i++) {
        try {
            $response = Invoke-RestMethod 'http://127.0.0.1:6001/api/yolo/status' -TimeoutSec 2
            if ($response.success -eq $true) { $ready = $true; break }
        } catch {}
        Start-Sleep -Seconds 1
    }
    if (!$ready) { throw "Service failed the startup check. See $state\logs\gateway.log." }
    $shell = New-Object -ComObject WScript.Shell
    foreach ($file in $links) {
        $link = $shell.CreateShortcut($file); $link.TargetPath = $exe; $link.IconLocation = (Join-Path $root 'logo.ico') + ',0'; $link.WorkingDirectory = $root; $link.Save()
    }
    foreach ($file in $studentLinks) {
        $link = $shell.CreateShortcut($file); $link.TargetPath = Join-Path $root 'CircuitBoardStudent.exe'; $link.WorkingDirectory = $root; $link.Save()
    }
    New-Item -Path $reg -Force | Out-Null
    New-ItemProperty $reg DisplayName -Value '接线实训学生端及本地网关' -Force | Out-Null
    New-ItemProperty $reg DisplayIcon -Value $exe -Force | Out-Null
    New-ItemProperty $reg UninstallString -Value ('powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "' + $PSCommandPath + '" -Uninstall') -Force | Out-Null
} catch {
    if ($created) { Remove-Gateway }
    throw
}

param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$name = 'CircuitBoardGateway'
$display = 'Circuit Board Local Gateway'
$reg = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\$name"
$links = @([Environment]::GetFolderPath('CommonDesktopDirectory'), [Environment]::GetFolderPath('CommonPrograms')) | ForEach-Object { Join-Path $_ '接线检测本地网关.lnk' }
$studentLinks = @([Environment]::GetFolderPath('CommonDesktopDirectory'), [Environment]::GetFolderPath('CommonPrograms')) | ForEach-Object { Join-Path $_ '接线实训学生端.lnk' }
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
function Grant-Access($path, $permission) {
    & icacls.exe $path /grant "*S-1-5-19:${permission}" | Out-Null
    if ($LASTEXITCODE) { throw "Could not grant service access to $path" }
}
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
    New-ItemProperty $reg DisplayName -Value '接线检测本地网关' -Force | Out-Null
    New-ItemProperty $reg DisplayIcon -Value $exe -Force | Out-Null
    New-ItemProperty $reg UninstallString -Value ('powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "' + $PSCommandPath + '" -Uninstall') -Force | Out-Null
} catch {
    if ($created) { Remove-Gateway }
    throw
}

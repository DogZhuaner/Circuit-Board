$svc=Get-CimInstance Win32_Service -Filter "Name='CircuitBoardGateway'"
$cfg='C:\Client\local_gateway_config.json'
$server=''
if(Test-Path $cfg){$server=([IO.File]::ReadAllText($cfg)|ConvertFrom-Json).server_base}
$ready=$false
if($svc -and $svc.State -eq 'Running'){
 try{$ready=(Invoke-RestMethod 'http://127.0.0.1:6001/api/yolo/status' -TimeoutSec 4).success -eq $true}catch{}
}
$drv=(pnputil.exe /enum-drivers|Out-String)
$gige=@(Get-NetAdapterBinding -ErrorAction SilentlyContinue |Where-Object {$_.ComponentID -eq 'HKR_neuGEVFilter' -and $_.Enabled}).Count -gt 0
$gpu=@()
if(Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue){
 $lines=@(nvidia-smi.exe --query-gpu=name,driver_version --format=csv,noheader)
 if($LASTEXITCODE -eq 0){$gpu=@($lines|Where-Object {$_ -match '^.+,\s*\d+\.\d+\s*$'})}
}
$xml=if(Test-Path $jdk){[xml][IO.File]::ReadAllText($jdk)}
$sdk=@()
if($xml){$sdk=@($xml.SelectNodes('//jdk')|Where-Object {$_.homePath.value -in @('$USER_HOME$/Miniconda3/envs/test/python.exe', $py.Replace('\','/'))}|ForEach-Object {$_.name.value})}
$misc="$project\.idea\misc.xml"
$registered=$false
if(Test-Path $misc){
  $doc=[xml][IO.File]::ReadAllText($misc)
  $manager=$doc.SelectSingleNode('//component[@name="ProjectRootManager"]')
  $iml="$project\.idea\test.iml"
  $mods="$project\.idea\modules.xml"
  if($manager -and (Test-Path $iml) -and (Test-Path $mods)){
    $name=$manager.GetAttribute('project-jdk-name')
    $module=[xml][IO.File]::ReadAllText($iml)
    $modules=[xml][IO.File]::ReadAllText($mods)
    $registered=($sdk -contains $name -and
      $modules.SelectNodes('//module').filepath -contains '$PROJECT_DIR$/.idea/test.iml' -and
      ($module.SelectNodes('//orderEntry[@type="jdk"]').jdkName -contains $name -or
       $module.SelectNodes('//orderEntry[@type="inheritedJdk"]').Count -gt 0))
  }
}
$pkg=Read-PackageState
$auto=@(Get-ChildItem $startup,([Environment]::GetFolderPath('CommonStartup')) -Filter '*Ollama*.lnk' -ErrorAction SilentlyContinue |ForEach-Object FullName)
foreach($reg in @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Run','HKLM:\Software\Microsoft\Windows\CurrentVersion\Run')){
 if(Test-Path $reg){$auto+=@((Get-ItemProperty $reg).PSObject.Properties|Where-Object {$_.Name -notmatch '^PS' -and $_.Value -match 'ollama( app)?\.exe'}|ForEach-Object Name)}
}
$pathList=([Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')) -split ';'
$session=@(Get-Process explorer -IncludeUserName -ErrorAction SilentlyContinue|Where-Object {$_.UserName -eq [Security.Principal.WindowsIdentity]::GetCurrent().Name})
$patch="$prefix\Lib\site-packages\libs\canvas.py"
$labelLink="$desktop\LabelImg.lnk"
$labelOK=(Link-Target $labelLink) -eq "$prefix\pythonw.exe" -and (New-Object -ComObject WScript.Shell).CreateShortcut($labelLink).Arguments -eq '-m labelImg.labelImg'
$result=[ordered]@{
 hostName=$env:COMPUTERNAME; userName=$env:USERNAME; profile=$env:USERPROFILE; admin=$admin
 interactive=($session.Count -gt 0); win64=[Environment]::Is64BitOperatingSystem; freeGB=[math]::Floor((Get-PSDrive C).Free/1GB)
 gpu=@($gpu); server=$server; clientFolder=(Test-Path $gateway); gatewayReady=$ready
 scriptHash=$(if(Test-Path "$project\augment.py"){(Get-FileHash "$project\augment.py").Hash})
 mvsPartial=(Test-Path "$mvs\Applications\Win64\MVS.exe")
 existingProject=(Test-Path $project); existingTest=(Test-Path $prefix)
 ideActive=[bool](Get-Process pycharm64 -ErrorAction SilentlyContinue)
 missingPaths=@("$base\condabin","$cuda\bin",(Split-Path $ollama)|Where-Object {$pathList -notcontains $_})
 ollamaStartup=$auto; sdk=$sdk; test=$pkg
 checks=[ordered]@{
  clientLinks=((Link-Target "$public\接线实训学生端.lnk") -eq "$gateway\CircuitBoardStudent.exe" -and
   (Link-Target "$public\接线检测本地网关.lnk") -eq "$gateway\CircuitBoardGateway.exe" -and
   (Link-Target "$startup\接线实训学生端.lnk") -eq "$gateway\CircuitBoardStudent.exe")
  client=($ready -and $svc.StartMode -eq 'Auto' -and (Test-Path "$gateway\runtime\MvCameraControl.dll") -and (Test-Path "$gateway\CircuitBoardStudent.exe"))
  conda=(Test-Path $conda)
  ide=(Test-Path "$ide\bin\pycharm64.exe")
  cuda=(Test-Path "$cuda\bin\nvcc.exe")
  ideLink=((Link-Target "$desktop\PyCharm Community Edition 2025.2.6.5.lnk") -eq "$ide\bin\pycharm64.exe")
  ollama=(Test-Path $ollama)
  qwen=((Test-Path $model) -and $auto.Count -eq 0)
  serial=($drv -match '\bplser\.inf\b' -and $drv -match '\bser2pl\.inf\b')
  mvs=((Test-Path "$mvs\Applications\Win64\MVS.exe") -and (Test-Path "$mvs\Development\Includes") -and (Test-Path "$mvlib\MvCameraControl.dll") -and (Test-Path "$public\MVS.lnk") -and $drv -match '\bmvu3v\.inf\b' -and $gige)
  project=($registered -and (Test-Path "$project\.idea\test.iml") -and (Test-Path "$project\augment.py"))
  inputs=(Test-Path "$project\原始数据")
  labelImg=($labelOK -and (Test-Path $patch) -and [IO.File]::ReadAllText($patch).Contains('p.drawRect(round(left_top.x())'))
 }
}
$result|ConvertTo-Json -Depth 6 -Compress

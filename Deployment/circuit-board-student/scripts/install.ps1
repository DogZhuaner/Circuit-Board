$ErrorActionPreference='Stop'
$root=$PSScriptRoot
Set-Location $root
. "$root\common.ps1"
$plan=Get-Content "$root\plan.json" -Raw -Encoding UTF8|ConvertFrom-Json
$steps=$plan.steps
function Report($text){Add-Content -LiteralPath "$root\progress.txt" -Value $text -Encoding UTF8}
function Run($exe,[string[]]$argv){
 & $exe @argv
 if($LASTEXITCODE -ne 0){throw "$exe failed ($LASTEXITCODE)"}
}
function Setup($file,$options,$publisher=''){
 if($publisher){
   $sig=Get-AuthenticodeSignature -FilePath $file
   if($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch $publisher){throw "Invalid signature: $file"}
 }
 $p=Start-Process -FilePath $file -ArgumentList $options -PassThru
 if(!$p.WaitForExit(3600000)){
    Report "Installer still running: $file. Inspect desktop. Temporaries retained."
    exit 124
 }
 if($p.ExitCode -eq 3010){throw "Reboot requested by $file. Resume after restart."}
 if($p.ExitCode -ne 0){throw "$file returned $($p.ExitCode)"}
}
function Shortcut($file,$target,$argsText,$icon){
 $s=(New-Object -ComObject WScript.Shell).CreateShortcut($file)
 if($s.TargetPath -and $s.TargetPath -ne $target){throw "Shortcut conflict: $file"}
 if($s.TargetPath -eq $target -and $s.Arguments -eq $argsText){return}
 $s.TargetPath=$target
 $s.Arguments=$argsText
 $s.IconLocation="$icon,0"
 $s.WorkingDirectory=Split-Path $target
 $s.Save()
}
function Prepare-Path {
 $old=[Environment]::GetEnvironmentVariable('Path','User')
 $items=@($old -split ';'|Where-Object {$_})
 $machine=[Environment]::GetEnvironmentVariable('Path','Machine')
 foreach($item in @("$base\condabin","$cuda\bin",(Split-Path $ollama))){
  if(($machine -split ';') -notcontains $item -and $items -notcontains $item){$items+=$item}
 }
 if(($items -join ';') -ne $old){
   [Environment]::SetEnvironmentVariable('Path',($items -join ';'),'User')
 }
 $env:Path=$machine+';'+[Environment]::GetEnvironmentVariable('Path','User')
 $env:CUDA_PATH=$cuda
 Add-Type -Namespace CB -Name Setting -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
public static extern System.IntPtr SendMessageTimeout(System.IntPtr h,int msg,System.IntPtr w,string l,int flags,int ms,out System.IntPtr r);
'@
 $res=[intptr]::Zero
 [void][CB.Setting]::SendMessageTimeout([intptr]65535,26,[intptr]::Zero,'Environment',2,1000,[ref]$res)
}
function Configure-Ollama {
 $link="$startup\Ollama.lnk"
 if(Test-Path $link){
   if((Link-Target $link) -notlike "$env:LOCALAPPDATA\Programs\Ollama\*"){throw 'Unknown Ollama startup target'}
   $backup="$env:LOCALAPPDATA\Ollama"
   [void][IO.Directory]::CreateDirectory($backup)
   Move-Item -LiteralPath $link -Destination "$backup\Ollama.$([guid]::NewGuid().ToString('N')).disabled.lnk"
 }
 $run='HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
 if(Test-Path $run){
  foreach($prop in (Get-ItemProperty $run).PSObject.Properties){
    if($prop.Name -eq 'Ollama' -and $prop.Value -like "*$env:LOCALAPPDATA\Programs\Ollama\*"){
      $backup='HKCU:\Software\CircuitBoard\StartupBackup'
      [void](New-Item -Path $backup -Force)
      [void](New-ItemProperty -Path $backup -Name "Ollama-$([guid]::NewGuid())" -Value $prop.Value)
      Remove-ItemProperty $run -Name $prop.Name
    }
  }
 }
}
function Check-Model {
 $listener=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
 $listener.Start()
 $port=$listener.LocalEndpoint.Port
 $listener.Stop()
 $env:OLLAMA_HOST="127.0.0.1:$port"
 $api="http://$env:OLLAMA_HOST/api"
 $p=Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru
 try{
  for($i=0;$i -lt 30;$i++){
   if($p.HasExited){throw 'Temporary Ollama server exited'}
   try{$tags=Invoke-RestMethod "$api/tags" -TimeoutSec 2;break}catch{Start-Sleep 1}
  }
  if(!$tags){throw 'Ollama API unavailable'}
  if($tags.models.name -notcontains 'qwen2.5:0.5b'){
    if($plan.verifyOnly){throw 'Qwen missing'}
    Run $ollama @('pull','qwen2.5:0.5b')
  }
  $body=@{model='qwen2.5:0.5b';prompt='Say hello';stream=$false;keep_alive=0;options=@{num_predict=12}}|ConvertTo-Json
  $reply=Invoke-RestMethod "$api/generate" -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 150
  if(!$reply.response){throw 'No reply from Qwen'}
  Report 'Qwen chat OK'
 }finally{
  if(!$p.HasExited){Stop-Process -Id $p.Id -Force}
  Remove-Item Env:OLLAMA_HOST -ErrorAction SilentlyContinue
 }
}
function Install-Packages {
 if(!(Test-Path $py)){
   if(Test-Path $prefix){throw "Found an incomplete existing environment $prefix"}
   Run $conda @('create','-y','-p',$prefix,'--override-channels','-c','conda-forge','--no-default-packages','--file',"$root\conda-win64.txt" )
 }
 Run $py @('-B','-c','import sys, tkinter; assert sys.version_info[:2]==(3,12)')
 $pip=@('-B','-m','pip','install','--disable-pip-version-check','--timeout','90','--retries','3','--progress-bar','off')
 Run $py ($pip+@('--no-deps','--index-url','https://download.pytorch.org/whl/cu118','torch==2.7.1+cu118','torchvision==0.22.1+cu118'))
 Run $py ($pip+@('-r',"$root\requirements.txt"))
 Run $py @('-B','-m','pip','check')
}
function Check-Camera {
 $code=@'
from pathlib import Path
import sys,os,ctypes
folder=Path(sys.argv[1])
sys.path.insert(0,sys.argv[2])
with os.add_dll_directory(str(folder)):
    sdk=ctypes.WinDLL(str(folder/'MvCameraControl.dll'))
    from CameraParams_header import MV_CC_DEVICE_INFO_LIST
    from CameraParams_const import MV_USB_DEVICE,MV_GIGE_DEVICE
    assert sdk.MV_CC_Initialize()==0
    try:
        devices=MV_CC_DEVICE_INFO_LIST()
        assert sdk.MV_CC_EnumDevices(MV_GIGE_DEVICE|MV_USB_DEVICE,ctypes.byref(devices))==0
        print('MVS enumerated',devices.nDeviceNum,'camera(s)')
    finally: sdk.MV_CC_Finalize()
'@
 $out=$code | & $py -B - $mvlib "$mvs\Development\Samples\Python\MvImport"
 if($LASTEXITCODE -ne 0){throw 'MVS SDK enumeration failed'}
 Report "$out"
}
function Install-Student {
 if(!$admin -or $env:COMPUTERNAME -ne $plan.hostName -or $env:USERNAME -ne $plan.userName){throw 'User or host mismatch'}
 foreach($f in $plan.hashes.PSObject.Properties){
   if((Get-FileHash -LiteralPath "$root\$($f.Name)" -Algorithm SHA256).Hash -ne $f.Value){throw "Damaged input: $($f.Name)"}
 }
 Add-Type -AssemblyName System.IO.Compression.FileSystem
 if('client' -in $steps){
  Report 'Student and gateway'
  if(Test-Path $gateway){throw 'Existing student installation needs inspection'}
  Setup "$root\CircuitBoardStudentSetup.exe" '--quiet'
 }
 if('clientLinks' -in $steps -and 'client' -notin $steps){
   Shortcut "$public\接线实训学生端.lnk" "$gateway\CircuitBoardStudent.exe" '' "$gateway\CircuitBoardStudent.exe"
   Shortcut "$public\接线检测本地网关.lnk" "$gateway\CircuitBoardGateway.exe" '' "$gateway\logo.ico"
   Shortcut "$startup\接线实训学生端.lnk" "$gateway\CircuitBoardStudent.exe" '' "$gateway\CircuitBoardStudent.exe"
 }
 if('conda' -in $steps){
  Report 'Miniconda'
  if(Test-Path $base){throw "Existing Miniconda folder: $base"}
  Setup "$root\Miniconda.exe" "/InstallationType=JustMe /RegisterPython=0 /AddToPath=0 /S /D=$base"
 }
 if('cuda' -in $steps){
  Report 'CUDA 11.8 (preserve display driver)'
  $parts='nvcc cudart cuobjdump cupti cuxxfilt nvdisasm nvprune nvrtc nvrtc_dev nvml_dev cublas cublas_dev cufft cufft_dev curand curand_dev cusolver cusolver_dev cusparse cusparse_dev npp npp_dev nvjpeg nvjpeg_dev'
  Setup "$root\CUDA.exe" ('-s '+(($parts.Split(' ')|ForEach-Object {$_+'_11.8'}) -join ' ')) 'NVIDIA Corporation'
  if(!(Test-Path "$cuda\bin\nvcc.exe")){throw 'CUDA compiler not installed'}
 }
 if('ide' -in $steps){
   Report 'PyCharm Community'
   if(Test-Path $ide){throw "Existing PyCharm folder: $ide"}
   Setup "$root\PyCharm.exe" "/S /D=$ide"
 }
 if('ideLink' -in $steps -or 'ide' -in $steps){
   Shortcut "$desktop\PyCharm Community Edition 2025.2.6.5.lnk" "$ide\bin\pycharm64.exe" '' "$ide\bin\pycharm64.exe"
 }
 if('ollama' -in $steps){
   Report 'Ollama'
   Setup "$root\OllamaSetup.exe" '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
 }
 if(!$plan.verifyOnly){
   if(@('cuda','conda','ollama','path') | Where-Object {$_ -in $steps}){Prepare-Path}
   if('qwen' -in $steps -or 'ollama' -in $steps){Configure-Ollama}
 }
 if('packages' -in $steps){Report 'Conda test and CUDA PyTorch';Install-Packages}
 if('labelImg' -in $steps -or 'packages' -in $steps){
   Report 'LabelImg'
   Run $py @('-B',"$root\labelimg_fix.py")
   $icon="$prefix\Lib\site-packages\labelImg\LabelImg.ico"
   $code=@'
from PyQt5.QtWidgets import QApplication
from labelImg.labelImg import new_icon
import sys
app=QApplication([])
assert new_icon('app').pixmap(64,64).save(sys.argv[1],'ICO')
'@
   $code|& $py -B - $icon
   if($LASTEXITCODE -ne 0){throw 'LabelImg icon creation failed'}
   Shortcut "$desktop\LabelImg.lnk" "$prefix\pythonw.exe" '-m labelImg.labelImg' $icon
 }
 if('project' -in $steps){
    Report 'PyCharm interpreter and project'
    if(Get-Process pycharm64 -ErrorAction SilentlyContinue){throw 'Close PyCharm before editing its interpreter table'}
    Run $py @('-B',"$root\project.py",$project,$jdk,"$root\augment.py")
 }elseif('inputs' -in $steps){[void][IO.Directory]::CreateDirectory("$project\原始数据")}
 if('serial' -in $steps){
    Report 'Prolific driver packages'
    [IO.Compression.ZipFile]::ExtractToDirectory("$root\Prolific.zip","$root\drivers")
    foreach($name in 'plser','ser2pl'){
      $dir="$root\drivers\$name"
      if((Get-AuthenticodeSignature "$dir\$name.cat").Status -ne 'Valid'){throw "Invalid driver catalog: $name"}
      Run 'pnputil.exe' @('/add-driver',"$dir\$name.inf",'/install')
    }
 }
 if('mvs' -in $steps){
    Report 'MVS 5.1.2, USB3 and GigE. Network may reconnect.'
    if(Test-Path "$mvs\Applications\Win64\MVS.exe"){throw 'Inspect existing MVS installation'}
    [IO.Compression.ZipFile]::ExtractToDirectory("$root\MVS_Win_STD_5.1.2_261127.zip","$root\mvs")
    Setup "$root\mvs\MVS_STD_5.1.2_261127.exe" '/S /GIGE=1 /USB3=1 /DesktopShortcuts=1 /StartMenuShortcuts=1 /OpenApp=0' 'Hangzhou Hikrobot Co\.'
 }
 Report 'Checking local gateway and MVS'
 if(!(Invoke-RestMethod 'http://127.0.0.1:6001/api/yolo/status' -TimeoutSec 8).success){throw 'Gateway not ready'}
 Check-Camera
 Report 'Checking Ollama'
 Check-Model
 Report 'Desktop CMD: LabelImg, augmentation, GPU and one YOLO epoch'
 $check="$root\check"
 New-Item -ItemType Directory $check |Out-Null
 Copy-Item "$root\verify.cmd" "$check\verify.cmd"
 $p=Start-Process -FilePath "$env:windir\System32\cmd.exe" -ArgumentList '/d /c verify.cmd > train.log 2>&1' -WorkingDirectory $check -Wait -PassThru -WindowStyle Hidden
 if($p.ExitCode -or !(Select-String "$check\train.log" -SimpleMatch 'TRAIN_PASSED' -Quiet)){
   $tail=(Get-Content "$check\train.log" -Tail 10 -Encoding UTF8) -join ' '
   throw "CMD check failed ($($p.ExitCode)): $tail"
 }
 Report 'Training and validation passed'
}
try {
 Install-Student
 'OK'|Set-Content "$root\status.txt" -Encoding ASCII
}catch{
 Report ("ERROR line "+$_.InvocationInfo.ScriptLineNumber+" "+$_.Exception.Message)
 'FAILED'|Set-Content "$root\status.txt" -Encoding ASCII
 exit 1
}

$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$OutputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=$OutputEncoding
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PIP_DISABLE_PIP_VERSION_CHECK='1'
$env:NO_ALBUMENTATIONS_UPDATE='1'
$base=Join-Path $env:USERPROFILE 'Miniconda3'
$conda="$base\Scripts\conda.exe"
$prefix="$base\envs\test"
$py="$prefix\python.exe"
$project="$env:USERPROFILE\PycharmProjects\test"
$ide="$env:LOCALAPPDATA\Programs\PyCharm Community Edition 2025.2.6.5"
$jdk="$env:APPDATA\JetBrains\PyCharmCE2025.2\options\jdk.table.xml"
$cuda="$env:ProgramFiles\NVIDIA GPU Computing Toolkit\CUDA\v11.8"
$ollama="$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
$model="$env:USERPROFILE\.ollama\models\manifests\registry.ollama.ai\library\qwen2.5\0.5b"
$desktop=[Environment]::GetFolderPath('Desktop')
$public=[Environment]::GetFolderPath('CommonDesktopDirectory')
$startup=[Environment]::GetFolderPath('Startup')
$gateway="$env:ProgramFiles\CircuitBoardGateway"
$mvs="C:\Program Files (x86)\MVS"
$mvlib="C:\Program Files (x86)\Common Files\MVS\Runtime\Win64_x64"
$admin=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
function Link-Target($path) {
 if(Test-Path -LiteralPath $path){return (New-Object -ComObject WScript.Shell).CreateShortcut($path).TargetPath}
 return ''
}
function Read-PackageState {
 $r=[ordered]@{python='';packages=@();native=@()}
 if(Test-Path $py){
    $r.python=(& $py -B -c "import platform;print(platform.python_version())")
    $r.packages=@((& $py -B -m pip list --format=json --disable-pip-version-check|Out-String|ConvertFrom-Json) |ForEach-Object {$_})
    $r.native=@(Get-ChildItem "$prefix\conda-meta\*.json" -File|ForEach-Object {
       $p=[IO.File]::ReadAllText($_.FullName)|ConvertFrom-Json
       [pscustomobject]@{name=$p.name;version=$p.version;build=$p.build}
    })
 }
 return $r
}

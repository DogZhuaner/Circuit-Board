param(
    [string]$Source = (Split-Path $PSScriptRoot),
    [string]$Python = (Join-Path (Split-Path $PSScriptRoot) '.venv\Scripts\python.exe'),
    [string]$WebViewSdkPackage,
    [string]$Prerequisites = (Join-Path $PSScriptRoot 'prerequisites'),
    [string]$Output = (Join-Path $PWD 'CircuitBoardGatewaySetup.exe')
)
$ProgressPreference='SilentlyContinue'
$ErrorActionPreference='Stop'
$Output = [IO.Path]::GetFullPath($Output)
if (Test-Path $Output) { throw "Output already exists: $Output" }
$build = Join-Path $env:TEMP ('cb-package-' + [guid]::NewGuid().ToString('N'))
$pkg = Join-Path $build 'package'
[IO.Directory]::CreateDirectory($pkg) | Out-Null
function Copy-Tree($from,$to,$extra) {
    & robocopy $from $to /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP @extra | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Could not copy $from" }
}
try {
    $roots = @(& $Python -c "import sys,sysconfig;print(sys.base_prefix);print(sysconfig.get_path('purelib'))")
    if ($LASTEXITCODE -or $roots.Count -ne 2) { throw 'Build requires the client Python environment.' }
    $runtime = Join-Path $pkg 'runtime'
    Copy-Tree $roots[0] $runtime @('/XD','__pycache__','site-packages','Scripts','Doc','include','libs')
    Copy-Tree $roots[1] "$runtime\Lib\site-packages" @('/XD','__pycache__')
    $camera = Join-Path $Prerequisites 'Win64_x64'
    if (!(Test-Path "$camera\MvCameraControl.dll")) { throw 'Missing Hikrobot x64 runtime.' }
    Copy-Tree $camera $runtime @()
    Copy-Tree "$Prerequisites\Licenses" "$pkg\MVS-Licenses" @()
    $app = Join-Path $pkg 'app'
    [IO.Directory]::CreateDirectory($app) | Out-Null
    Copy-Item "$Source\local_gateway.py","$Source\global_config.py" -Destination $app
    $seed = Join-Path $pkg 'defaults'
    [IO.Directory]::CreateDirectory("$seed\data\rules") | Out-Null
    [IO.Directory]::CreateDirectory("$seed\weights") | Out-Null
    $cfg = Get-Content "$Source\local_gateway_config.json" -Encoding UTF8 -Raw | ConvertFrom-Json
    $defaults = [ordered]@{
        server_base=$cfg.server_base; cors_origins=$cfg.cors_origins; request_timeout=$cfg.request_timeout
        student_no=''; student_name=''; test_id=''; test_name=''; rule_filename=''
        local_rule_path='./data/rules/current_rule.json'
        stm_port=$cfg.stm_port; stm_baud=$cfg.stm_baud; stm_timeout=$cfg.stm_timeout
    }
    [IO.File]::WriteAllText("$seed\local_gateway_config.json", ($defaults | ConvertTo-Json))
    Copy-Item "$Source\weights\hand_and_switch.pt" "$seed\weights"
    Copy-Item "$Source\data\label.csv" "$seed\data"
    Copy-Item "$Source\data\rules\长动.json" "$seed\data\rules"
    [IO.Directory]::CreateDirectory("$pkg\prerequisites") | Out-Null
    foreach ($file in 'vc_redist.x64.exe','webview2.exe') {
        $path = Join-Path $Prerequisites $file
        $sig = Get-AuthenticodeSignature $path
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation,') {
            throw "Invalid Microsoft signature: $path"
        }
        Copy-Item $path "$pkg\prerequisites"
    }
    foreach ($dir in 'script','tools\Python\MvImport') { Copy-Tree "$Source\$dir" "$app\$dir" @('/XD','__pycache__') }
    if (Test-Path "$Source\review_assets\templates\review.html") {
        Copy-Tree "$Source\review_assets" "$app\review_assets" @()
    } else {
        & $Python "$PSScriptRoot\stage_review_assets.py" (Join-Path (Split-Path $Source) 'Server') "$app\review_assets"
        if ($LASTEXITCODE) { throw 'Could not package the offline review player.' }
    }
    Copy-Item "$PSScriptRoot\logo.ico","$PSScriptRoot\gateway_console.py","$PSScriptRoot\service_worker.py","$PSScriptRoot\Install-Service.ps1" -Destination $pkg
    $compiler = "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    & $compiler /nologo /target:winexe "/win32icon:$PSScriptRoot\logo.ico" /platform:x64 /codepage:65001 "/out:$pkg\CircuitBoardGateway.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.ServiceProcess.dll "$PSScriptRoot\Gateway.cs"
    if ($LASTEXITCODE) { throw 'Service compilation failed' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    & "$PSScriptRoot\Build-Student.ps1" -Destination $pkg -SdkPackage $WebViewSdkPackage
    Copy-Item "$pkg\CircuitBoardStudent.exe" "$pkg\CircuitBoardReview.exe"
    $zip = Join-Path $build 'package.zip'
    [IO.Compression.ZipFile]::CreateFromDirectory($pkg,$zip,[IO.Compression.CompressionLevel]::Fastest,$false)
    & $compiler /nologo /target:winexe "/win32icon:$PSScriptRoot\logo.ico" /platform:x64 /codepage:65001 "/out:$Output" "/win32manifest:$PSScriptRoot\setup.manifest" "/resource:$zip,package.zip" /r:System.Windows.Forms.dll /r:System.ServiceProcess.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "$PSScriptRoot\Setup.cs"
    if ($LASTEXITCODE) { throw 'Installer compilation failed' }
    Get-Item -LiteralPath $Output | Select FullName,Length
} finally { Remove-Item -LiteralPath $build -Recurse -Force }

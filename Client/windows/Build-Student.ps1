param([Parameter(Mandatory)][string]$Destination, [string]$SdkPackage)
$ErrorActionPreference = 'Stop'
$version = '1.0.2903.40'
$work = Join-Path $env:TEMP ('cb-webview-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($work) | Out-Null
try {
    if (!$SdkPackage) {
        $SdkPackage = Join-Path $work 'sdk.zip'
        $url = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg"
        Invoke-WebRequest -UseBasicParsing $url -OutFile $SdkPackage
    }
    if ((Get-FileHash $SdkPackage).Hash -ne 'EF128016DD1E51C59178C827ED5B8AA3322C57AFA8675D930F8109505542AD74') { throw 'WebView2 SDK checksum mismatch.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($SdkPackage, "$work\sdk")
    $sdk = "$work\sdk\lib\net462"
    [IO.Directory]::CreateDirectory($Destination) | Out-Null
    Copy-Item "$sdk\Microsoft.Web.WebView2.Core.dll","$sdk\Microsoft.Web.WebView2.WinForms.dll","$work\sdk\runtimes\win-x64\native\WebView2Loader.dll" $Destination
    Copy-Item "$work\sdk\LICENSE.txt" "$Destination\WebView2-LICENSE.txt"
    Copy-Item "$work\sdk\NOTICE.txt" "$Destination\WebView2-NOTICE.txt"
    & "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe "/win32icon:$PSScriptRoot\logo.ico" /platform:x64 /codepage:65001 "/out:$Destination\CircuitBoardStudent.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll "/r:$sdk\Microsoft.Web.WebView2.Core.dll" "/r:$sdk\Microsoft.Web.WebView2.WinForms.dll" "$PSScriptRoot\Student.cs"
    if ($LASTEXITCODE) { throw 'Student client compilation failed.' }
} finally { Remove-Item $work -Recurse -Force }

# 重新打包单文件 exe（需要 Python 3.12 x64 + PyInstaller）
param(
    [string]$Python = "python",
    [string]$Name = "HSR-CurrencyWars-Auto",
    [string]$OutputDir = "dist",
    [switch]$Console
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$extraArgs = @()
$vendorDir = Join-Path $root "vendor"
if (Test-Path $vendorDir) {
    # 让 PyInstaller 从 vendor 读取 RapidOCR / onnxruntime / OpenCV 等离线依赖。
    $env:PYTHONPATH = $vendorDir + ";" + $env:PYTHONPATH
    $extraArgs += @("--paths", "vendor")
}
$guideAddons = "D:\DS\addons"
if (Test-Path $guideAddons) {
    $extraArgs += @("--paths", $guideAddons, "--collect-all", "webview", "--collect-all", "pythonnet",
        "--collect-all", "clr_loader", "--collect-all", "cffi",
        "--hidden-import", "webview.platforms.edgechromium", "--hidden-import", "webview.platforms.winforms")
}

$modeArgs = @("--windowed", "--uac-admin"); if ($Console) { $modeArgs = @("--console") }

& $Python -m PyInstaller `
    @modeArgs `
    --noconfirm --clean --onefile `
    --name $Name `
    --distpath $OutputDir `
    --icon "assets\app.ico" `
    --version-file "assets\version_info.txt" `
    --add-data "assets\app_icon_256.png;assets" `
    --add-data "assets\miyoushe_index.json;assets" `
    --add-data "hsrbot\assets\avatars;hsrbot\assets\avatars" `
    --add-data "hsrbot\qml;hsrbot\qml" `
    --add-data "hsrbot\solver\data;hsrbot\solver\data" `
    --add-data "hsrbot\solver\slices;hsrbot\solver\slices" `
    --collect-all PySide6 `
    --collect-all shiboken6 `
    --collect-all rapidocr_onnxruntime `
    --collect-all customtkinter `
    --collect-all darkdetect `
    --collect-all qrcode `
    --collect-all pystray `
    --exclude-module pandas `
    --exclude-module openpyxl `
    --exclude-module lxml `
    --exclude-module onnxruntime.transformers `
    --exclude-module onnxruntime.tools `
    --exclude-module onnxruntime.quantization `
    --exclude-module onnxruntime.datasets `
    --exclude-module matplotlib `
    --exclude-module scipy `
    --exclude-module IPython `
    --exclude-module notebook `
    @extraArgs `
    "run.py"

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 打包失败，退出码 $LASTEXITCODE"
}
Write-Host "打包完成：$root\$OutputDir\$Name.exe"

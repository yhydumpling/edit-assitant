param(
    [string]$Version = "v0.2.0"
)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$FrontendDir = Join-Path $Root "frontend"
$BackendDir = Join-Path $Root "backend"
$ReleaseRoot = Join-Path $Root "dist-release"
$BundleDir = Join-Path $ReleaseRoot "Editorial-AI"

# 兼容本机便携 Node.js
$PortableNode = "$env:LOCALAPPDATA\node-lts\node-v22.14.0-win-x64"
if (Test-Path $PortableNode) {
    $env:PATH = "$PortableNode;$env:PATH"
}

Write-Host "[1/4] 编译前端静态资源..."
Push-Location $FrontendDir
npm.cmd run build
Pop-Location

Write-Host "[2/4] 使用 PyInstaller 打包免依赖绿色版..."
$PyExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$PyInstaller = Join-Path $BackendDir ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $PyInstaller)) {
    & (Join-Path $BackendDir ".venv\Scripts\pip.exe") install pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple
}

if (Test-Path $ReleaseRoot) { Remove-Item $ReleaseRoot -Recurse -Force }
New-Item -ItemType Directory -Force -Path $ReleaseRoot | Out-Null

Push-Location $BackendDir
& $PyInstaller `
    --noconfirm `
    --onedir `
    --name "Editorial-AI" `
    --distpath $ReleaseRoot `
    --workpath (Join-Path $Root "build-pyi") `
    --add-data "$FrontendDir\dist;frontend_dist" `
    --collect-submodules uvicorn `
    --collect-all pymupdf `
    --collect-all fitz `
    --collect-all docx `
    --collect-all docxtpl `
    --collect-all openpyxl `
    launcher.py
Pop-Location

Write-Host "[3/4] 拷贝可编辑 Skills、知识库、模板目录与使用说明..."
Copy-Item (Join-Path $Root "skills") (Join-Path $BundleDir "skills") -Recurse -Force
Copy-Item (Join-Path $Root "knowledge") (Join-Path $BundleDir "knowledge") -Recurse -Force
Copy-Item (Join-Path $Root "templates") (Join-Path $BundleDir "templates") -Recurse -Force
@"
Editorial AI（绿色免安装版 $Version）

1. 双击 Editorial-AI.exe，程序会自动启动本地服务并打开浏览器。
2. 首次使用请在左侧“白名单与配置”中填入你的 DeepSeek API Key（保存后自动记住）。
3. 无需安装 Python、Node.js 或任何依赖，所有书稿与数据库均保存在本文件夹 data\ 目录中。
4. 社级编校词库位于 knowledge\house_rules.json，可直接用记事本增删词条。
"@ | Set-Content -Path (Join-Path $BundleDir "使用说明.txt") -Encoding UTF8

Write-Host "[4/4] 压缩发行包..."
$ZipPath = Join-Path $ReleaseRoot "Editorial-AI-$Version-win64.zip"
Compress-Archive -Path $BundleDir -DestinationPath $ZipPath -Force
Write-Host "打包完成: $ZipPath"

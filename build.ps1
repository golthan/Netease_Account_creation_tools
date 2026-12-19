param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:UV_CACHE_DIR = Join-Path $PSScriptRoot '.build-cache\uv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $PSScriptRoot '.tools\python'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot '.build-cache\pyinstaller'
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PSScriptRoot '.browsers'
$env:PYTHONIOENCODING = 'utf-8'
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) {
    uv python install 3.13
    if ($LASTEXITCODE -ne 0) { throw 'Cannot install Python' }
    uv venv --python 3.13 .venv
    if ($LASTEXITCODE -ne 0) { throw 'Cannot create virtual environment' }
}
uv pip install --python $pythonExe -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Cannot install dependencies' }
& $pythonExe -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw 'Cannot install bundled browser' }
if (-not $SkipTests) {
    $testRoot = Join-Path $PSScriptRoot ('test-output-' + [guid]::NewGuid().ToString('N'))
    & $pythonExe -m pytest -q -p no:cacheprovider --basetemp $testRoot --tb=short
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
}
& $pythonExe -m PyInstaller --noconfirm --onefile --windowed --name NetEaseAccountCreator --distpath dist\NetEaseAccountCreator --workpath build --specpath build --exclude-module pytest main.py
if ($LASTEXITCODE -ne 0) { throw 'Executable build failed' }
& $pythonExe tools\package_release.py
if ($LASTEXITCODE -ne 0) { throw 'Release packaging failed' }
Write-Output 'Ready: dist\NetEaseAccountCreator\NetEaseAccountCreator.exe'

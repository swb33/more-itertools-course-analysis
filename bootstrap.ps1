$ErrorActionPreference = 'Stop'
$taskPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    python -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw '创建 Python 虚拟环境失败。' }
}
$taskRequirements = Join-Path $PSScriptRoot 'requirements.lock.txt'
if (-not (Test-Path -LiteralPath $taskRequirements)) {
    $taskRequirements = Join-Path $PSScriptRoot 'requirements.txt'
}
$taskWheelDirectory = Join-Path $PSScriptRoot 'vendor\wheels'
& $taskPython -m pip install --only-binary=:all: --find-links $taskWheelDirectory -r $taskRequirements
if ($LASTEXITCODE -ne 0) { throw '安装依赖失败，请检查网络或包索引。' }

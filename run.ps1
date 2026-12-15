param([switch]$Online, [switch]$Refresh)
$ErrorActionPreference = 'Stop'
$taskPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    throw '请先运行 bootstrap.ps1 创建项目环境。'
}
$taskArgs = @((Join-Path $PSScriptRoot 'run.py'), 'run')
if (-not $Online -and -not $Refresh) { $taskArgs += '--offline' }
if ($Refresh) { $taskArgs += '--refresh' }
& $taskPython @taskArgs
if ($LASTEXITCODE -ne 0) { throw '项目运行失败，请查看命令输出。' }

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$VenvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) { throw 'Сначала выполните .\setup.ps1' }
& $VenvPython -m webaudit @args
exit $LASTEXITCODE

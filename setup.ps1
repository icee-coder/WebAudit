param([switch]$Browser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$Python = (Get-Command python -ErrorAction Stop).Source
& $Python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) { throw 'Требуется Python 3.11 или новее.' }
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать виртуальное окружение.' }
}
$VenvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Package = if ($Browser) { '.[browser]' } else { '.' }
& $VenvPython -m pip install -e $Package
if ($LASTEXITCODE -ne 0) { throw 'Установка WebAudit завершилась ошибкой.' }
if ($Browser) {
    & $VenvPython -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { throw 'Установка Chromium завершилась ошибкой.' }
}
Write-Host 'Готово. Запуск через .\run.ps1'

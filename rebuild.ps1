# Повна перезбірка: тести -> чиста збірка .exe -> інсталятор.
# Запуск:            .\rebuild.ps1
# З новою версією:   .\rebuild.ps1 -Version 1.13.0
param([string]$Version = "")

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Fail($text) { Write-Host $text -ForegroundColor Red; exit 1 }

Write-Host "[1/4] Тести..." -ForegroundColor Cyan
py -m pytest -q
if ($LASTEXITCODE -ne 0) { Fail "Тести не пройшли, збірку зупинено." }

Write-Host "[2/4] Збірка програми (1-3 хвилини)..." -ForegroundColor Cyan
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
py -m PyInstaller --noconfirm --clean micro.spec
if ($LASTEXITCODE -ne 0) { Fail "Збірка програми не вдалася." }
if (-not (Test-Path dist\micro\micro.exe)) { Fail "Немає dist\micro\micro.exe." }
Get-Item dist\micro\micro.exe | Select-Object LastWriteTime | Format-Table

if ($Version -ne "") {
    Write-Host "[3/4] Версія інсталятора: $Version" -ForegroundColor Cyan
    $iss = Get-Content installer.iss -Encoding UTF8
    $iss = $iss -replace '(#define MyAppVersion ")[^"]*(")', "`${1}$Version`${2}"
    Set-Content installer.iss $iss -Encoding UTF8
} else {
    Write-Host "[3/4] Версію інсталятора не змінюю (параметр -Version не вказано)." -ForegroundColor Cyan
}

Write-Host "[4/4] Інсталятор..." -ForegroundColor Cyan
$iscc = $null
foreach ($v in 7, 6) {
    foreach ($base in $env:ProgramFiles, ${env:ProgramFiles(x86)}, "$env:LOCALAPPDATA\Programs") {
        $path = Join-Path $base "Inno Setup $v\ISCC.exe"
        if (-not $iscc -and (Test-Path $path)) { $iscc = $path }
    }
}
if (-not $iscc) { Fail "Inno Setup не знайдено. Відкрийте installer.iss вручну й натисніть Ctrl+F9." }
& $iscc installer.iss
if ($LASTEXITCODE -ne 0) { Fail "Не вдалося створити інсталятор." }

Get-Item installer_output\MikroTik-Setup.exe | Select-Object Name, Length, LastWriteTime | Format-Table
Write-Host "Готово: installer_output\MikroTik-Setup.exe" -ForegroundColor Green

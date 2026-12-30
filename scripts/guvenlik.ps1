# Emülatörün gerçek internete ve ev ağına çıkışını Windows güvenlik duvarında engeller (ADR-0013, 2. katman).
# YÖNETİCİ PowerShell'de çalıştırın:
#   powershell -ExecutionPolicy Bypass -File .\scripts\guvenlik.ps1
# Proje bitince geri almak için:
#   powershell -ExecutionPolicy Bypass -File .\scripts\guvenlik.ps1 -Kaldir
# NOT: Kural varken Android Studio emülatörleri de internete çıkamaz (aynı program). 127.0.0.1 etkilenmez.
param([switch]$Kaldir, [string]$Sdk = "")
$ErrorActionPreference = "Stop"
$ad = "DFA emulator cikis engeli"
$yonetici = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $yonetici) { Write-Host "HATA: Bu betigi YONETICI PowerShell'de calistirin." -ForegroundColor Red; exit 1 }

Get-NetFirewallRule -DisplayName "$ad*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Kaldir) { Write-Host "Kural kaldirildi: emulatorler yeniden internete cikabilir." -ForegroundColor Yellow; exit 0 }

if (-not $Sdk) { $Sdk = $env:ANDROID_SDK_ROOT }
if (-not $Sdk) { $Sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk" }
$klasor = Join-Path $Sdk "emulator"
$programlar = @(Get-ChildItem $klasor -Recurse -Filter "*.exe" -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like "qemu-system-*" -or $_.Name -like "emulator*" -or $_.Name -eq "netsimd.exe" })
if (-not ($programlar | Where-Object { $_.Name -like "qemu-system-*" })) {
    Write-Host "HATA: $klasor icinde emulator programi yok. -Sdk <yol> ile SDK klasorunu verin." -ForegroundColor Red; exit 1
}
foreach ($p in $programlar) {
    New-NetFirewallRule -DisplayName "$ad - $($p.Name)" -Direction Outbound -Action Block -Profile Any `
        -Program $p.FullName | Out-Null
    Write-Host "Engellendi: $($p.FullName)"
}
# Cok bilgisayarli kurulumdan kalan, bilgisayari disariya acan eski izinler (artik gerekmiyor)
foreach ($eski in "DFA Tailscale", "DFA Postgres+Panel") {
    if (Get-NetFirewallRule -DisplayName $eski -ErrorAction SilentlyContinue) {
        Remove-NetFirewallRule -DisplayName $eski
        Write-Host "Eski izin kaldirildi: $eski"
    }
}
Write-Host "Tamam. Sonraki adim: python -m dfa guvenlik-kontrol" -ForegroundColor Green

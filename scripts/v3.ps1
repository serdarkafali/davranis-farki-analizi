# v3 kampanyası ayarları (yalnızca bu PowerShell penceresinde geçerlidir; .env dosyasına dokunmaz).
# Kullanım (proje klasöründe):   . .\scripts\v3.ps1
# Baştaki nokta ve boşluk önemli: ayarlar mevcut pencereye yüklenir.
$env:KAMPANYA = "v3"
$env:DATABASE_URL = "postgresql+psycopg://dfa:dfa@localhost:5432/dfa_v3"
$env:B_KATMANLAR = "hepsi"   # B: bütün gerçekçilik katmanları (v2 ile aynı)
$env:AG_GERCEKCI = "1"       # A ve B: HTTPS çalışır, "internet var" doğrulanır (ADR-0010)
$env:TETIKLE = "1"           # A ve B: Erişilebilirlik vb. özel erişimler (ADR-0010)
$env:TEKRAR_SAYISI = "3"     # her APK her ortamda 3 kez, art arda (ADR-0011)
Write-Host "v3 ayarları yüklendi: KAMPANYA=v3, veritabanı dfa_v3, tekrar=3" -ForegroundColor Green

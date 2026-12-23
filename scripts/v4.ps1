# v4 kampanyası ayarları (yalnızca bu PowerShell penceresinde geçerlidir; .env dosyasına dokunmaz).
# Kullanım (proje klasöründe):   . .\scripts\v4.ps1
$env:KAMPANYA = "v4"
$env:DATABASE_URL = "postgresql+psycopg://dfa:dfa@localhost:5432/dfa_v4"
$env:DB_ADI = "dfa_v4"       # panel bu veritabanini gosterir
$env:B_KATMANLAR = "hepsi"
$env:AG_GERCEKCI = "1"
$env:TETIKLE = "1"
$env:TEKRAR_SAYISI = "1"     # tekrarlar tur tur kosulur: calistir --tur 3
Write-Host "v4 ayarlari yuklendi: KAMPANYA=v4, veritabani dfa_v4" -ForegroundColor Green

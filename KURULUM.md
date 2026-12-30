# Kurulum ve çalıştırma (adım adım)

Bu belge projeyi sıfırdan, **bizim çalıştırdığımız şekilde** başka bir bilgisayarda çalıştırmak içindir.
Her şey tek klasörde durur: kod, veri (`data/`), emülatör imajları (`avd/`) ve Python ortamı (`.venv/`).

> Belge kurulum amaçlı olduğu için Türkçedir (ADR-0006'daki "kullanıcıya dönük kurulum belgesi" istisnası).

## 0) Gerekenler

| Bileşen | Bizim kullandığımız | Not |
|---|---|---|
| İşletim sistemi | Windows 10/11 (64 bit) | Sanallaştırma BIOS'ta açık olmalı |
| İşlemci / bellek | 20 mantıksal çekirdek, 32 GB RAM | 2 çift (4 emülatör) için en az 16 çekirdek ve 32 GB önerilir; 1 çift için 16 GB yeter |
| Disk | ~70 GB boş (avd ~60 GB, data ~10 GB) | SSD önerilir |
| Python | 3.12 | `uv` ile kurulur |
| Docker Desktop | WSL 2 motoru | Veritabanı, panel ve sahte ağ burada çalışır |
| Android Studio | SDK Manager için | Android 11 (API 30) **Google APIs Intel x86_64 Atom** imajı, Emulator, Platform-Tools, Command-line Tools |
| Windows özelliği | Windows Hypervisor Platform (WHPX) | "Windows özelliklerini aç/kapat" içinden |
| frida-server | 17.28.0, android-x86_64 | github.com/frida/frida/releases/tag/17.28.0 |

APK kaynakları için **kendi** anahtarlarınız gerekir (`.env` içine): MalwareBazaar (auth.abuse.ch, ücretsiz) ve
isteğe bağlı VirusTotal. Anahtarlar hiçbir zaman depoya yazılmaz.

## 1) Projeyi kur (bir kez)

```powershell
cd D:\projeler
git clone https://github.com/serdarkafali/davranis-farki-analizi.git
cd davranis-farki-analizi
pip install uv
uv sync                                   # .venv oluşturur, bağımlılıkları kurar
copy .env.example .env                    # sonra .env'i düzenleyin: anahtarlar, FRIDA_SERVER yolu
docker compose --profile merkez --profile ag up -d --build
```

Kontrol: `http://localhost:8000` paneli açılmalı; `dir data\sahte_ag\ca` bir `.0` dosyası göstermeli.

## 1b) Güvenlik (zararlı çalıştırmadan önce ZORUNLU)

**Yönetici** PowerShell'de, proje klasöründe:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\guvenlik.ps1
```

Emülatörün gerçek internete ve ev ağına çıkışını Windows güvenlik duvarında kapatır (Android Studio emülatörleri de
internetsiz kalır; geri almak için aynı komutun sonuna `-Kaldir`). Emülatörler hazırlandıktan sonra (adım 2):

```powershell
.\.venv\Scripts\python.exe -m dfa guvenlik-kontrol
```

Bütün satırlar GEÇTİ olmadan `calistir` başlamaz. Ayrıntı: [ADR-0013](docs/adr/0013-guvenlik-kilidi-ve-v4.md).
Zararlı APK'ları asla kendi telefonunuza kurmayın.

## 2) Veri ve emülatörler (bir kez)

```powershell
.\.venv\Scripts\python.exe -m dfa veri-indir            # MalwareBazaar + F-Droid (uzun sürer, kaldığı yerden devam eder)
.\.venv\Scripts\python.exe -m dfa apkpure-indir --hedef 150   # isteğe bağlı ikinci iyi huylu kaynak
.\.venv\Scripts\python.exe -m dfa emu-hazirla            # her çift için AVD + temiz_A / temiz_B anlık görüntüleri
.\.venv\Scripts\python.exe -m dfa emu-test --sure 40     # kısa deneme: iki ortam da çalışmalı
.\.venv\Scripts\python.exe -m dfa ortam-yoklama          # B'nin gerçek cihaz gibi göründüğünü doğrular
```

## 3) Kampanyalar

Her kampanya ayrı veritabanı ve ayrı klasörler kullanır; biri diğerini bozmaz.

| Kampanya | Ne | Nasıl seçilir |
|---|---|---|
| v1 | Sunumdaki ilk sürüm (895 APK, tekrarlı paketler dahil) | `KAMPANYA=v1` |
| v2 | Paket başına tek APK, eşit sınıf, aile tavanı 30, gerçekçi B (676 APK) | `.env`: `KAMPANYA=v2`, `DATABASE_URL=.../dfa_v2` |
| v2k | v2'nin 100 APK'lık alt kümesi, B katmanları kapalı (kontrol) | `KAMPANYA=v2k`, `B_KATMANLAR=yok` |
| v3 | Aynı 100 APK, gerçekçi ağ + tetikleme + her ortamda 3 tekrar | `. .\scripts\v3.ps1` |
| v4 | 1200 tekil APK (600 + 600), güvenlik kilidi, 3 tur, anlamsal analiz | `. .\scripts\v4.ps1` |

v4: `pozitif-kontrol` geçtikten sonra `calistir --tur 3`, ardından `ozellik-cikar` ve `anlamsal-analiz`.

Bir kampanyayı baştan koşmak (örnek v2):

```powershell
docker compose exec postgres createdb -U dfa dfa_v2
.\.venv\Scripts\python.exe -m dfa v2-sec --aile-tavani 30     # data\manifest_v2.csv
.\.venv\Scripts\python.exe -m dfa db-kur
.\.venv\Scripts\python.exe -m dfa calistir                    # Ctrl+C durdurur; yeniden çalıştırınca kaldığı yerden
.\.venv\Scripts\python.exe -m dfa durum                       # ya da http://localhost:8000
```

## 4) Analiz ve rapor

```powershell
.\.venv\Scripts\python.exe -m dfa ozellik-cikar
.\.venv\Scripts\python.exe -m dfa veri-hunisi                 # veri akışı, aile × aşama
.\.venv\Scripts\python.exe -m dfa degerlendir --alt-kume all  # A, B, A+B, D, A+D karşılaştırması
.\.venv\Scripts\python.exe -m dfa d-varyantlari               # D'nin alternatif tanımları
.\.venv\Scripts\python.exe -m dfa kacinma-analizi             # özellik ve örnek başına kaçınma
.\.venv\Scripts\python.exe -m dfa rapor-tablolari             # rapor tabloları ve grafikleri
```

Kontrol karşılaştırması (v2k penceresinde): `.\.venv\Scripts\python.exe -m dfa kontrol-karsilastir`.

Bütün çıktılar `sonuclar\<kampanya>\` altına yazılır; depoda hepsinin bizim ürettiğimiz kopyası vardır.

## 4b) Web arayüzü

```powershell
uv run python -m dfa arayuz                # tarayıcıda http://localhost:8600 açılır; kapatmak için Ctrl+C
uv run python -m dfa arayuz --pencereli    # canlı analizde emülatör pencereleri de görünür
```

Gerekenler ve adımlar tek sayfada: [ARAYUZ.md](ARAYUZ.md). Kayıtlı örnekler için yalnızca `uv sync` yeterlidir.

## 5) Süreler (bizim bilgisayarımızda)

| İş | Süre |
|---|---|
| Bir APK, bir çift, tek tekrar (kurulum + 180 sn A ve B eş zamanlı + kayıt) | ~4 dk |
| v2 (676 APK, 2 çift) | ~26 saat |
| v3 (100 APK × 3 tekrar, 2 çift) | ~14 saat |
| `ozellik-cikar` (v2) | 20–60 dk |
| `degerlendir` (v2) | 30–40 dk |

## 6) Sık karşılaşılan sorunlar

- **Emülatör takılıyor, logda `WHPX: Failed to set virtual processor context`:** Windows'u yeniden başlatın,
  sonra `calistir`. Uzun koşularda bilgisayarın uyku moduna geçmesini kapatın
  (`powercfg /change standby-timeout-ac 0`).
- **Docker açılmıyor ("WSL is unresponsive"):** yönetici PowerShell'de
  `taskkill /f /im wslservice.exe; Restart-Service WslService -Force; wsl -l -v`, sonra Docker Desktop.
  **Reset / Clean data** düğmelerine basmayın: veritabanları oradadır.
- **Windows Defender zararlı APK'ları siliyor:** yalnızca `data\tmp` klasörünü dışlama listesine ekleyin.
  Zararlılar diskte şifreli ZIP olarak durur; yalnızca analiz sırasında `data\tmp` içinde açılır ve sonra silinir.
  Defender'ı kapatmayın.
- **Durdurduktan sonra emülatör süreçleri kaldıysa:**
  `Get-Process qemu*,emulator*,adb -ErrorAction SilentlyContinue | Stop-Process -Force`

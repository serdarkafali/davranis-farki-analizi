# Farklı Android Analiz Ortamlarında Davranış Farklılıklarının Tespiti

[![CI](https://github.com/serdarkafali/davranis-farki-analizi/actions/workflows/ci.yml/badge.svg)](https://github.com/serdarkafali/davranis-farki-analizi/actions/workflows/ci.yml)

> **Belgeler:** [Mimari](docs/mimari.md) · [Yol haritası](docs/yol-haritasi.md) · [Karar kayıtları (ADR)](docs/adr/) · [Katkı rehberi](CONTRIBUTING.md)
> **Sürümler:** `v1.0-sunum` sunumda gösterilen sürümdür (commit `f74c14f`). Geliştirme `main` üzerinde sürer.
BMT440 Mobil Güvenlik — Serdar Kafalı, Harun Reşit Mercan, Enes Özmekik

Aynı APK, birbirinin tıpatıp aynısı olan iki emülatörde aynı anda ve aynı Monkey seed'i ile 180 sn çalıştırılır.
- **Ortam A:** standart emülatör
- **Ortam B:** aynı imaj + gerçek kullanıcı izleri (rehber, SMS, arama kaydı, fotoğraf, pil) + Frida ile cihaz kimliği sahteleme (Samsung S21, Turkcell SIM, QEMU izleri gizli)

Her iki ortamda strace, Frida ve ağ kayıtları toplanır. Bu kayıtlardan davranış fark vektörü (D = log1p(B) − log1p(A), bkz. [ADR-0004](docs/adr/0004-ortam-farki-vektoru.md)) çıkarılır ve makine öğrenmesiyle sınıflandırma yapılır.

## Mimari
```
            ┌──────────────────────── Ana bilgisayar (Docker) ───────────────────────┐
APK'lar ──► │ PostgreSQL (apk + kosu tabloları, iş kuyruğu)   Panel :8000 (izleme+APK) │
            └──────────────▲──────────────────────────────────────────▲───────────────┘
                           │ FOR UPDATE SKIP LOCKED                   │ APK indirme
   Her bilgisayar:  worker (çift 0) ... worker (çift N-1)  ◄──────────┘
                     │  Emülatör A ──┐  aynı AVD, -read-only, temiz_A / temiz_B snapshot
                     │  Emülatör B ──┘  Frida ajanı + strace + -tcpdump, aynı seed Monkey
                     └► Sahte ağ (Docker): DNS -> 10.0.2.2, HTTP/HTTPS 200 OK (kontrollü, deterministik)
Sonra: ozellik-cikar -> egit -> sonuclar/rapor.md + grafikler
```

## Hocanın maddeleri → nerede karşılanıyor
| # | İster | Kod |
|---|---|---|
| 1 | Ortam farkı dışında her şey aynı | `emulator/yonetici.py`: tek AVD, `-read-only` kopyalar, aynı RAM/CPU |
| 2 | 180 sn + aynı Monkey seed | `kosucu.py`: `monkey_seed(sha256)`, `ANALIZ_SURESI` |
| 3 | Frida, strace, ağ ayrı kayıt | `data/runs/<sha>/<A|B>/frida.jsonl.gz, strace.txt.gz, meta.json` + pcap |
| 4 | Fark vektörü | `model/veri.py`: `D = log1p(B) − log1p(A)` |
| 5 | İyi huylularla doğrulama | `egitim.py`: fark kalibrasyonu, saklanma analizi, ortam dedektörü, ağ doğrulama |
| 6 | Temiz başlangıç | Her APK'dan önce `snapshot load temiz_<ortam>` |
| 7 | İzole ve kontrollü ağ | `docker/sahte_ag` + emülatör içi iptables |
| 8 | SHA-256 + ortam kimliği eşleşmesi | `kosu` tablosu: `(sha256, ortam, tekrar, sure_hedef)` benzersiz |
| 9 | Başarısız/eksik ayrı | `kosu.durum` (basarili / eksik / basarisiz) + `basarisiz_indirmeler.csv` |
| 10 | Train/test sızıntısı yok | Paket adı ve imza sertifikasıyla grup (`grup_id`) + StratifiedGroupKFold |
| 11 | Accuracy, Precision, Recall, F1, CM | `egitim.py` + `karisiklik_*.png` |
| 12 | Kod + çıktı + sonuç | Bu repo + `data/` + `sonuclar/` |

Öneriler: SHAP (`shap_ozet.png`), ablation (`3_ablation.csv`), süre (`sure-kosusu` + `sure-deneyi`), kaynak (`8_kaynak.csv`), tekrarlanabilirlik (`tekrar-kosusu` + `tekrar-deneyi`).

## Kurulum (Windows, her bilgisayar)
1. Python 3.12 + `pip install -r requirements.txt` (PyCharm'da .venv)
2. Android Studio → SDK Manager:
   - SDK Platforms → Android 11.0 (R) → **Google APIs Intel x86_64 Atom System Image**
   - SDK Tools → **Android SDK Command-line Tools (latest)**, Android Emulator, Platform-Tools
3. Docker Desktop
4. `copy .env.example .env` ve düzenle

## Çalıştırma sırası
```powershell
# 0) Veri (yapıldı)
python -m dfa veri-indir

# 1) Backend (ana bilgisayar)
docker compose --profile merkez --profile ag up -d --build
python -m dfa db-kur

# 2) Emülatör snapshot'ları (her bilgisayarda bir kez)
python -m dfa emu-hazirla
python -m dfa emu-test          # 30 sn'lik duman testi

# 3) Toplu analiz (Ctrl+C ile durur, tekrar çalıştırınca kaldığı yerden devam eder)
python -m dfa calistir
python -m dfa durum             # ya da http://localhost:8000

# 4) Özellik + model
python -m dfa ozellik-cikar
python -m dfa egit              # sonuclar/rapor.md

# 5) Ek deneyler (küçük örneklem)
python -m dfa tekrar-kosusu --apk-sayisi 10 --tekrar 3
python -m dfa sure-kosusu --apk-sayisi 30
python -m dfa ozellik-cikar
python -m dfa tekrar-deneyi
python -m dfa sure-deneyi
```

## Kod yapısı
```
ajanlar/            Frida ajanı (cekirdek.js) + derlenmiş paketler (ortam_a/b.bundle.js)
docker/sahte_ag     Kontrollü ağ: sahte DNS + HTTP/HTTPS
docker/panel        İzleme paneli + APK dağıtımı (FastAPI)
dfa/dataset         MalwareBazaar + F-Droid otomatik indirme, SDK/ABI filtresi
dfa/db              PostgreSQL şeması, iş kuyruğu, manifest yükleme ve gruplama
dfa/emulator        adb, emülatör/snapshot yönetimi, tek koşu, çift worker
dfa/ozellik         strace / Frida / pcap özellik çıkarımı
dfa/model           Fark vektörü, modeller, eşik ayarı, deneyler, SHAP
```

## Güvenlik notları
- Zararlılar diskte şifreli ZIP olarak durur (şifre: `infected`). Sadece analiz anında `data/tmp` klasörüne açılır ve analizden sonra silinir. Windows Defender bu dosyaları silerse `data\tmp` klasörünü Defender istisnasına ekleyin.
- Emülatörün internet çıkışı kapalıdır. Bütün DNS ve HTTP(S) istekleri sahte ağ servisine gider.

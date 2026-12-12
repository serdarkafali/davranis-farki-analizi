# Ekip kurulumu (Harun ve Enes)

Merkez Serdar'ın bilgisayarı: veritabanı + panel + APK'lar orada. Siz kendi bilgisayarınızda emülatörleri çalıştırırsınız. İşler otomatik paylaşılır: kimse aynı APK'yı iki kez analiz etmez.

## 0) Serdar (bir kez)
1. https://tailscale.com/download adresinden Tailscale'i kur ve giriş yap. Harun ile Enes'i **Admin console → Users → Invite** ile davet et (ya da aynı hesapla giriş yapın).
2. Tailscale IP'ni öğren: `tailscale ip -4` (ör. `100.101.102.103`). Bu IP'yi ekibe gönder.
3. Windows güvenlik duvarında portları aç (PowerShell, **Yönetici olarak**):
   ```powershell
   New-NetFirewallRule -DisplayName "DFA Postgres+Panel" -Direction Inbound -Protocol TCP -LocalPort 5432,8000 -Action Allow
   ```
4. Kontrol: Harun tarayıcıda `http://<SERDAR_IP>:8000` adresini açabiliyorsa her şey tamam.

## 1) Ortak adımlar (Harun ve Enes)
1. **Tailscale**'i kur ve Serdar'ın davetiyle giriş yap.
2. **Python 3.12** kur. 3.13/3.14 değil.
3. **Docker Desktop**'ı kur ve aç.
4. **Android Studio → SDK Manager**:
   - SDK Tools: *Android SDK Command-line Tools (latest)*, *Android Emulator*, *Android SDK Platform-Tools*
   - SDK Platforms → *Show Package Details* → **Android 11.0 (R)** altında:
     - Harun (Windows/Intel): **Google APIs Intel x86_64 Atom System Image**
     - Enes (Mac M3): **Google APIs ARM 64 v8a System Image**
5. **frida-server 17.28.0** (sürüm birebir aynı olmalı):
   - Harun: `frida-server-17.28.0-android-x86_64.xz`
   - Enes: `frida-server-17.28.0-android-arm64.xz`
   - Kaynak: https://github.com/frida/frida/releases/tag/17.28.0. İndir, aç (`python -c "import lzma,shutil;shutil.copyfileobj(lzma.open('DOSYA.xz'),open('frida-server','wb'))"`) ve yolunu not et.
6. Projeyi (`DavranisFarki.zip`) aç, klasörde terminal aç:
   ```bash
   python -m venv .venv
   # Windows: .\.venv\Scripts\Activate.ps1     Mac: source .venv/bin/activate
   pip install -r requirements.txt
   ```
7. `.env.example` dosyasını `.env` adıyla kopyala ve aşağıdaki değerleri yaz.

### Harun'un .env dosyası (Windows, 16 GB)
```
DATABASE_URL=postgresql+psycopg://dfa:dfa@<SERDAR_IP>:5432/dfa
APK_KAYNAK_URL=http://<SERDAR_IP>:8000
WORKER_ADI=harun
SISTEM_IMAJI=system-images;android-30;google_apis;x86_64
CIFT_SAYISI=2
FRIDA_SERVER=C:\yol\frida-server
```

### Enes'in .env dosyası (Mac M3 Pro, 36 GB)
```
DATABASE_URL=postgresql+psycopg://dfa:dfa@<SERDAR_IP>:5432/dfa
APK_KAYNAK_URL=http://<SERDAR_IP>:8000
WORKER_ADI=enes
ANDROID_SDK_ROOT=/Users/<kullanici>/Library/Android/sdk
SISTEM_IMAJI=system-images;android-30;google_apis;arm64-v8a
CIFT_SAYISI=4
FRIDA_SERVER=/Users/<kullanici>/frida-server
```

## 2) Çalıştırma (Harun ve Enes)
```bash
docker compose --profile ag up -d --build   # sadece sahte ağ (veritabanı Serdar'da)
python -m dfa emu-hazirla                   # AVD + snapshot'lar (AVD başına ~3 dk)
python -m dfa emu-test                      # 30 sn duman testi: iki ortamda "basarili" görülmeli
python -m dfa calistir                      # toplu analiz (Ctrl+C ile durur, tekrar çalıştırınca devam eder)
```
İlerleme: `http://<SERDAR_IP>:8000`

## 3) Analiz bitince (herkes kendi bilgisayarında)
Ham kayıtlar (strace/Frida/pcap) her bilgisayarda yerel kalır. Özellik çıkarımı orada yapılır ve sonuç merkez veritabanına yazılır:
```bash
python -m dfa ozellik-cikar
```
Model eğitimini Serdar yapar: `python -m dfa egit`.

## Sık sorunlar
- `emu-test` "adb no emulators found" verirse: `adb kill-server` ve sonra `adb start-server`.
- "disk space" hatası: AVD'ler proje klasöründeki `avd/` altına kurulur; o diskte en az 40 GB boş yer olmalı.
- Mac'te x86'ya özgü bazı APK'lar kurulamaz. Bunlar otomatik olarak kuyruğa geri döner ve Windows bilgisayarlardan biri işler.

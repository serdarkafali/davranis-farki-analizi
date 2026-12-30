# Web arayüzünü çalıştırma

| | A) Kayıtlı örnekler | B) Asıl çalışma (canlı analiz) |
|---|---|---|
| Ne yapar? | Daha önce iki ortamda koşturduğumuz 987 APK'nın **kaydını** modele verir. APK yeniden çalışmaz; model o anda eğitilir ve karar verir | Yüklenen **yeni APK'yı** iki emülatörde 180 saniye çalıştırır, kaydeder, sonra model karar verir |
| Kurulum | Basit: yalnızca Python. `baslat.bat` bunu kendisi yapar | Docker, Android emülatörü ve Frida gerekir; B bölümündeki adımlar elle yapılır |

**`baslat.bat` yalnızca A bölümü içindir;** Docker'ı ve emülatörü kurmaz. Sistemin asıl çalışmasını görmek için B bölümünü izleyin.

## A) Kayıtlı örneklerle deneme (emülatör gerekmez)

Gerekenler: Python 3.12 ve Git. PowerShell'de:

```powershell
git clone https://github.com/serdarkafali/davranis-farki-analizi.git
cd davranis-farki-analizi
pip install uv
uv sync
uv run python -m dfa arayuz
```

Git yoksa projeyi [ZIP olarak indirip](https://github.com/serdarkafali/davranis-farki-analizi/archive/refs/heads/main.zip)
çıkarın, klasörün içinde PowerShell açın ve `pip install uv` satırından devam edin.
"uv tanınmıyor" hatası çıkarsa `uv` yerine `python -m uv` yazın (ör. `python -m uv sync`).

> **İsteğe bağlı kolaylık:** Yalnızca bu bölümün (A) adımlarını `baslat.bat` dosyası da yapar; klasörde çift tıklamak yeterlidir (Python kurulu
> olmalıdır). Çalışmazsa yukarıdaki komutları kullanın.

Sonra:

1. Tarayıcıda `http://localhost:8600` açılır (açılmazsa adresi elle yazın). Model birkaç saniyede hazırlanır.
2. "Rastgele zararlı" ya da "Rastgele temiz" düğmesine basın veya listeden bir APK seçin.
3. Seçilen APK eğitimden çıkarılır, model kalanlarla yeniden eğitilir ve karar ekrana gelir.

`lib_lightgbm.dll` ile ilgili bir hata çıkarsa Microsoft Visual C++ Redistributable (x64) kurun.

Kapatmak için açılan pencerede `Ctrl+C`. Sağ üstteki "Canlı analiz kapalı" yazısı bu bölüm için normaldir.

## B) Yeni bir APK yükleyip çalıştırma (canlı analiz)

### B1) Bir kez kurulacaklar

| Ne | Not |
|---|---|
| Windows 10/11, en az 16 GB RAM, yaklaşık 25 GB boş disk | BIOS'ta sanallaştırma, Windows özelliklerinde **Windows Hypervisor Platform** açık olmalı |
| Docker Desktop | Sahte ağ burada çalışır |
| Android Studio > SDK Manager | **Android 11 (API 30) Google APIs Intel x86_64 Atom** imajı, Android Emulator, Platform-Tools, Command-line Tools (latest) |
| frida-server 17.28.0, android-x86_64 | github.com/frida/frida/releases/tag/17.28.0 adresinden indirin, `.xz` dosyasını açın |

### B2) Kurulum (bir kez, sırayla)

A bölümündeki `uv sync` adımından sonra, proje klasöründe:

```powershell
copy .env.example .env
```

`.env` dosyasında yalnızca iki satırı düzenleyin (API anahtarı gerekmez):

```
FRIDA_SERVER=C:\FridaLab\frida-server      <- açtığınız frida-server dosyasının yolu
AVD_HOME=./avd
```

```powershell
docker compose --profile ag up -d --build          # sahte ağ
uv run python -m dfa emu-hazirla --cift 1          # iki emülatör ve temiz başlangıç görüntüleri
```

Ardından **yönetici olarak açılmış** bir PowerShell'de, proje klasöründe:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\guvenlik.ps1
```

Bu komut emülatörün gerçek internete çıkışını Windows güvenlik duvarında kapatır. Geri almak için sonuna `-Kaldir` ekleyin.
Son olarak normal pencerede yalıtımı sınayın; bütün satırlar **GEÇTİ** olmalıdır:

```powershell
uv run python -m dfa guvenlik-kontrol
```

### B3) Her kullanımda

```powershell
docker compose --profile ag up -d
uv run python -m dfa arayuz
```

1. Sağ üstte **"Canlı analiz hazır"** yazmalıdır. "Eksik" yazıyorsa düğmeye basın; neyin eksik olduğu ve komutu görünür.
2. APK'yı sayfaya bırakın. İlk deneme için zararsız test uygulamamız: `pozitif_kontrol\apk\kontrol_acik.apk`.
3. "Canlı analiz et" düğmesine basın. İki emülatör açılır, uygulama 180 saniye izlenir, sonra model karar verir.
   Toplam 5–6 dakika sürmesi beklenir.

`--pencereli` eklenirse emülatör pencereleri de görünür: `uv run python -m dfa arayuz --pencereli`.

### B4) Zararlı örnek yüklerken

- MalwareBazaar'dan inen ZIP'i **açmadan** yükleyin (parolası `infected`); program kendisi açar ve koşudan sonra siler.
- Windows Defender dosyayı silerse yalnızca `data\tmp` klasörünü dışlama listesine ekleyin. Defender'ı kapatmayın.
- Zararlı APK'yı kendi telefonunuza ya da başka bir emülatöre kurmayın.

## Sonucu okurken

- Karar, Ortam A kaydıyla verilir. Skor %50 ve üstüyse "Zararlı" yazar.
- **Kesin hüküm değildir.** Eğitimdeki temiz uygulamaların çoğu F-Droid'den geldiği için mağaza uygulamalarında yanlış
  alarm yüksektir (APKPure'dan aldığımız 22 temiz uygulamanın 8'i). Kendi küçük test uygulamalarımıza da "zararlı" diyebilir.
- Uygulama ilk 30 saniyede kapanırsa karar verilmez.

## Sınama durumu

Kayıtlı örnekler, APK yükleme ve sonuç ekranı sınandı. Canlı koşu, 1.200 APK'nın çalıştırıldığı kodun aynısını kullanır;
ancak arayüzden başlatılan canlı koşu gerçek emülatörle henüz denenmedi, yalnızca emülatör adımı taklit edilerek sınandı.
Sorun çıkarsa aynı koşu komut satırından da yapılabilir (`KURULUM.md`, adım 2 ve 3).

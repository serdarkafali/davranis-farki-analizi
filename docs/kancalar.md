# Frida kancaları: envanter ve kaynaklar

Bu belge hocanın "kaç kanca kullanılıyor, hangi kancayı nereden aldınız?" sorusunun cevabıdır.

## Kaynak ve yöntem

- **Kancaların kodu bu projede yazıldı** (`ajanlar/cekirdek.js`). Frida CodeShare'den ya da başka bir
  depodan hazır betik kopyalanmadı. Hazır betikler genellikle tek bir ortamda sahteleme yapar ve olay
  kaydetmez; bizim tasarımımızda aynı kancanın iki ortamda aynı olayı kaydetmesi gerekiyordu
  (aşağıdaki "tasarım kuralı").
- **Teknik:** Java kancaları `frida-java-bridge` (`Java.use(...).overloads[i].implementation`), native
  kancalar `Interceptor.attach` ile kurulur. Bir metodun bütün aşırı yüklemeleri (overload) kancalanır.
  Kaynak: Frida resmî belgeleri (frida.re/docs/javascript-api).
- **Hangi API'lerin kancalanacağı ve B'deki sahte değerler literatürden seçildi:**
  - Emülatör kontrolleri (Build alanları, telefon kimlikleri, qemu dosya ve özellikleri, sensörler):
    Vidas & Christin, "Evading Android Runtime Analysis via Sandbox Detection", AsiaCCS 2014;
    Petsas ve ark., "Rage Against the Virtual Machine", EuroSec 2014;
    Jing ve ark., "Morpheus: Automatically Generating Heuristics to Detect Android Emulators", ACSAC 2014.
  - Hassas davranışlar (SMS, dinamik kod yükleme, komut çalıştırma, kripto, ağ, ekran üstü çizim,
    erişilebilirlik): DroidBox ve Andrubis (Lindorfer ve ark., 2014) gibi dinamik analiz sistemlerinin
    izlediği API listeleri ve bankacılık trojanlarının bilinen davranışları.
- **Doğrulama:** "Anlamsız sonuç olmasın" diye kancaların işe yarayıp yaramadığı ölçüldü:
  `dfa ortam-yoklama` 36 bilinen emülatör kontrolünü uygulamanın içinden çalıştırır. Sonuç: A'da 23,
  B'de 0 kontrol "emülatör" diyor (`sonuclar/v3/yoklama/yoklama.md`). Yoklama iki sızıntı buldu
  (sensör adları, `/proc/cpuinfo` izni); ikisi düzeltildi.

## Tasarım kuralı

Her kanca **iki ortamda da** kurulur ve **aynı olayı** kaydeder; yalnızca döndürülen değer B'de değişir.
Kanca yalnızca B'de kurulsaydı A ile B arasında araçtan doğan yapay bir fark oluşurdu (hocanın 1. maddesi:
iki ortamda aynı araçlar). Tek istisna `WifiInfo.getSSID`: yalnızca B'de değer değiştirir, olay kaydetmez.

## Sayılar

| Tür | Kanca sayısı |
|---|---|
| Java metot kancası | 58 |
| Native (libc) kancası | 13 |
| **Toplam** | **71** |
| Ayrıca: B'de değeri değiştirilen statik `Build` alanı (kanca değil, alan ataması) | 21 |
| Ayrıca: sistem çağrıları (strace, kanca değil; bütün sistem çağrıları) | hepsi |

## Java kancaları

`Kayıt türü`: `api` hassas davranış, `kontrol` ortam kontrolü girişimi, `ag` ağ.
`B'de`: B ortamında dönen değer.

| # | Sınıf.metot | Kayıt | B'de | Neden / kaynak |
|---|---|---|---|---|
| 1–15 | `TelephonyManager`: getDeviceId, getImei, getMeid, getSubscriberId, getSimSerialNumber, getLine1Number, getSimOperator, getSimOperatorName, getNetworkOperator, getNetworkOperatorName, getSimCountryIso, getNetworkCountryIso, getSimState, getPhoneType, getNetworkType | api | Galaxy S21 + Turkcell değerleri | Emülatörün sabit IMEI/numara/operatör değerleri (Vidas 2014, Petsas 2014) |
| 16 | `Settings$Secure.getString` (android_id) | api | sabit gerçekçi ID | Cihaz kimliği |
| 17 | `SystemProperties.get` | kontrol | gerçek cihaz özellikleri | `ro.kernel.qemu`, `ro.hardware` vb. (Morpheus 2014) |
| 18 | `File.exists` | kontrol | qemu izleri için `false` | `/dev/qemu_pipe` vb. dosya izleri (Petsas 2014) |
| 19 | `Debug.isDebuggerConnected` | api | değişmez | Hata ayıklayıcı kontrolü |
| 20–22 | `SmsManager`: sendTextMessage, sendMultipartTextMessage, sendDataMessage | api | değişmez | Ücretli SMS (Joker vb.) |
| 23–24 | `LocationManager`: getLastKnownLocation, requestLocationUpdates | api | değişmez | Konum takibi |
| 25 | `ContentResolver.query` | api | değişmez | Rehber, SMS, arama kaydı okuma |
| 26–28 | `DexClassLoader`, `InMemoryDexClassLoader`, `PathClassLoader` (yapıcı) | api | değişmez | Dinamik kod yükleme |
| 29–30 | `Runtime.exec`, `ProcessBuilder.start` | api | değişmez | Komut çalıştırma |
| 31 | `Cipher.getInstance` | api | değişmez | Şifreleme |
| 32–33 | `ApplicationPackageManager`: getInstalledPackages, getInstalledApplications | api | değişmez | Hedef uygulama tarama (bankacılık trojanları) |
| 34–35 | `DevicePolicyManager`: lockNow, resetPassword | api | değişmez | Fidye/ekran kilidi |
| 36–37 | `AudioRecord.startRecording`, `MediaRecorder.start` | api | değişmez | Ses kaydı (casus yazılım) |
| 38 | `Camera.open` | api | değişmez | Kamera |
| 39 | `ClipboardManager.getPrimaryClip` | api | değişmez | Pano okuma |
| 40 | `AccessibilityService.onServiceConnected` | api | değişmez | Erişilebilirlik kötüye kullanımı |
| 41 | `WindowManagerImpl.addView` | api | değişmez | Ekran üstü çizim (overlay saldırısı) |
| 42 | `NotificationManager.notify` | api | değişmez | Bildirim |
| 43–44 | `PackageManager` / `ApplicationPackageManager.setComponentEnabledSetting` | api | değişmez | Uygulama simgesini gizleme |
| 45–46 | `WebView.loadUrl`, `WebView.addJavascriptInterface` | api | değişmez | Sahte giriş sayfası (web inject) |
| 47 | `URL.openConnection` | ag | değişmez | HTTPS olsa bile URL'yi düz metin görmek için |
| 48–51 | `GLES20/30/31/32.glGetString` | kontrol | Mali-G78 / ARM | Emülatör GPU adı (katman: gpu) |
| 52–53 | `Sensor.getName`, `Sensor.getVendor` | kontrol | gerçek yonga adları (LSM6DSO, AK09918...) | "Goldfish" sensör adı izi (Vidas 2014) |
| 54 | `SensorManager.getSensorList` | kontrol | S21'de olmayan nem/sıcaklık sensörleri gizli | Sensör listesi izi |
| 55 | `SensorManager.getDefaultSensor` | kontrol | aynı (nem/sıcaklık için `null`) | Sensör listesi izi |
| 56 | `Settings$Global.getInt` (adb_enabled, development_settings_enabled) | kontrol | 0 | USB hata ayıklama izi |
| 57 | `Build.getSerial` | api | gerçekçi seri no | Seri numarası |
| 58 | `WifiInfo.getSSID` | — | "Superonline_5G" | "AndroidWifi" izi (yalnızca B) |

## Native (libc) kancaları

| # | Fonksiyon | Kayıt | B'de | Neden |
|---|---|---|---|---|
| 1 | `getaddrinfo`, `android_getaddrinfofornet`, `android_getaddrinfofornetcontext` (3 fonksiyon) | ag (dns) | değişmez | Uygulamanın kendi DNS sorguları. Son ikisi v4'te eklendi: Java katmanı ad sorgularını bunlarla yapar (v1–v3'te kaydedilmiyordu; o sürümlerde toplam 69 kanca vardı) |
| 2 | `connect` | ag / kontrol | Frida portuna (27042/27043) bağlantı reddedilir | Ağ bağlantıları; Frida tespiti |
| 3–4 | `send`, `sendto` | ag (bayt) | değişmez | Gönderilen veri miktarı |
| 5–10 | `access`, `open`, `openat`, `fopen`, `stat`, `lstat` | kontrol | qemu izleri için var olmayan yol | Native koddan dosya izi kontrolü |
| 11 | `__system_property_get` | kontrol | gerçek cihaz özellikleri | Native koddan `ro.*` kontrolü |

Not: bir sınıf o cihazda/uygulamada yoksa kanca sessizce atlanır; bu yüzden gerçekte kurulan sayı cihaza göre biraz daha az olabilir.

## Bilerek yapılmayanlar

- Çalışma süresi (uptime) sahtelenmedi: `SystemClock` kancaları zamanlayıcıları bozuyor.
- Dokunma davranışı (insan benzeri dokunuş) sahtelenmedi; Monkey kullanılıyor.
- Ayrı süreçte (`android:process`) çalışan bileşenler izlenmez; yalnızca ana süreç.

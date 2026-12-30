# ADR-0009: Ortam B'nin gerçekçilik katmanları

- **Durum:** Önerildi (pilot koşudan sonra kesinleşir)
- **Tarih:** 2026-12-12 (13 Aralık'ta katmanlı yapıya güncellendi)

## Bağlam

Tekrar deneyi (10 APK × 3 tekrar) A-B farkının doğal gürültünün yalnızca ~1,3 katı olduğunu
gösterdi; D vektörü modele bilgi katmadı (ADR-0008). Dersin hocası ve literatür, emülatörü ele veren
en yaygın ipuçları olarak sabit konumu, hareketsiz sensörleri ve x86 CPU/emülatör GPU adını
gösteriyor. v1'in B ortamında konum ve sensörler sabitti, CPU bilgisi x86 görünüyordu.

## Karar

Gerçekçilik, tek bir açma-kapama yerine **bağımsız katmanlara** bölünür. `.env` içinde
`B_KATMANLAR=sensor,cpu,...` ile seçilir (`B_GERCEKCI=1` eski ayarı hepsini açar). Katmanlar
yalnızca B ortamında çalışır; A değişmez, çünkü incelenen fark budur. Katmanların ayrı olmasının
nedeni ablasyon: hangi katmanın A-B farkını gürültüye göre artırdığı ölçülebilir.

| Katman | Ne yapar | Nerede çalışır |
|---|---|---|
| `sensor` | SHA-256 tohumlu "cepte yürüyen kullanıcı": konum rotası, ivmeölçer, jiroskop, manyetik alan, ışık, azalan pil | emülatör konsolu (`sensors.py`) |
| `cpu` | `/proc/cpuinfo` üzerine Exynos 2100 görünümlü dosya (`mount --bind`), geri okunarak doğrulanır | adb |
| `gpu` | `glGetString` -> `Mali-G78 / ARM` | Frida ajanı |
| `kimlik` | `Build.SUPPORTED_ABIS` (arm64), seri no, `ID/DISPLAY/RADIO`, sensör adı ve üreticisi (gerçek yonga adları), `adb_enabled` ve `development_settings_enabled` = 0 | Frida ajanı |
| `kullanici` | 36 SMS ve 8 takvim olayı (sabit tohumlu, her koşuda aynı "kişi"). Rehber, arama kaydı ve fotoğraflar v1 snapshot'ında zaten vardır | adb (`persona.py`) |
| `uygulama` | `data/persona_apps/*.apk` içindeki yaygın uygulamalar (en çok 8) kurulur | adb |

v1'den beri B ajanı zaten model, üretici, `Build.FINGERPRINT`, `ro.kernel.qemu`, operatör ve
Wi-Fi adını taklit ediyordu; bu katmanlar o temelin üstüne eklenir ve temele dokunmaz.

### Kural: kanca iki ortamda da kurulur

Ajandaki yeni kancalar (GPU, sensör adı, geliştirici bayrakları, seri no) **A'da da kurulur ve aynı
olayı kaydeder**; yalnızca döndürülen değer B'de ve ilgili katman açıkken değişir. İlk sürümde
GPU kancası yalnızca B'de kuruluydu ve `kontrol` olayını yalnızca B kaydediyordu; bu, araçtan
doğan yapay bir A-B farkı yaratırdı (hocanın 1. maddesine aykırı). Bu sürümde düzeltildi.

### Ajana katman bildirme

Python, ajan yüklendikten sonra `{"type":"ayar","katmanlar":[...]}` mesajı gönderir; B ajanı
kancaları bu mesajdan sonra kurar ve hangi katmanları kurduğunu `hazir` yanıtında geri bildirir.
Paket yeniden derlenmediyse bu yanıt gelmez; koşu notlarına `ajan_katmanlari=bildirilmedi(paket-eski?)`
yazılır ve o koşu "kimlik/gpu açık" sayılmaz.

### Ortam parmak izi

Her B koşusunun notlarına yazılır: `katmanlar=...`, `cpuinfo_maske`, `sensor_tohum`, `sensor_komut`,
`sensor_hata`, `ajan_katmanlari`, `persona=p1.1`, `kullanici_onceki=` (yüklemeden önceki sayımlar; v1 snapshot'ında kisi:25, arama:30,
foto:12, sms:0, olay:0 beklenir), `kullanici_sms=36/36` ve `kullanici_olay=8/8` (bulunan/beklenen), `sms_kaynak=konsol:N` (yedek yol kullanıldıysa), `persona_uygulama=n/m`.

Varsayılan kapalıdır; v1 davranışı ve çalışan koşular bozulmaz.

## Düşünülen seçenekler

1. **Sensör verisini Frida ile sahtelemek:** yalnızca Java katmanı aldanır, yerel (native) okuma
   ve HAL gerçek değerleri görür. Emülatör seviyesindeki değer her katmana yansır.
2. **GPX dosyası yüklemek:** hazır ama sabit; SHA-256 tabanlı tekrarlanabilir çeşitlilik vermez.
3. **Seçilen:** emülatör konsolu + SHA tabanlı üretilmiş senaryo.

## Sonuçlar

- Sensör verisi B'ye ek bir yük bindirir (küçük, ~5 Hz soket yazısı); bu, B'nin parçasıdır.
- Bu adımların etkisi tahmini değil ölçülmelidir: pilot koşuda A-B farkının doğal gürültüye
  oranı (tekrar deneyindeki ~1,3) yeniden ölçülür. Oran artmazsa gerçekçilik fark yaratmıyor demektir
  ve bu da raporlanır.
- Doğrulanamayan nokta: SELinux `mount --bind` işlemini engelleyebilir; bu durumda
  `cpuinfo_maske=basarisiz` yazılır ve maske olmadan devam edilir.
- **Bilerek yapılmayanlar:**
  - *Açık kalma süresi (uptime):* `SystemClock.uptimeMillis` kancalanırsa Android'in `Handler`
    zamanlayıcıları da bu değeri kullandığı için uygulama içi zamanlayıcılar bozulur. Risk, kazançtan büyük.
  - *İnsan benzeri dokunma:* Monkey rastgele dokunur; bunu değiştirmek iki ortamda eşit olmayan
    gürültü getirir ve ayrı bir çalışma gerektirir.
  - Bluetooth listesi, kamera donanımı, hızlandırıcı bu sürümde yok.
- **İlk cihaz denemesinden çıkan bulgular:**
  1. v1'in `temiz_B` snapshot'ı (`yonetici._kullanici_izleri`) zaten 25 kişilik rehber, 30 arama kaydı ve
     12 fotoğraf içerir (`kullanici_onceki=kisi:25,arama:30,foto:12`). İlk sürüm bunların üstüne yenisini
     ekleyip sayıları ikiye katlıyordu; bu yüzden katman artık yalnızca SMS ve takvimi ekler.
  2. v1'in SMS komutu hiç çalışmamıştır (`sms:0`): Android SMS sağlayıcısı `content insert`'ü reddeder.
     v1 verisinde B'de SMS yoktur. v2'de yedek yol, emülatör konsolundan gelen SMS'tir (yalnızca gelen,
     şu anki saatli; `sms_kaynak=konsol:N`).
  3. Sayım komutu boş sağlayıcının "No result found." satırını da sayıyordu; artık yalnızca `Row:` sayılır.
  4. **Karıştırıcı etken:** rehber, arama ve fotoğraflar `temiz_B`'ye gömülü olduğundan v1'de B'de vardı,
     `temiz_A`'da yoktu. Yani v1'deki A-B farkının bir kısmı bu verilerden gelir ve v2'de katman kapatılsa
     bile B'de açık kalır. Ayrıştırmak için `temiz_B`'nin bu verisiz yeniden kurulması gerekir (M3'te
     ablasyon için ayrıca ele alınacak).
- **Doğrulanamayan noktalar (cihazda `emu-test` ile görülür):** `content insert` komutlarının
  SMS, arama kaydı ve takvim sağlayıcılarında kök kullanıcıyla çalışması Android sürümüne bağlıdır.
  Her adım sonucu sayar (`kullanici_sms=36/36`); eksik kalan bir adım notlarda görünür, koşu çökmez.
- `kullanici` ve `uygulama` katmanları koşu başına ek süre alır (rehber ve SMS yükleme birkaç
  saniye, her uygulama kurulumu birkaç saniye). Eş ortam bariyeri (120 sn) bu süreyi karşılar.

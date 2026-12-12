# ADR-0009: Ortam B'nin gerçekçilik katmanları

- **Durum:** Önerildi (pilot koşudan sonra kesinleşir)
- **Tarih:** 2026-12-12 (13 Aralık'ta katmanlı yapıya güncellendi)

## Bağlam

Tekrar deneyi (10 APK × 3 tekrar) A-B farkının doğal gürültünün yalnızca ~1,3 katı olduğunu
gösterdi; D vektörü modele bilgi katmadı (ADR-0008). Hocamız ve literatür, emülatörü ele veren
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
| `kullanici` | 24 kişilik rehber, 30 arama, 36 SMS, 8 takvim olayı, 12 galeri fotoğrafı (sabit tohumlu, her koşuda aynı "kişi") | adb (`persona.py`) |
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
`sensor_hata`, `ajan_katmanlari`, `persona=p1.0`, `kullanici_onceki=` (yüklemeden önceki sayımlar; temiz
snapshot'ta hepsi 0 olmalı, değilse snapshot geri yüklenmemiştir), `kullanici_kisi=24/24` (bulunan/beklenen;
arama, sms, olay, foto için de), `sms_kaynak=konsol:N` (yedek yol kullanıldıysa), `persona_uygulama=n/m`.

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
- **İlk cihaz denemesinden çıkan düzeltmeler:** (1) Sayım komutu, boş sağlayıcının "No result found." satırını
  da saydığı için SMS 0 yerine 1 görünüyordu; artık yalnızca `Row:` satırları sayılır. (2) SMS sağlayıcısı
  `content insert`'ü reddetti; yedek olarak emülatör konsolundan gelen SMS kullanılır (yalnızca gelen,
  şu anki saatli). (3) Betik her çalıştığında önce eski sahte veriyi siler (tekrar çalıştırılabilir) ve
  rehber kimliklerini varsaymaz, cihazdan okur. (4) Fotoğraf adları önbellek varlığına bağlıydı; artık
  her fotoğraf kendi tohumundan üretilir.
- **Doğrulanamayan noktalar (cihazda `emu-test` ile görülür):** `content insert` komutlarının
  SMS, arama kaydı ve takvim sağlayıcılarında kök kullanıcıyla çalışması Android sürümüne bağlıdır.
  Her adım sonucu sayar (`kullanici_sms=36/36`); eksik kalan bir adım notlarda görünür, koşu çökmez.
- `kullanici` ve `uygulama` katmanları koşu başına ek süre alır (rehber ve SMS yükleme birkaç
  saniye, her uygulama kurulumu birkaç saniye). Eş ortam bariyeri (120 sn) bu süreyi karşılar.

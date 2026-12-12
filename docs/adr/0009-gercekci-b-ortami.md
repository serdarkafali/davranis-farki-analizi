# ADR-0009: Ortam B'nin gerçekçi sensör, CPU ve GPU bilgisi

- **Durum:** Önerildi (pilot koşudan sonra kesinleşir)
- **Tarih:** 2026-12-12

## Bağlam

Tekrar deneyi (10 APK × 3 tekrar) A-B farkının doğal gürültünün yalnızca ~1,3 katı olduğunu
gösterdi; D vektörü modele bilgi katmadı (ADR-0008). Hocamız ve literatür, emülatörü ele veren
en yaygın ipuçları olarak sabit konumu, hareketsiz sensörleri ve x86 CPU/emülatör GPU adını
gösteriyor. v1'in B ortamında konum ve sensörler sabitti, CPU bilgisi x86 görünüyordu.

## Karar

`B_GERCEKCI=1` olduğunda yalnızca B ortamında (A değişmez, çünkü incelenen fark budur):

1. **Sensör senaryosu** (`dfa/emulator/sensors.py`): APK'nın SHA-256'sından türetilen tohumla,
   tekrarlanabilir bir "cepte yürüyen kullanıcı". Konum rotası (İstanbul çevresi, 1,0-1,6 m/s,
   ±3 m GPS gürültüsü), ivmeölçer (yer çekimi + yürüyüş salınımı), jiroskop, manyetik alan,
   ışık ve yavaş azalan pil. Emülatör konsoluna tek TCP bağlantısıyla gönderilir.
2. **CPU maskesi:** `/proc/cpuinfo` dosyasının üzerine Exynos 2100 görünümlü sahte dosya
   `mount -o bind` ile bağlanır; geri okunarak doğrulanır.
3. **GPU maskesi:** Frida ajanı `GLES20/30/31/32.glGetString` çağrılarında `Mali-G78 / ARM` döndürür.
4. **Ortam parmak izi:** hangi adımın çalıştığı koşunun notlarına yazılır
   (`b_gercekci`, `cpuinfo_maske`, `sensor_tohum`, `sensor_komut`, `sensor_hata`).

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
- Çevrim dışı ağırlıklı noktalar (hızlandırıcı, kamera, Bluetooth listesi) bu sürümde yok.

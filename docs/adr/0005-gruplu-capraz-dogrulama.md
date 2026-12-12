# ADR-0005: Benzer APK'ları aynı gruba koyan çapraz doğrulama

- **Durum:** Kabul edildi (aile bazlı ek değerlendirme Önerildi)
- **Tarih:** 2026-12-12

## Bağlam

Hocanın 10. maddesi: aynı ya da ilişkili APK'lar hem eğitimde hem testte olmamalı (veri sızıntısı).
Sızıntı olursa model, görmüş olduğu uygulamayı "tanır" ve skor şişer.

## Karar

1. `dfa/db/yukle.py` içinde **union-find** ile gruplama: aynı paket adı **ya da** aynı imza
   sertifikası paylaşan APK'lar tek grup olur (zincirleme dahil). Grup kimliği `grup_id`
   olarak saklanır. Mevcut veri: 895 APK → 395 grup.
2. Değerlendirme `StratifiedGroupKFold(5)` ile yapılır: bir grup asla bölünmez, sınıf oranı
   parçalarda korunur. Her turda yaklaşık %80 eğitim, %20 test.
3. Eşik seçimi ve kalibrasyon, yalnızca eğitim verisi içinde (3 katlı iç doğrulama) yapılır.

## Sonuçlar

- "395" bir APK sayısı değil **grup sayısıdır**; raporlarda hiçbir zaman APK sayısı gibi
  gösterilmez (hoca bu konuda karışıklık yaşadı).
- Zararlı **ailesi** (Ermac, Anubis...) gruplanmadı; aynı ailenin farklı paket ve sertifikalı
  örnekleri eğitim ve teste dağılabilir. Ek değerlendirme olarak "aile dışarıda" testi yapılacak.
- Aynı paket adının farklı sürümleri veri setinde bulunmamalıdır; yükleme aşamasına bu kontrol
  eklenecek (ADR-0007).

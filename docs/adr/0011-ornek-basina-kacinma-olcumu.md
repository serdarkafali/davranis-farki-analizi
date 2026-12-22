# ADR-0011: Kaçınmayı örnek başına ölçmek ve B'yi doğrudan doğrulamak

**Durum:** Kabul edildi · **Tarih:** 2026-12-22

## Bağlam

v2 ve kontrol karşılaştırması A–B farkını APK'ların **ortalaması** üzerinden ölçtü ve farkın tekrar gürültüsü
düzeyinde kaldığını buldu. Literatür, kaçamak davranışın zararlıların yalnızca küçük bir kısmında
görüldüğünü bildiriyor (Lumus 2018: 1.470'te 192; Ruggia ve ark. 2024: ~%14; Li ve ark. 2024: %15,8).
Böyle bir alt grup ortalamada kaybolur. Literatürdeki yerleşik yöntem (Disarm, Lindorfer ve ark. 2011;
Lumus) her örneği her ortamda birden çok kez koşar ve **örnek başına** karar verir.

Ayrıca "B gerçek cihaz gibi görünüyor mu?" sorusu şimdiye kadar yalnızca dolaylı ölçüldü.

## Karar

1. **Örnek başına skor (Disarm):** `TEKRAR_SAYISI=3` ile her APK her ortamda art arda 3 kez koşulur.
   Mesafe, gerçekleşen davranış kümeleri üzerinde Jaccard. Skor:
   `E = ortamlar arası ortalama mesafe − max(A içi çap, B içi çap)`. E > 0 olan APK oranı zararlı ve
   iyi huylu için ayrı raporlanır (Fisher kesin testi, AUC). Bu sayı literatürdeki %5–15 ile doğrudan
   karşılaştırılabilir. Eşik olarak 0 seçildi (sonuca bakılmadan): "ortam farkı, aynı ortamın kendi
   tekrarları arasındaki en büyük farkı aşıyor".
2. **Özellik başına test:** Her özellik ve sınıf için B − A eşleştirilmiş Wilcoxon, Benjamini–Hochberg ile
   düzeltilmiş q < 0,05.
3. **Çökme asimetrisi:** Bir ortamda çalışıp diğerinde çöken APK'lar; kesin binom (McNemar) testi.
   Kaçamak zararlının en sık tepkisi kendini kapatmaktır; bu koşular önceden yalnızca dışarıda bırakılıyordu.
4. **Ortam yoklaması:** Bilinen emülatör kontrolleri (Build alanları, qemu özellikleri ve dosyaları,
   cpuinfo, telefon kimlikleri, sensörler, Wi-Fi, adb, kullanıcı verisi) Frida ile bir uygulamanın içinden,
   ortamın ajanı yüklüyken çalıştırılır. Sonuç: A ve B'de "emülatör" diyen kontrol sayısı.

## Sınırlar

- 3 tekrar, ortam içi değişkenliğin kaba bir tahminidir; çap (en büyük mesafe) aykırı bir koşuya duyarlıdır.
- Monkey aynı tohumla bile her koşuda aynı ekran yolunu izlemeyebilir; bu, ortam içi çapa yansır ve
  skoru tutucu (fark bulmayı zorlaştıran) yönde etkiler.
- Yoklama bir sistem uygulamasında çalışır; bazı kontroller izin gerektirir ve "bilgi amaçlı" kalır.
- Gerçek cihaz referansı yoktur.

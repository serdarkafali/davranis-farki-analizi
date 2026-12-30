# ADR-0004: Ortam farkı vektörü `D = log1p(B) − log1p(A)`

- **Durum:** Kabul edildi (gürültüye göre ölçekleme Önerildi, bkz. Sonuçlar)
- **Tarih:** 2026-12-12

## Bağlam

Aynı APK'yı A (sade emülatör) ve B (gerçek telefon gibi) ortamında çalıştırıp davranış farkını
modellemek istiyorum. Ham sayılar çok dağınıktır: bir sistem çağrısı 3 kez, bir diğeri 100.000 kez
geçebilir ve çoğu özellik sıfırdır.

## Karar

Her özellik için `D = log1p(B) − log1p(A)` hesaplanır. Burada `log1p(x) = ln(1 + x)` doğal
logaritmadır (taban *e*, 10 değil). Gerekçeler:

- `+1`, sıfır değerlerinde `log(0)` tanımsızlığını önler (`log1p(0) = 0`).
- Logaritma büyük sayıları sıkıştırır; model birkaç büyük sayıya boğulmaz.
- İki logaritmanın farkı oranı verir: `D = ln((1+B)/(1+A))`. Örnek: A'da 9, B'de 99 ise
  `D = ln(100) − ln(10) = 2,30`, yani B yaklaşık 10 kat fazla.

Ayrıca kalibrasyonda (`dfa/model/egitim.py` → `_kalibre`) yalnızca **eğitim** kümesindeki iyi huylu
APK'ların medyan farkı `D` sütunlarından çıkarılır. Amaç, ortamın tüm APK'larda zaten oluşturduğu
sabit farkı sıfırlamaktır. Test kümesi bu hesaba girmez (sızıntı yok).

## Sonuçlar

- Sadece `D` ile F1 0,838; A+B birlikte 0,944. Fark vektörü tek başına bilgi taşıyor ama zararlıyı
  tanımak için A ve B'nin kendisi daha güçlü.
- **Önerilen:** `D`'yi aynı ortamdaki doğal değişime göre ölçeklemek:
  `(B − A) / doğal değişim`. Bunun için tekrarlı koşular gerekir (ADR-0007).

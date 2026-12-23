# ADR-0012: Fark vektörünün (D) alternatif tanımları

**Durum:** Kabul edildi · **Tarih:** 2026-12-23

## Bağlam

v2'de (567 APK) `D = log1p(B) − log1p(A)` tek başına bilgi taşıdı (MCC 0,44) ama A'ya eklenince modeli
iyileştirmedi (A ile A+D farkı 0,002, p=0,94). Olası iki neden: (1) D'nin 500'den fazla sütununun çoğu
sistem çağrısı sayımı ve tekrar gürültüsü taşıyor; (2) kaçınma "kaç kez" değil "yapıldı mı" farkı olarak
görünür (Disarm, Lindorfer ve ark. 2011, davranış kümeleriyle çalışır).

## Karar

Üç alternatif tanım, sütun adına göre ve **sonuca bakılmadan** sabitlendi:

| Ad | Tanım |
|---|---|
| `Dapi` | D'nin yalnızca API ve ağ sütunları (sistem çağrısı sayımları hariç) |
| `Dik` | İkili fark: davranış B'de var A'da yok = +1, A'da var B'de yok = −1, değişmedi = 0 |
| `Dikapi` | İkili fark, yalnızca API ve ağ sütunları |

Hepsi A ile aynı bölmelerde (5 tohum × 5 parça, gruplu) eğitilir; A ile A+varyant karşılaştırmaları
Nadeau–Bengio düzeltmeli eşleştirilmiş testle yapılır (`dfa d-varyantlari`). Hiperparametre ayarı
yapılmadığı için iç içe çapraz doğrulama gerekmez; tanım seçimi veriye bakılarak yapılmadı.

## Sonuçların okunması

6 çift × 3 metrik = 18 test yapılır. Tek bir p < 0,05 şans olabilir; bir varyant ancak birden çok metrikte
ve güven aralığı 0'ı dışlayarak A'yı geçerse "iyileştirdi" denir. Aksi hâlde sonuç, ana bulguyu
(fark vektörü tek ortamlı modele katkı vermiyor) farklı tanımlar altında da doğrulamış olur.

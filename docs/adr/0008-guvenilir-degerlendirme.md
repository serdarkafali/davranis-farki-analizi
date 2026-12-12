# ADR-0008: Tekrarlı gruplu doğrulama, eşleştirilmiş test ve aile dışarıda bırakma

- **Durum:** Kabul edildi
- **Tarih:** 2026-12-12

## Bağlam

v1'de sonuç tek bir 5 katlı bölmeden çıkan F1 ile verildi (A+B + HistGB: 0,944). Üç zayıflık vardı:

1. Tek bölme şansa bağlıdır; "0,944" mü "0,93" mü bilmiyoruz.
2. Sınıflar dengesiz (%70 zararlı). Her şeye "zararlı" diyen model Accuracy'de %70 alır.
3. Ana iddiamız "emülatör farkı (D) A'ya bilgi katıyor" idi, ama A ile A+D hiç istatistiksel
   olarak karşılaştırılmadı. Ayrıca zararlı aileleri gruplanmadığı için model, tanıdık bir
   aileyi yakalıyor olabilir; yeni bir aileyi yakalayıp yakalamadığı bilinmiyor.

## Karar

`dfa/model/evaluation.py` ve `dfa/model/reliability.py` eklendi (`python -m dfa degerlendir`):

- **Metrikler:** v1'dekilere ek olarak MCC, dengeli doğruluk, PR-AUC ve TPR@FPR=%5.
- **Tekrar:** 5 tohum × 5 parça = 25 gruplu bölme (aynı grup asla bölünmez, ADR-0005).
- **Karşılaştırma:** aynı bölmelerde eşleştirilmiş, **Nadeau-Bengio düzeltmeli t-testi**.
  Sıradan t-testi çapraz doğrulamada parçalar örtüştüğü için fazla iddialı çıkar.
- **Güven aralığı:** örnek değil **grup** bazlı bootstrap.
- **Aile dışarıda bırakma:** büyük bir aile tamamen teste çıkarılır, onunla `grup_id` paylaşan
  örnekler eğitimden atılır; yakalama oranı raporlanır.
- **Süre:** her parçanın eğitim ve tahmin süresi kaydedilir (hocanın süre talebi).

## Sonuçlar

- "D işe yarıyor" iddiası ya p-değeriyle desteklenir ya da düzeltilir; dürüst sonuç raporlanır.
- Değerlendirme v1'in ~25 katı hesap yapar; LightGBM ile bile makul sürede biter.
- **Epoch** kavramı ağaç topluluklarında yoktur; bunun yerine ağaç sayısı ve (M1'in sonraki
  adımında) erken durdurma ile öğrenme eğrisi gösterilecek.
- Bu modül yalnızca değerlendirme yapar; veri üretimini değiştirmez (v2 kampanyası: ADR-0007).

# Kontrol karşılaştırması: B katmanları açık (v2) vs kapalı (v2k)

Aynı 78 APK (40 zararlı, 38 iyi huylu), dört koşusu da başarılı olanlar. A ortamı iki kampanyada aynıdır; |A_açık − A_kapalı| doğal tekrar gürültüsüdür.

## 1) A–B farkının büyüklüğü (APK başına ortalama |fark|, log ölçeği)

`oran` = A–B farkı / doğal gürültü (1'e yakınsa fark gürültü düzeyinde). `p_acik_vs_kapali`: eşleştirilmiş Wilcoxon. `auc_*`: farkın büyüklüğü tek başına zararlıyı ne kadar ayırıyor.

| grup   |   n |   d_acik_ort |   d_kapali_ort |   gurultu_A_ort |   oran_acik |   oran_kapali |   p_acik_vs_kapali |   auc_d_acik |   auc_d_kapali |
|:-------|----:|-------------:|---------------:|----------------:|------------:|--------------:|-------------------:|-------------:|---------------:|
| hepsi  |  78 |       0.2714 |         0.2755 |          0.3278 |      0.8279 |        0.8407 |             0.9662 |       0.6671 |         0.6184 |
| sc     |  78 |       0.2905 |         0.2943 |          0.3521 |      0.8252 |        0.8359 |             0.9662 |       0.6645 |         0.6184 |
| api    |  78 |       0.0656 |         0.0591 |          0.0474 |      1.3824 |        1.2457 |             0.2912 |       0.6293 |         0.6056 |
| ag     |  78 |       0.1584 |         0.2011 |          0.2316 |      0.6838 |        0.8684 |             0.4788 |       0.7319 |         0.6217 |

## 2) Sınıflandırma (5 tohum × 5 parça, aynı bölmeler)

| kume   | kampanya   |    mcc |     f1 |   pr_auc |
|:-------|:-----------|-------:|-------:|---------:|
| A      | acik       | 0.4739 | 0.6288 |   0.8051 |
| A      | kapali     | 0.4782 | 0.6624 |   0.856  |
| B      | acik       | 0.4161 | 0.6093 |   0.8269 |
| B      | kapali     | 0.4097 | 0.5862 |   0.7773 |
| D      | acik       | 0.2586 | 0.5432 |   0.7346 |
| D      | kapali     | 0.0745 | 0.4837 |   0.6887 |
| A+D    | acik       | 0.5135 | 0.6692 |   0.8318 |
| A+D    | kapali     | 0.4214 | 0.6263 |   0.8254 |

## 3) Açık − kapalı (Nadeau–Bengio düzeltmeli)

`fark` > 0: katmanlar açıkken daha iyi. A satırı yalnızca gürültü kontrolüdür (A iki kampanyada aynı ortam).

| kume   | metrik   |   kapali |   acik |     fark |   ci95_alt |   ci95_ust |        p |
|:-------|:---------|---------:|-------:|---------:|-----------:|-----------:|---------:|
| A      | mcc      |   0.4782 | 0.4739 |  -0.0043 |    -0.3542 |     0.3456 |   0.98   |
| A      | f1       |   0.6624 | 0.6288 |  -0.0336 |    -0.2753 |     0.208  |   0.7764 |
| A      | pr_auc   |   0.856  | 0.8051 | nan      |   nan      |   nan      | nan      |
| B      | mcc      |   0.4097 | 0.4161 |   0.0064 |    -0.3123 |     0.3252 |   0.967  |
| B      | f1       |   0.5862 | 0.6093 |   0.0231 |    -0.162  |     0.2081 |   0.7992 |
| B      | pr_auc   |   0.7773 | 0.8269 | nan      |   nan      |   nan      | nan      |
| D      | mcc      |   0.0745 | 0.2586 |   0.1841 |    -0.1477 |     0.5159 |   0.2634 |
| D      | f1       |   0.4837 | 0.5432 |   0.0595 |    -0.1123 |     0.2312 |   0.4816 |
| D      | pr_auc   |   0.6887 | 0.7346 | nan      |   nan      |   nan      | nan      |
| A+D    | mcc      |   0.4214 | 0.5135 |   0.0921 |    -0.0858 |     0.2699 |   0.2959 |
| A+D    | f1       |   0.6263 | 0.6692 |   0.0429 |    -0.0878 |     0.1737 |   0.5047 |
| A+D    | pr_auc   |   0.8254 | 0.8318 | nan      |   nan      |   nan      | nan      |

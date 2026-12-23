# Kaçınma analizi (örnek ve özellik başına)

## 1) Özellik başına B − A (tekrar 0, 79 APK)

Eşleştirilmiş Wilcoxon, sınıf başına; `q` = Benjamini–Hochberg düzeltilmiş p. `B_fazla_orani` > 0,5: davranış B'de daha sık/fazla.

Test edilen: 738 (özellik × sınıf). q < 0,05 olan: zararlı 18, iyi huylu 0.

| sinif   | ozellik                            |   n_farkli |   medyan_fark |   ort_fark |   B_fazla_orani |      p |      q |
|:--------|:-----------------------------------|-----------:|--------------:|-----------:|----------------:|-------:|-------:|
| zararli | sc_bi_ioctl_openat                 |         37 |       -0.3023 |    -0.2916 |          0.1707 | 0      | 0.0138 |
| zararli | sc_ppoll                           |         41 |        0.081  |     0.1812 |          0.8293 | 0.0001 | 0.0162 |
| zararli | sc_bi_ppoll_read                   |         41 |        0.1252 |     0.3153 |          0.8049 | 0.0002 | 0.0162 |
| zararli | sc_bi_read_ppoll                   |         41 |        0.2942 |     0.4229 |          0.8049 | 0.0002 | 0.0162 |
| zararli | sc_bi_rt_sigprocmask_mprotect      |         35 |        0.1641 |     0.2454 |          0.6585 | 0.0011 | 0.0403 |
| zararli | sc_close                           |         41 |        0.0625 |     0.2265 |          0.7317 | 0.0011 | 0.0403 |
| zararli | api_Telephony_getNetworkCountryIso |         17 |        0      |    -0.2116 |          0.0732 | 0.0011 | 0.0403 |
| zararli | sc_bi_newfstatat_write             |         36 |        0.3365 |     0.3822 |          0.7073 | 0.0012 | 0.0403 |
| zararli | sc_bi_openat_faccessat             |         20 |        0      |     0.3642 |          0.4146 | 0.0015 | 0.0403 |
| zararli | sc_bi_newfstatat_newfstatat        |         38 |        0.2497 |     0.2643 |          0.6829 | 0.0016 | 0.0403 |
| zararli | sc_bi_getsockopt_socket            |         24 |        0      |     0.3185 |          0.4634 | 0.0017 | 0.0403 |
| zararli | sc_bi_madvise_arch_prctl           |         38 |        0.1149 |     0.2032 |          0.7073 | 0.0017 | 0.0403 |
| zararli | sc_bi_munmap_madvise               |         40 |        0.2177 |     0.2415 |          0.7073 | 0.0017 | 0.0403 |
| zararli | sc_newfstatat                      |         40 |        0.2267 |     0.2052 |          0.7561 | 0.0017 | 0.0403 |
| zararli | sc_arch_prctl                      |         38 |        0.1149 |     0.2017 |          0.7073 | 0.0018 | 0.0403 |

## 2) Çökme asimetrisi (tekrar 0)

'basarili' dışı her durum (eksik: uygulama çöktü/yeniden başladı; basarisiz) çalışmadı sayılır. `p_binom`: A_calisti_B_degil = B_calisti_A_degil hipotezi.

| sinif   |   n |   ikisi_de_calisti |   A_calisti_B_degil |   B_calisti_A_degil |   ikisi_de_calismadi |   p_binom |
|:--------|----:|-------------------:|--------------------:|--------------------:|---------------------:|----------:|
| iyi     |  50 |                 38 |                   1 |                   0 |                   11 |         1 |
| zararli |  50 |                 41 |                   2 |                   3 |                    4 |         1 |

## 3) Örnek başına kaçınma skoru (Disarm)

E = ortamlar arası ortalama Jaccard mesafesi − max(A içi çap, B içi çap). E > 0: ortam farkı, aynı ortamın kendi tekrarları arasındaki en büyük farkı aşıyor.

| sinif   |   n |   E_medyan |   E_gt_0_orani |   E_gt_0_sayisi |   cap_medyan |   arasi_medyan |   p_fisher_zararli_vs_iyi |   auc_E |
|:--------|----:|-----------:|---------------:|----------------:|-------------:|---------------:|--------------------------:|--------:|
| iyi     |  38 |    -0.0273 |         0.0789 |               3 |       0.0911 |         0.0526 |                    0.3145 |  0.5623 |
| zararli |  41 |    -0.017  |         0.1707 |               7 |       0.0835 |         0.0563 |                    0.3145 |  0.5623 |

E > 0 olan zararlılar (aileye göre):

| aile    |   sayi |
|:--------|-------:|
| IRATA   |      2 |
| Joker   |      1 |
| Anubis  |      1 |
| Coper   |      1 |
| Veltrix |      1 |
| Ermac   |      1 |

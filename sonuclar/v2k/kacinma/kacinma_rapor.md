# Kaçınma analizi (örnek ve özellik başına)

## 1) Özellik başına B − A (tekrar 0, 79 APK)

Eşleştirilmiş Wilcoxon, sınıf başına; `q` = Benjamini–Hochberg düzeltilmiş p. `B_fazla_orani` > 0,5: davranış B'de daha sık/fazla.

Test edilen: 767 (özellik × sınıf). q < 0,05 olan: zararlı 220, iyi huylu 5.

| sinif   | ozellik                 |   n_farkli |   medyan_fark |   ort_fark |   B_fazla_orani |      p |      q |
|:--------|:------------------------|-----------:|--------------:|-----------:|----------------:|-------:|-------:|
| iyi     | sc_bi_mprotect_openat   |         38 |        0.3196 |     0.5577 |          0.7632 | 0.0001 | 0.0289 |
| iyi     | sc_bi_openat_read       |         37 |        0.1608 |     0.3065 |          0.7368 | 0.0002 | 0.0326 |
| iyi     | sc_bi_close_mprotect    |         37 |        0.2111 |     0.4733 |          0.7368 | 0.0003 | 0.0359 |
| iyi     | sc_bi_mprotect_mmap     |         34 |        0.1197 |     0.2389 |          0.6053 | 0.0005 | 0.0425 |
| iyi     | sc_bi_getpriority_prctl |         28 |       -0.1335 |    -0.1469 |          0.1316 | 0.0006 | 0.0425 |
| zararli | sc_mprotect             |         41 |        0.1156 |     0.3265 |          0.9024 | 0      | 0      |
| zararli | sc_madvise              |         41 |        0.1708 |     0.3288 |          0.8537 | 0      | 0      |
| zararli | sc_bi_madvise_madvise   |         41 |        0.1784 |     0.3285 |          0.8049 | 0      | 0      |
| zararli | sc_bi_openat_read       |         41 |        0.2439 |     0.4116 |          0.8537 | 0      | 0.0001 |
| zararli | sc_ppoll                |         41 |        0.0214 |     0.221  |          0.8537 | 0      | 0.0001 |
| zararli | sc_bi_mprotect_mmap     |         41 |        0.2177 |     0.4335 |          0.7561 | 0      | 0.0002 |
| zararli | sc_bi_ppoll_write       |         41 |        0.0538 |     0.4304 |          0.7805 | 0      | 0.0004 |
| zararli | sc_bi_read_ioctl        |         37 |        0.1693 |     0.6877 |          0.7561 | 0      | 0.0004 |
| zararli | sc_bi_munmap_mprotect   |         39 |        0.2651 |     0.5283 |          0.8049 | 0      | 0.0004 |
| zararli | sc_bi_ppoll_read        |         41 |        0.032  |     0.3645 |          0.7805 | 0      | 0.0004 |
| zararli | sc_bi_write_read        |         40 |        0.0948 |     0.902  |          0.7561 | 0      | 0.0007 |
| zararli | sc_getrandom            |         30 |        0.0807 |     0.7773 |          0.6341 | 0      | 0.0007 |
| zararli | sc_bi_mprotect_openat   |         38 |        0.3345 |     0.7182 |          0.7561 | 0      | 0.0008 |
| zararli | sc_write                |         40 |        0.0983 |     0.6315 |          0.8537 | 0      | 0.0008 |
| zararli | sc_bi_ioctl_fcntl       |         39 |        0.1011 |     0.622  |          0.7805 | 0      | 0.0008 |

## 2) Çökme asimetrisi (tekrar 0)

'basarili' dışı her durum (eksik: uygulama çöktü/yeniden başladı; basarisiz) çalışmadı sayılır. `p_binom`: A_calisti_B_degil = B_calisti_A_degil hipotezi.

| sinif   |   n |   ikisi_de_calisti |   A_calisti_B_degil |   B_calisti_A_degil |   ikisi_de_calismadi |   p_binom |
|:--------|----:|-------------------:|--------------------:|--------------------:|---------------------:|----------:|
| iyi     |  50 |                 38 |                   0 |                   0 |                   12 |     1     |
| zararli |  50 |                 41 |                   3 |                   1 |                    5 |     0.625 |

## 3) Örnek başına kaçınma skoru

_Tekrarlı koşu yok (her APK her ortamda en az 2 kez gerekir). `TEKRAR_SAYISI=3` ile yeni kampanya._

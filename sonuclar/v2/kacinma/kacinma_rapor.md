# Kaçınma analizi (örnek ve özellik başına)

## 1) Özellik başına B − A (tekrar 0, 567 APK)

Eşleştirilmiş Wilcoxon, sınıf başına; `q` = Benjamini–Hochberg düzeltilmiş p. `B_fazla_orani` > 0,5: davranış B'de daha sık/fazla.

Test edilen: 873 (özellik × sınıf). q < 0,05 olan: zararlı 133, iyi huylu 95.

| sinif   | ozellik                            |   n_farkli |   medyan_fark |   ort_fark |   B_fazla_orani |   p |   q |
|:--------|:-----------------------------------|-----------:|--------------:|-----------:|----------------:|----:|----:|
| iyi     | sc_bi_openat_read                  |        294 |       -0.173  |    -0.2604 |          0.2207 |   0 |   0 |
| iyi     | sc_bi_close_mprotect               |        290 |       -0.2179 |    -0.3537 |          0.2074 |   0 |   0 |
| iyi     | sc_bi_mprotect_openat              |        293 |       -0.239  |    -0.4098 |          0.2107 |   0 |   0 |
| iyi     | sc_bi_munmap_mprotect              |        291 |       -0.1586 |    -0.25   |          0.2341 |   0 |   0 |
| iyi     | sc_bi_mprotect_mmap                |        289 |       -0.1508 |    -0.215  |          0.2274 |   0 |   0 |
| iyi     | sc_bi_restart_syscall_openat       |        193 |       -0.4055 |    -0.2707 |          0.0635 |   0 |   0 |
| iyi     | sc_bi_ioctl_openat                 |        242 |       -0.1335 |    -0.1691 |          0.1973 |   0 |   0 |
| iyi     | sc_bi_read_close                   |        299 |       -0.1178 |    -0.1971 |          0.2575 |   0 |   0 |
| iyi     | sc_mprotect                        |        299 |       -0.0444 |    -0.0805 |          0.2876 |   0 |   0 |
| iyi     | sc_bi_mmap_munmap                  |        290 |       -0.078  |    -0.1378 |          0.2943 |   0 |   0 |
| iyi     | sc_bi_fstat_read                   |        288 |       -0.1206 |    -0.3394 |          0.2575 |   0 |   0 |
| iyi     | sc_bi_close_openat                 |        290 |       -0.0935 |    -0.1884 |          0.2776 |   0 |   0 |
| iyi     | sc_openat                          |        297 |       -0.0581 |    -0.1116 |          0.2809 |   0 |   0 |
| iyi     | sc_sendmsg                         |        285 |       -0.0233 |    -0.032  |          0.3043 |   0 |   0 |
| iyi     | sc_bi_mprotect_mprotect            |        294 |       -0.0271 |    -0.0531 |          0.3311 |   0 |   0 |
| zararli | sc_bi_close_mprotect               |        256 |       -0.2293 |    -0.3751 |          0.1791 |   0 |   0 |
| zararli | sc_bi_mprotect_openat              |        256 |       -0.2347 |    -0.4037 |          0.1866 |   0 |   0 |
| zararli | sc_accept4                         |        108 |        0      |    -0.2793 |          0      |   0 |   0 |
| zararli | sc_bi_munmap_mprotect              |        263 |       -0.2269 |    -0.3116 |          0.1978 |   0 |   0 |
| zararli | sc_listen                          |        108 |        0      |    -0.2653 |          0      |   0 |   0 |
| zararli | sc_bind                            |        106 |        0      |    -0.2616 |          0      |   0 |   0 |
| zararli | sc_bi_mprotect_mmap                |        257 |       -0.1675 |    -0.2498 |          0.2313 |   0 |   0 |
| zararli | sc_hata_recvmsg_EAGAIN             |        106 |        0      |    -0.5111 |          0      |   0 |   0 |
| zararli | sc_bi_mmap_munmap                  |        255 |       -0.1344 |    -0.2085 |          0.2313 |   0 |   0 |
| zararli | sc_hata_accept4_EAGAIN             |         74 |        0      |    -0.1914 |          0      |   0 |   0 |
| zararli | sc_bi_openat_read                  |        262 |       -0.1433 |    -0.2199 |          0.2351 |   0 |   0 |
| zararli | sc_bi_restart_syscall_openat       |        163 |       -0.4055 |    -0.2917 |          0.056  |   0 |   0 |
| zararli | sc_bi_ioctl_openat                 |        221 |       -0.1823 |    -0.2338 |          0.1903 |   0 |   0 |
| zararli | api_Telephony_getNetworkCountryIso |        107 |        0      |    -0.2446 |          0.0224 |   0 |   0 |
| zararli | sc_bi_rt_sigprocmask_ioctl         |        227 |        0.1335 |     0.1884 |          0.6306 |   0 |   0 |

## 2) Çökme asimetrisi (tekrar 0)

'basarili' dışı her durum (eksik: uygulama çöktü/yeniden başladı; basarisiz) çalışmadı sayılır. `p_binom`: A_calisti_B_degil = B_calisti_A_degil hipotezi.

| sinif   |   n |   ikisi_de_calisti |   A_calisti_B_degil |   B_calisti_A_degil |   ikisi_de_calismadi |   p_binom |
|:--------|----:|-------------------:|--------------------:|--------------------:|---------------------:|----------:|
| iyi     | 338 |                299 |                   7 |                   6 |                   26 |    1      |
| zararli | 335 |                268 |                   7 |                   5 |                   55 |    0.7744 |

## 3) Örnek başına kaçınma skoru

_Tekrarlı koşu yok (her APK her ortamda en az 2 kez gerekir). `TEKRAR_SAYISI=3` ile yeni kampanya._

# Deney sonuçları

APK: 240 (zararlı 180, iyi huylu 60), grup sayısı: 120, özellik/ortam: 15

## 1) Özellik kümesi × algoritma (ikili: zararlı / iyi huylu)

| kume   | model        |   accuracy |   precision |   recall |     f1 |   roc_auc |   TN |   FP |   FN |   TP |
|:-------|:-------------|-----------:|------------:|---------:|-------:|----------:|-----:|-----:|-----:|-----:|
| A      | LightGBM     |     0.7708 |      0.7907 |   0.9444 | 0.8608 |    0.8526 |   15 |   45 |   10 |  170 |
| A      | RandomForest |     0.7792 |      0.8432 |   0.8667 | 0.8548 |    0.884  |   31 |   29 |   24 |  156 |
| A+B    | RandomForest |     0.9625 |      1      |   0.95   | 0.9744 |    0.9823 |   60 |    0 |    9 |  171 |
| A+B    | LightGBM     |     0.9167 |      0.9348 |   0.9556 | 0.9451 |    0.9701 |   48 |   12 |    8 |  172 |
| A+D    | RandomForest |     0.9292 |      0.988  |   0.9167 | 0.951  |    0.9758 |   58 |    2 |   15 |  165 |
| A+D    | LightGBM     |     0.8958 |      0.9379 |   0.9222 | 0.93   |    0.9645 |   49 |   11 |   14 |  166 |
| B      | RandomForest |     0.875  |      0.9412 |   0.8889 | 0.9143 |    0.9454 |   50 |   10 |   20 |  160 |
| B      | LightGBM     |     0.8292 |      0.839  |   0.9556 | 0.8935 |    0.9399 |   27 |   33 |    8 |  172 |
| D      | RandomForest |     0.9333 |      0.9713 |   0.9389 | 0.9548 |    0.9742 |   55 |    5 |   11 |  169 |
| D      | LightGBM     |     0.8583 |      0.865  |   0.9611 | 0.9105 |    0.9491 |   33 |   27 |    7 |  173 |

**En iyi:** A+B + RandomForest (F1=0.9744)

## 2) Eşik ayarı ve fark kalibrasyonunun etkisi (A+D)

| esik_ayari   | fark_kalibrasyonu   |   accuracy |   precision |   recall |     f1 |   roc_auc |
|:-------------|:--------------------|-----------:|------------:|---------:|-------:|----------:|
| False        | False               |     0.9292 |      0.9605 |   0.9444 | 0.9524 |    0.9758 |
| False        | True                |     0.9292 |      0.9605 |   0.9444 | 0.9524 |    0.9758 |
| True         | False               |     0.9292 |      0.988  |   0.9167 | 0.951  |    0.9758 |
| True         | True                |     0.9292 |      0.988  |   0.9167 | 0.951  |    0.9758 |

## 3) Ablation (sc=sistem çağrısı, api=Frida API+kontrol, ag=ağ)

| cikarilan_grup   | kume   |   accuracy |   precision |   recall |     f1 |   roc_auc |
|:-----------------|:-------|-----------:|------------:|---------:|-------:|----------:|
| (hiçbiri)        | A      |     0.7792 |      0.8432 |   0.8667 | 0.8548 |    0.884  |
| (hiçbiri)        | A+D    |     0.9292 |      0.988  |   0.9167 | 0.951  |    0.9758 |
| sc               | A      |     0.8417 |      0.8622 |   0.9389 | 0.8989 |    0.9274 |
| sc               | A+D    |     0.9542 |      1      |   0.9389 | 0.9685 |    0.9708 |
| api              | A      |     0.7417 |      0.7521 |   0.9778 | 0.8502 |    0.6071 |
| api              | A+D    |     0.7417 |      0.7479 |   0.9889 | 0.8517 |    0.5931 |
| ag               | A      |     0.7458 |      0.7874 |   0.9056 | 0.8424 |    0.857  |
| ag               | A+D    |     0.9417 |      0.977  |   0.9444 | 0.9605 |    0.975  |
| sadece sc        | D      |     0.7458 |      0.749  |   0.9944 | 0.8544 |    0.5581 |
| sadece api       | D      |     0.95   |      1      |   0.9333 | 0.9655 |    0.9678 |
| sadece ag        | D      |     0.7417 |      0.7479 |   0.9889 | 0.8517 |    0.571  |

## 4) 6 sınıflı sınıflandırma (A+D)

{"accuracy": 0.4318, "precision_macro": 0.3626, "recall_macro": 0.325, "f1_macro": 0.3047}

| sinif     |     f1 |   ornek |
|:----------|-------:|--------:|
| iyi huylu | 0.7792 |      60 |
| Cerberus  | 0.1558 |      40 |
| Hydra     | 0.321  |      40 |
| Joker     | 0.325  |      40 |
| Coper     | 0.16   |      20 |
| SpyNote   | 0.087  |      20 |

## 5) Ortam dedektörü (sadece iyi huylular: A mı B mi?)

Doğruluk: **1.000** (0.5 = iki ortam ayırt edilemiyor). Ortamı en çok ele veren özellikler:

|                              |   onem |
|:-----------------------------|-------:|
| sc_toplam                    | 0.4035 |
| sc_ioctl                     | 0.3893 |
| ag_pcap_bayt                 | 0.0365 |
| sc_bi_read_read              | 0.0282 |
| sc_read                      | 0.0268 |
| ag_pcap_paket                | 0.0254 |
| sc_openat                    | 0.0248 |
| sc_bi_openat_read            | 0.0234 |
| sc_hata_openat_ENOENT        | 0.0203 |
| ag_dns_sayi                  | 0.0109 |
| ag_connect_sayi              | 0.0108 |
| kontrol_SystemProperties_get | 0      |
| api_Telephony_getDeviceId    | 0      |
| api_SMS_gonder               | 0      |
| kontrol_toplam               | 0      |

## 6) Saklanma analizi (iyi huylu %95 dilimine göre)

İyi huylularda şüpheli oranı tanım gereği ~%5 olmalı; zararlı aileler bunun belirgin üstündeyse saklanma işareti.

| aile     |   n |   ort_skor |   supheli_orani |   ortam_kontrolu_orani |   ort_sadece_B |
|:---------|----:|-----------:|----------------:|-----------------------:|---------------:|
| benign   |  60 |       0.15 |           0.15  |                   0    |          0.217 |
| Hydra    |  40 |       2.55 |           0.975 |                   0.8  |          1.025 |
| Cerberus |  40 |       2.5  |           0.95  |                   0.75 |          1.075 |
| Joker    |  40 |       2.6  |           0.95  |                   0.8  |          1.1   |
| Alien    |  20 |       2.55 |           0.95  |                   0.85 |          1.1   |
| Coper    |  20 |       2.05 |           0.8   |                   0.55 |          0.95  |
| SpyNote  |  20 |       2.55 |           1     |                   0.7  |          1.1   |

## 7) Ağ özelliklerinin doğrulanması

İyi huylularda `fark_sifir_orani` yüksek ve `ort_mutlak_fark` düşükse ağ vektörleri ortamdan bağımsız, güvenilir.

| ozellik         | grup    |   ort_mutlak_fark |   fark_sifir_orani |   A_ort |   B_ort |
|:----------------|:--------|------------------:|-------------------:|--------:|--------:|
| ag_connect_sayi | iyi     |            0.5319 |              0.117 |   1.168 |   1.263 |
| ag_connect_sayi | zararli |            0.4934 |              0.15  |   1.321 |   1.245 |
| ag_dns_sayi     | iyi     |            0.5901 |              0.2   |   1.043 |   0.906 |
| ag_dns_sayi     | zararli |            0.5243 |              0.128 |   1.352 |   1.253 |
| ag_pcap_bayt    | iyi     |            0.0073 |              0     |  10.31  |  10.308 |
| ag_pcap_bayt    | zararli |            0.006  |              0     |  10.308 |  10.309 |
| ag_pcap_paket   | iyi     |            0.0628 |              0     |   5.715 |   5.711 |
| ag_pcap_paket   | zararli |            0.062  |              0.017 |   5.708 |   5.709 |

## 8) Kaynak kullanımı (emülatör süreci, host tarafı)

| ortam   |   kosu |   cpu_ort |   ram_maks_mb |   sure_sn |
|:--------|-------:|----------:|--------------:|----------:|
| A       |    240 |       120 |          2500 |       181 |
| B       |    240 |       120 |          2500 |       181 |

## 9) SHAP (en etkili 20 özellik)

İlk 20 içinde fark (D__) özelliklerinin payı: **0.0%**

|                                 |   ort_mutlak_shap |
|:--------------------------------|------------------:|
| A__kontrol_toplam               |            0.0736 |
| A__api_Telephony_getDeviceId    |            0.0708 |
| A__kontrol_SystemProperties_get |            0.0703 |
| B__api_Telephony_getDeviceId    |            0.0677 |
| B__kontrol_SystemProperties_get |            0.0667 |
| B__kontrol_toplam               |            0.0659 |
| B__api_SMS_gonder               |            0.0567 |
| B__ag_dns_sayi                  |            0.0174 |
| B__sc_bi_read_read              |            0.0165 |
| B__sc_ioctl                     |            0.0122 |
| B__sc_bi_openat_read            |            0.0091 |
| A__ag_pcap_bayt                 |            0.0091 |
| B__sc_openat                    |            0.0089 |
| A__ag_dns_sayi                  |            0.0081 |
| A__sc_hata_openat_ENOENT        |            0.0068 |
| B__sc_toplam                    |            0.0065 |
| A__sc_openat                    |            0.0052 |
| A__sc_bi_read_read              |            0.0049 |
| B__ag_pcap_bayt                 |            0.0047 |
| A__sc_toplam                    |            0.0043 |

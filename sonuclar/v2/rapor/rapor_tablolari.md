# Rapor tabloları · kampanya: v2

## 1) Veri seti

### Sınıf × kaynak

| kaynak        |   iyi |   zararli |
|:--------------|------:|----------:|
| apkpure       |    38 |         0 |
| fdroid        |   300 |         0 |
| malwarebazaar |     0 |       338 |

### Paket adı tekilliği

|                   |   sayi |
|:------------------|-------:|
| apk               |    676 |
| paket_adi_okunan  |    676 |
| tekil_paket       |    676 |
| tekrar_eden_paket |      0 |
| tekil_sha256      |    676 |

### SDK sürümleri (0 = okunamadı, hariç)

| sinif   | alan       |   n |   en_dusuk |   medyan |   en_yuksek |
|:--------|:-----------|----:|-----------:|---------:|------------:|
| iyi     | min_sdk    | 338 |          9 |     24   |          30 |
| iyi     | target_sdk | 338 |         23 |     36   |          37 |
| zararli | min_sdk    | 338 |         10 |     21   |          29 |
| zararli | target_sdk | 338 |         18 |     29.5 |          36 |

### Aile × aşama (veri hunisi)

| aile       |   downloaded |   compatible |   queued |   ran_both |   in_model |   kept_pct |
|:-----------|-------------:|-------------:|---------:|-----------:|-----------:|-----------:|
| benign     |          338 |          338 |      338 |        299 |        299 |       88.5 |
| Joker      |           30 |           30 |       30 |         17 |         17 |       56.7 |
| Alien      |           30 |           30 |       30 |         30 |         30 |      100   |
| Hydra      |           30 |           30 |       30 |         30 |         30 |      100   |
| Cerberus   |           30 |           30 |       30 |         14 |         14 |       46.7 |
| Coper      |           30 |           30 |       30 |         29 |         29 |       96.7 |
| SpyNote    |           30 |           30 |       30 |         25 |         25 |       83.3 |
| IRATA      |           27 |           27 |       27 |         15 |         15 |       55.6 |
| BankBot    |           16 |           16 |       16 |         15 |         15 |       93.8 |
| Hook       |           15 |           15 |       15 |         15 |         15 |      100   |
| Anubis     |           14 |           14 |       14 |          8 |          8 |       57.1 |
| Ermac      |           13 |           13 |       13 |         12 |         12 |       92.3 |
| SharkBot   |           11 |           11 |       11 |          8 |          8 |       72.7 |
| FluBot     |           10 |           10 |       10 |         10 |         10 |      100   |
| TeaBot     |            7 |            7 |        7 |          5 |          5 |       71.4 |
| Triada     |            6 |            6 |        6 |          5 |          5 |       83.3 |
| Veltrix    |            6 |            6 |        6 |          6 |          6 |      100   |
| BRATA      |            5 |            5 |        5 |          5 |          5 |      100   |
| Octo       |            4 |            4 |        4 |          4 |          4 |      100   |
| Vultur     |            3 |            3 |        3 |          2 |          2 |       66.7 |
| GodFather  |            3 |            3 |        3 |          2 |          2 |       66.7 |
| ShadowSVM1 |            3 |            3 |        3 |          0 |          0 |        0   |
| AhMyth     |            3 |            3 |        3 |          3 |          3 |      100   |
| Crocodilus |            3 |            3 |        3 |          1 |          1 |       33.3 |
| SpyMax     |            2 |            2 |        2 |          2 |          2 |      100   |
| AndroRAT   |            2 |            2 |        2 |          2 |          2 |      100   |
| Ajina      |            2 |            2 |        2 |          2 |          2 |      100   |
| AetherC2   |            2 |            2 |        2 |          0 |          0 |        0   |
| CoralCobra |            1 |            1 |        1 |          1 |          1 |      100   |

## 2) Koşu durumu

### APK durumu

| durum     |   iyi |   zararli |
|:----------|------:|----------:|
| basarisiz |     5 |        29 |
| bekliyor  |     0 |         3 |
| tamam     |   333 |       306 |
| toplam    |   338 |       338 |

### Koşular: ortam × tekrar × durum

`basarili`: iki ortamda da tam süre izlendi · `eksik`: uygulama çöktü/yeniden başladı (modele girmez) · `basarisiz`: kurulamadı ya da ortam hatası.

|           |   basarili |   basarisiz |   eksik |
|:----------|-----------:|------------:|--------:|
| ('A', 0)  |        581 |          34 |      58 |
| ('A', 98) |          1 |           0 |       0 |
| ('B', 0)  |        578 |          32 |      63 |
| ('B', 98) |          1 |           0 |       0 |

## 3) Ortam ve kaynak kullanımı

### Ana bilgisayar

|                    | deger                                               |
|:-------------------|:----------------------------------------------------|
| isletim_sistemi    | Windows 10 (10.0.19045)                             |
| islemci            | Intel64 Family 6 Model 154 Stepping 3, GenuineIntel |
| mantiksal_cekirdek | 20                                                  |
| ram_gb             | 31.8                                                |

### Emülatör yapılandırması

|                     | deger                                                                    |
|:--------------------|:-------------------------------------------------------------------------|
| android             | Android 11 (API 30), Google APIs imajı                                   |
| abi                 | x86_64 (ARM uygulamaları ARM çeviri katmanıyla çalışır)                  |
| gpu_modu            | swiftshader_indirect (yazılımsal GPU; ana bilgisayar GPU'su kullanılmaz) |
| hizlandirma         | Windows Hypervisor Platform (WHPX)                                       |
| emulator_ram_mb     | 3072                                                                     |
| emulator_cekirdek   | 2                                                                        |
| es_zamanli_emulator | 2 çift = 4 emülatör (her çiftte bir A, bir B)                            |
| analiz_suresi_sn    | 180                                                                      |
| tekrar_sayisi       | 1                                                                        |
| b_katmanlari        | cpu+gpu+kimlik+kullanici+sensor+uygulama                                 |
| gercekci_ag         | hayır                                                                    |
| tetikleme           | hayır                                                                    |

### Koşu başına kaynak kullanımı (başarısızlar hariç)

| ortam   |   kosu |   sure_ort_sn |   sure_medyan_sn |   cpu_ort_yuzde |   ram_tepe_ort_mb |   ram_tepe_maks_mb |
|:--------|-------:|--------------:|-----------------:|----------------:|------------------:|-------------------:|
| A       |    640 |         180.1 |              180 |           202.3 |            4920.2 |             5968.1 |
| B       |    642 |         180.1 |              180 |           205.4 |            4666.5 |             6311.5 |

## 4) Eğitim eğrileri ve süreler (A+D, tek gruplu bölme)

![](egitim_egrileri.png)

Ağaç modellerinde epoch yoktur; LightGBM'de her iterasyon bir ağaç ekler. Sabit bir sayı yerine test kaybının en düşük olduğu iterasyon raporlanmıştır.

| model        |   egitim_apk |   test_apk |   agac_iterasyon |   en_dusuk_test_kaybi_iterasyonu |   en_dusuk_test_kaybi |   test_f1_400 |   egitim_sn |   test_tahmin_ms |   apk_basina_ms |
|:-------------|-------------:|-----------:|-----------------:|---------------------------------:|----------------------:|--------------:|------------:|-----------------:|----------------:|
| LightGBM     |          496 |         71 |              400 |                              119 |                0.2858 |        0.7179 |        0.72 |              4.3 |            0.06 |
| RandomForest |          496 |         71 |              400 |                               10 |              nan      |        0.7273 |        0.49 |             27.9 |            0.39 |

## 5) Sensör ve konum gerçekçiliği (B)

Literatürde emülatörün en bilinen izi sabit konum ve hareketsiz sensörlerdir. B ortamında her APK için SHA-256'dan türetilen tohumla tekrarlanabilir bir "cepte yürüyen kullanıcı" senaryosu üretilir ve emülatör konsoluna gerçek zamanlı gönderilir (GPS saniyede bir, sensörler saniyede 5 kez). Sensör adları gerçek yonga adlarıdır (ör. LSM6DSO). A ortamında konum ve sensörler sabittir.

![](sensor_senaryosu.png)


## 6) SHAP

![](shap_ozet.png)

**SHAP grafiği nasıl okunur?**
- Her satır bir özellik; yukarıdan aşağı önem sırası (ortalama mutlak SHAP değeri).
- Her nokta bir APK. Yatay eksen o özelliğin o APK'nın kararına katkısı: sağa (+) "zararlı" yönüne,
  sola (−) "iyi huylu" yönüne iter.
- Renk özelliğin değeri: kırmızı yüksek, mavi düşük. Ör. kırmızı noktalar sağdaysa "bu davranış ne kadar
  çoksa o kadar zararlı" demektir.
- **Ortada (0 çizgisinde) toplanma:** o APK'larda bu özellik karara neredeyse hiç katkı vermiyor (çoğu zaman
  davranış hiç görülmemiştir, değer 0'dır). Noktaların ortada yığılıp yalnızca bir kısmının iki yana
  dağılması, özelliğin az sayıda APK için belirleyici olduğunu gösterir.
- `A__` tek ortam (A) davranışı, `D__` A ile B arasındaki fark (log1p(B) − log1p(A)) özelliğidir.

## 9) SHAP (en etkili 20 özellik)

İlk 20 içinde fark (D__) özelliklerinin payı: **6.6%**

|                                |   ort_mutlak_shap |
|:-------------------------------|------------------:|
| A__sc_bi_rt_sigprocmask_write  |            1.5671 |
| A__api_Bildirim_goster         |            1.5518 |
| A__api_Settings_ANDROID_ID     |            1.0053 |
| A__sc_bi_read_ppoll            |            0.6622 |
| A__sc_bi_munmap_writev         |            0.623  |
| A__sc_bi_close_dup             |            0.5194 |
| A__sc_bi_setpriority_mprotect  |            0.4139 |
| A__sc_bi_fstat_fcntl           |            0.4039 |
| D__api_Settings_ANDROID_ID     |            0.3884 |
| A__sc_bi_ioctl_mprotect        |            0.3868 |
| A__kontrol_toplam              |            0.3506 |
| A__sc_bi_fchmodat_newfstatat   |            0.3505 |
| A__sc_bi_mmap_munmap           |            0.3375 |
| A__sc_hata_connect_EINPROGRESS |            0.3329 |
| D__sc_bi_getsockopt_getsockopt |            0.3071 |
| A__sc_bi_dup_close             |            0.2849 |
| A__sc_flock                    |            0.2696 |
| A__sc_bi_read_recvfrom         |            0.2666 |
| A__sc_bi_newfstatat_write      |            0.2641 |
| A__sc_bi_close_fchmodat        |            0.2402 |

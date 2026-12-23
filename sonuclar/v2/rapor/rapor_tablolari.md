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

|          |   basarili |   basarisiz |   eksik |
|:---------|-----------:|------------:|--------:|
| ('A', 0) |        581 |          34 |      58 |
| ('B', 0) |        578 |          32 |      63 |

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

`sure`: bir ortamın izleme süresi (hedef 180 sn). `cpu_ort_yuzde`: emülatör sürecinin ortalama CPU kullanımı, bir çekirdeğin yüzdesi olarak (200 ≈ 2 çekirdek tam dolu; emülatöre 2 çekirdek verildi). `ram_tepe`: emülatör sürecinin en yüksek belleği (misafir Android'e ayrılan 3 GB dahil).

| ortam   |   kosu |   sure_ort_sn |   sure_medyan_sn |   cpu_ort_yuzde |   ram_tepe_ort_mb |   ram_tepe_maks_mb |
|:--------|-------:|--------------:|-----------------:|----------------:|------------------:|-------------------:|
| A       |    639 |         180.1 |              180 |           201.9 |            4918.9 |             5968.1 |
| B       |    641 |         180.1 |              180 |           204.9 |            4663.9 |             5791.2 |

### APK başına toplam süre (kurulum + A ve B eş zamanlı + kayıt, bir çiftte)

|   olcum |   ortalama_sn |   medyan_sn |
|--------:|--------------:|------------:|
|     654 |         299.2 |       266.2 |

## 4) Eğitim eğrileri ve süreler (A+D, tek gruplu bölme)

![](egitim_egrileri.png)

Ağaç modellerinde epoch yoktur; LightGBM'de her iterasyon bir ağaç ekler. Sabit bir sayı yerine test kaybının en düşük olduğu iterasyon raporlanmıştır.

| model        |   egitim_apk |   test_apk |   agac_iterasyon |   en_dusuk_test_kaybi_iterasyonu |   en_dusuk_test_kaybi |   test_f1_400 |   egitim_sn |   test_tahmin_ms |   apk_basina_ms |
|:-------------|-------------:|-----------:|-----------------:|---------------------------------:|----------------------:|--------------:|------------:|-----------------:|----------------:|
| LightGBM     |          496 |         71 |              400 |                              119 |                0.2858 |        0.7179 |        0.75 |              4.2 |            0.06 |
| RandomForest |          496 |         71 |              400 |                               10 |              nan      |        0.7273 |        0.49 |             29.7 |            0.42 |

Soldaki grafikte test kaybı bir noktadan sonra yükselir: model eğitim verisini ezberlemeye başlar (aşırı öğrenme). Bu yüzden sabit 400 iterasyon ile erken durdurma ayrıca karşılaştırıldı (bölüm 6). Tek bölmedeki test F1'i, 71 APK'lık tek bir test parçasına dayandığı için 5×5 çapraz doğrulama ortalamasından (bölüm 5) sapabilir. RandomForest'ta eğitim F1'inin 1'e yakın olması bu yöntemde beklenen bir durumdur (her ağaç eğitim verisini tam öğrenir); genelleme test eğrisiyle okunur.


## 5) Standart model grafikleri (sızıntısız tahminler, gruplu 5 parça)

Her APK yalnızca test parçasındayken aldığı tahminle çizilir.

| kume   |   roc_auc |   pr_auc |     f1 |
|:-------|----------:|---------:|-------:|
| A      |    0.9635 |   0.9694 | 0.9112 |
| B      |    0.963  |   0.9682 | 0.8817 |
| A+D    |    0.9666 |   0.9698 | 0.8848 |

![](roc_pr.png)

- **ROC eğrisi:** eşik değiştikçe yakalama oranı (zararlıların ne kadarı bulundu) ve yanlış alarm oranı. Sol üst köşeye ne kadar yakınsa o kadar iyi; köşegen şans düzeyidir.
- **PR eğrisi:** bulunan zararlıların ne kadarının gerçekten zararlı olduğu (kesinlik) ve ne kadarının bulunduğu (duyarlılık). Yatay noktalı çizgi şans düzeyidir.

![](karisiklik.png)

- **Karışıklık matrisi:** sol üst doğru iyi huylu, sağ alt doğru zararlı; sağ üst yanlış alarm, sol alt kaçırılan zararlı.

![](kalibrasyon.png)

- **Kalibrasyon:** model "%80 zararlı" dediğinde gerçekten yaklaşık %80'i zararlı mı? Noktalı köşegene yakınlık iyi kalibrasyon demektir.


### Öğrenme eğrisi (eğitim verisi büyüdükçe)

![](ogrenme_egrisi.png)

|   oran |   egitim_apk |   egitim_f1 |   egitim_std |   test_f1 |   test_std |
|-------:|-------------:|------------:|-------------:|----------:|-----------:|
|    0.1 |         39.8 |      0.3409 |       0.4147 |    0.4225 |     0.3907 |
|    0.2 |         71.6 |      1      |       0      |    0.6119 |     0.1769 |
|    0.4 |        190   |      1      |       0      |    0.7375 |     0.1742 |
|    0.6 |        285.6 |      1      |       0      |    0.8015 |     0.1396 |
|    0.8 |        380   |      1      |       0      |    0.8266 |     0.1097 |
|    1   |        453.6 |      1      |       0      |    0.8399 |     0.1032 |

Test eğrisi hâlâ yükseliyorsa daha fazla veri modeli iyileştirir; eğitim ile test arasındaki boşluk aşırı öğrenmenin büyüklüğünü gösterir.


## 6) Erken durdurma (A+D, 5 tohum × 5 parça, aynı bölmeler)

Erken durdurma: her eğitim parçasının %15'i iç doğrulama olarak ayrılır; doğrulama kaybı 30 iterasyon iyileşmezse eğitim durur. Test verisi iterasyon seçimine karışmaz.

| metrik   |   sabit_400 |   erken_durdurma |    fark |   ci95_alt |   ci95_ust |      p |
|:---------|------------:|-----------------:|--------:|-----------:|-----------:|-------:|
| f1       |      0.83   |           0.8176 | -0.0123 |    -0.0529 |     0.0282 | 0.5359 |
| mcc      |      0.7317 |           0.7133 | -0.0184 |    -0.0759 |     0.0391 | 0.5151 |
| pr_auc   |      0.9405 |           0.9247 | -0.0157 |    -0.0497 |     0.0182 | 0.3479 |
| roc_auc  |      0.9607 |           0.9521 | -0.0086 |    -0.0202 |     0.003  | 0.1399 |

Seçilen iterasyon sayısı (25 parça):

|   parca |   min |   medyan |   maks |   ort_egitim_sn_sabit |   ort_egitim_sn_erken |
|--------:|------:|---------:|-------:|----------------------:|----------------------:|
|      25 |    57 |      115 |    261 |                 0.961 |                 0.295 |

## 7) Sensör ve konum gerçekçiliği (B)

Literatürde emülatörün en bilinen izi sabit konum ve hareketsiz sensörlerdir. B ortamında her APK için SHA-256'dan türetilen tohumla tekrarlanabilir bir "cepte yürüyen kullanıcı" senaryosu üretilir ve emülatör konsoluna gerçek zamanlı gönderilir (GPS saniyede bir, sensörler saniyede 5 kez). Sensör adları gerçek yonga adlarıdır (ör. LSM6DSO). A ortamında konum ve sensörler sabittir.

![](sensor_senaryosu.png)


## 8) SHAP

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

### SHAP önem tablosu (en etkili 20 özellik)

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

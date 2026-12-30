# Veri akış hunisi

Aşamalar sırayla bir öncekinin alt kümesidir. **Grup sayısı APK sayısı değildir**: modeldeki 895 APK, 395 gruba bölünür (ADR-0005).

## 1) Etikete göre

| etiket   |   downloaded |   compatible |   queued |   ran_both |   in_model |
|:---------|-------------:|-------------:|---------:|-----------:|-----------:|
| iyi      |          300 |          300 |      300 |        270 |        270 |
| zararli  |          876 |          853 |      853 |        625 |        625 |

## 2) Modele girmeyenlerin nedenleri

|                               |   iyi |   zararli |   total |
|:------------------------------|------:|----------:|--------:|
| Modelde                       |   270 |       625 |     895 |
| Başarısız (en az bir ortamda) |    11 |       114 |     125 |
| Eksik (en az bir ortamda)     |    12 |        79 |      91 |
| Yalnızca tek ortamda başarılı |     6 |        31 |      37 |
| Uyumsuz, kuyruğa alınmadı     |     0 |        23 |      23 |
| Henüz çalıştırılmadı          |     1 |         4 |       5 |

## 3) Aile × aşama

| aile       |   downloaded |   compatible |   queued |   ran_both |   in_model |   kept_pct |
|:-----------|-------------:|-------------:|---------:|-----------:|-----------:|-----------:|
| benign     |          300 |          300 |      300 |        270 |        270 |       90   |
| SpyNote    |           83 |           83 |       83 |         48 |         48 |       57.8 |
| Joker      |           82 |           72 |       72 |         33 |         33 |       40.2 |
| Hydra      |           82 |           82 |       82 |         79 |         79 |       96.3 |
| Cerberus   |           81 |           81 |       81 |         28 |         28 |       34.6 |
| Coper      |           81 |           81 |       81 |         78 |         78 |       96.3 |
| IRATA      |           81 |           68 |       68 |         35 |         35 |       43.2 |
| Alien      |           80 |           80 |       80 |         78 |         78 |       97.5 |
| BRATA      |           31 |           31 |       31 |         23 |         23 |       74.2 |
| BankBot    |           29 |           29 |       29 |         25 |         25 |       86.2 |
| Anubis     |           28 |           28 |       28 |         23 |         23 |       82.1 |
| FluBot     |           27 |           27 |       27 |         26 |         26 |       96.3 |
| SharkBot   |           26 |           26 |       26 |         21 |         21 |       80.8 |
| Hook       |           25 |           25 |       25 |         24 |         24 |       96   |
| Ermac      |           25 |           25 |       25 |         22 |         22 |       88   |
| AhMyth     |           16 |           16 |       16 |         14 |         14 |       87.5 |
| Triada     |           13 |           13 |       13 |          4 |          4 |       30.8 |
| TeaBot     |           13 |           13 |       13 |         11 |         11 |       84.6 |
| GodFather  |           10 |           10 |       10 |         10 |         10 |      100   |
| Octo       |            9 |            9 |        9 |          9 |          9 |      100   |
| Vultur     |            8 |            8 |        8 |          6 |          6 |       75   |
| AndroRAT   |            8 |            8 |        8 |          8 |          8 |      100   |
| ShadowSVM1 |            8 |            8 |        8 |          0 |          0 |        0   |
| Veltrix    |            7 |            7 |        7 |          6 |          6 |       85.7 |
| Crocodilus |            7 |            7 |        7 |          2 |          2 |       28.6 |
| SpyMax     |            5 |            5 |        5 |          4 |          4 |       80   |
| AetherC2   |            5 |            5 |        5 |          2 |          2 |       40   |
| Ajina      |            2 |            2 |        2 |          2 |          2 |      100   |
| CoralCobra |            2 |            2 |        2 |          2 |          2 |      100   |
| NFCGate    |            1 |            1 |        1 |          1 |          1 |      100   |
| Mirai      |            1 |            1 |        1 |          1 |          1 |      100   |

## 4) Paket tekrarları (modeldeki APK'lar)

- Farklı paket adı: **804**
- Aynı paket adı birden çok APK'da olan paket sayısı: **34**
- Paket başına tek APK tutulsaydı modelde kalacak APK: **804**

| paket                                       |   n | labels   |
|:--------------------------------------------|----:|:---------|
| ir.shz.shzkisi                              |  17 | zararli  |
| X.God.X                                     |   8 | zararli  |
| cmf0.c3b5bm90zq.patch                       |   8 | zararli  |
| ahmyth.mine.king.ahmyth                     |   7 | zararli  |
| com.example.reverseshell2                   |   7 | zararli  |
| com.etechd.l3mon                            |   5 | zararli  |
| com.tencent.qqmusic                         |   5 | zararli  |
| com.mazocexayori.kute                       |   5 | zararli  |
| wocwvy.czyxoxmbauu.slsa                     |   4 | zararli  |
| com.drnull.v5                               |   3 | zararli  |
| com.pagnotto28.sellsourcecode.supercleaner  |   3 | zararli  |
| edward.org                                  |   3 | zararli  |
| com.wsandroid.suite                         |   3 | zararli  |
| com.whhh.premium                            |   3 | zararli  |
| com.whh.premium                             |   3 | zararli  |
| com.weico.international                     |   3 | zararli  |
| com.snda.wifilocating                       |   3 | zararli  |
| com.ltdevelopergroups.litecleaner.m         |   3 | zararli  |
| com.abbondioendrizzi.tools.supercleaner     |   2 | zararli  |
| com.nameown12                               |   2 | zararli  |
| package.name.suffix                         |   2 | zararli  |
| build.ledear.ntckk                          |   2 | zararli  |
| com.garden.iptvv                            |   2 | zararli  |
| com.hello.world                             |   2 | zararli  |
| com.december.km                             |   2 | zararli  |
| com.abbondioendrizzi.antivirus.supercleaner |   2 | zararli  |
| com.ombththz.ufqsuqx                        |   2 | zararli  |
| com.tencent.mobileqq                        |   2 | zararli  |
| com.tencent.mm                              |   2 | zararli  |
| com.sobleuiac.ptskggnze                     |   2 | zararli  |

## 5) Bilgisayar (worker) × etiket

| worker          |   iyi |   zararli |   total |   iyi_pct |   zararli_pct |
|:----------------|------:|----------:|--------:|----------:|--------------:|
| DESKTOP-V4F38UA |   248 |       521 |     769 |      32.2 |          67.8 |
| mac-arm         |   191 |       525 |     716 |      26.7 |          73.3 |
| windows-2       |   113 |       250 |     363 |      31.1 |          68.9 |

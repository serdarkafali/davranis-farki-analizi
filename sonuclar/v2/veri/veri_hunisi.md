# Veri akış hunisi

Aşamalar sırayla bir öncekinin alt kümesidir. **Grup sayısı APK sayısı değildir**: modeldeki 567 APK, 372 gruba bölünür (ADR-0005).

## 1) Etikete göre

| etiket   |   downloaded |   compatible |   queued |   ran_both |   in_model |
|:---------|-------------:|-------------:|---------:|-----------:|-----------:|
| iyi      |          338 |          338 |      338 |        299 |        299 |
| zararli  |          338 |          338 |      338 |        268 |        268 |

## 2) Modele girmeyenlerin nedenleri

|                               |   iyi |   zararli |   total |
|:------------------------------|------:|----------:|--------:|
| Modelde                       |   299 |       268 |     567 |
| Eksik (en az bir ortamda)     |    22 |        27 |      49 |
| Başarısız (en az bir ortamda) |     5 |        29 |      34 |
| Yalnızca tek ortamda başarılı |    12 |        11 |      23 |
| Henüz çalıştırılmadı          |     0 |         3 |       3 |

## 3) Aile × aşama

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

## 4) Paket tekrarları (modeldeki APK'lar)

- Farklı paket adı: **567**
- Aynı paket adı birden çok APK'da olan paket sayısı: **0**
- Paket başına tek APK tutulsaydı modelde kalacak APK: **567**

_Tekrar eden paket yok._

## 5) Bilgisayar (worker) × etiket

| worker          |   iyi |   zararli |   total |   iyi_pct |   zararli_pct |
|:----------------|------:|----------:|--------:|----------:|--------------:|
| DESKTOP-V4F38UA |   611 |       548 |    1159 |      52.7 |          47.3 |

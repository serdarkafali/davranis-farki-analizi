# Mimari

Bu belge sistemin büyük resmini gösterir. Kararların gerekçeleri `docs/adr/` altındadır.

## Bileşenler (C4 "kapsayıcı" görünümü)

```mermaid
flowchart LR
    subgraph Veri["Veri toplama"]
        MB[(MalwareBazaar)] --> IND[dfa veri-indir]
        FD[(F-Droid)] --> IND
        IND --> MAN[manifest.csv]
        MAN --> YUK[dfa db-kur / yükleme]
    end

    subgraph Merkez["Ana bilgisayar (Docker Compose, profil: merkez)"]
        PG[(PostgreSQL<br/>iş kuyruğu + sonuçlar)]
        PANEL[Panel<br/>FastAPI]
        PG --- PANEL
    end

    YUK --> PG

    subgraph Worker["Analiz bilgisayarı (x86), her biri"]
        W[worker]
        subgraph EmuA["Emülatör A (sade)"]
            FA[Frida: yalnızca izler]
            SA[strace]
        end
        subgraph EmuB["Emülatör B (gerçek telefon gibi)"]
            FB[Frida: izler + sahte cevap]
            SB[strace]
        end
        NET[Sahte ağ<br/>DNS + HTTP/S<br/>Docker, profil: ag]
        W --> EmuA
        W --> EmuB
        EmuA -.iptables.-> NET
        EmuB -.iptables.-> NET
    end

    PG <--> W
    W --> RAW[(Ham kayıtlar<br/>strace, frida.jsonl, meta.json, pcap)]
    RAW --> OZ[Özellik çıkarımı]
    OZ --> MOD[Model eğitimi ve değerlendirme]
    MOD --> SON[Sonuçlar ve rapor]
```

## Bir APK'nın yolculuğu

1. Worker kuyruktan APK alır (`FOR UPDATE SKIP LOCKED`).
2. Emülatörler temiz snapshot'a (`temiz_A`, `temiz_B`) döner; saat eşitlenir.
3. APK kurulur; iki ortam bariyerde buluşur ve aynı anda başlar.
4. Frida uygulamayı askıda başlatır, ajan yüklenir; ardından strace bağlanır.
5. Monkey, APK'nın SHA-256'sından türetilen aynı seed ile 180 saniye dokunur.
6. Kayıtlar toplanır; sonuç `SHA-256 + ortam` anahtarıyla veritabanına yazılır
   (başarılı / eksik / başarısız ayrı tutulur).

## Katmanlar ve sorumluluklar (hedef yapı)

| Katman | Sorumluluk | Şu anki yer (v1) |
|---|---|---|
| `dataset` | APK toplama, kimlik çıkarma, manifest | `dfa/dataset` |
| `db` | Şema, kuyruk, grup kimliği | `dfa/db` |
| `emulator` | AVD yönetimi, Frida/strace/Monkey akışı | `dfa/emulator`, `ajanlar/` |
| `ozellik` | Ham kayıttan özellik sayıları | `dfa/ozellik` |
| `model` | Veri kurma, eğitim, değerlendirme, raporlama | `dfa/model` |
| `cli` | Komut satırı arayüzü | `dfa/cli.py` |

Katmanlar arası kural: `cli` her şeyi çağırabilir; `model` yalnızca `db` ve `ozellik` çıktısına
bağlıdır; `emulator` modele hiç bağlı değildir.

## Hocanın maddeleri ve karşılıkları

| # | İstek | Karşılığı |
|---|---|---|
| 1 | Aynı sürüm, donanım, araçlar | Tek AVD imajı, tek ajan (`kur({sahte})`), yalnızca x86 (ADR-0007) |
| 2 | 180 sn, aynı Monkey seed | Seed = SHA-256'nın ilk 8 hanesi |
| 3 | Frida, strace, ağ ayrı kayıt | `frida.jsonl.gz`, `strace.txt.gz`, pcap |
| 4 | Davranış fark vektörü | ADR-0004 |
| 5 | Her fark zararlı değildir | İyi huylu APK'larla kalibrasyon |
| 6 | Her APK öncesi temiz durum | Snapshot'a dönüş |
| 7 | İzole VM, kontrollü ağ | ADR-0003 |
| 8 | SHA-256 + ortam kimliği | `kosu` tablosu anahtarı |
| 9 | Başarısız/eksik ayrı | `durum` alanı |
| 10 | Sızıntı yok | ADR-0005 |
| 11 | Accuracy, Precision, Recall, F1, karışıklık matrisi | `dfa egit` çıktıları |
| 12 | Kod, çıktı, sonuç teslimi | Bu depo |

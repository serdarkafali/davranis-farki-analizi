# ADR-0002: İş kuyruğu için PostgreSQL (`FOR UPDATE SKIP LOCKED`)

- **Durum:** Kabul edildi
- **Tarih:** 2026-12-12 (karar 2026-12-09'da uygulandı)

## Bağlam

Üç bilgisayardaki dokuz emülatör çifti aynı APK listesinden iş alıyor. İki worker aynı APK'yı
almamalı, bir worker çökerse işi kaybolmamalı. Sonuçlar zaten bir veritabanında tutuluyor.

## Karar

Kuyruk, `apk` tablosunun kendisidir. Bir worker, `durum='bekliyor'` olan en öncelikli satırı
`FOR UPDATE SKIP LOCKED` ile alır (kilitli satırları atlar, bekleme olmaz) ve durumunu
`isleniyor` yapar (`dfa/db/oturum.py` → `is_al`). 25 dakikadan uzun `isleniyor` kalan işler
(çöken worker) tekrar `bekliyor` olur. Bir APK en fazla 2 kez denenir.

## Düşünülen seçenekler

1. **Celery + RabbitMQ/Redis:** olgun, ama iki yeni servis ve ayrı bir durum kaynağı getirir.
   İş durumu zaten veritabanında olduğu için iki yerde tutarlılık sorunu çıkar.
2. **Dosya tabanlı kuyruk:** üç bilgisayar arasında paylaşım ve kilitleme zor.
3. **PostgreSQL kuyruğu (seçilen):** ek servis yok, işlem (transaction) güvenceleri hazır.

## Sonuçlar

- Basit ve gözlemlenebilir: kuyruk durumu bir SQL sorgusu.
- Binlerce iş/saniye gerekseydi yetersiz kalırdı; bende iş başına ~3,5 dakika olduğu için sorun değil.
- Henüz yok: işin ne zaman başladığını gösteren ayrı "kira" kaydı ve worker kalp atışı
  (yalnızca `alinma` zamanı var). Gözlemlenebilirlik milestone'unda eklenecek.

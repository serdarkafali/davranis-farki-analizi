# ADR-0006: Adlandırma ve dil politikası

- **Durum:** Kabul edildi
- **Tarih:** 2026-12-12 (12 Aralık'ta güncellendi: GitHub tarafı İngilizce)

## Bağlam

v1'de modül, sınıf ve fonksiyon adları Türkçeydi (`kosu_yap`, `ozellik_cikar`, `is_al`). Bu, ekip
içinde rahat ama araç ekosistemiyle (SQLAlchemy, pandas, scikit-learn, GitHub) karışık bir
okuma deneyimi veriyor. Depo ayrıca GitHub'da herkese açılabilecek, uluslararası okunabilir bir
mühendislik çıktısı olmalı.

## Karar

- **İngilizce:** kod tanımlayıcıları (modül, sınıf, fonksiyon, değişken), kod içi yorumlar,
  commit mesajları, PR ve issue metinleri, README ve diğer belgeler (`docs/` altındaki mimari ve
  yol haritası dahil).
- **Türkçe:** yalnızca **docstring'ler** ve **ADR'ler** (`docs/adr/`). Bunlar dersin hocası ve ekip
  için yazılır; kararların gerekçesi ve fonksiyonların ne yaptığı Türkçe okunur.
- Taşıma, davranışı koruyan testler yazıldıktan **sonra**, küçük adımlarla yapılır; veritabanı
  tablo ve sütun adları Alembic göçleriyle (migration) değiştirilir, canlı veri bozulmaz.
- Tip denetimi (mypy) kademeli sıkılaştırılır: yeni modüller `strict`, eski modüller taşındıkça.

## Sonuçlar

- Adlandırma değişiklikleri kendi PR'larında yapılır, mantık değişikliğiyle karıştırılmaz.
- v1 etiketi (`v1.0-sunum`) eski adları korur; karşılaştırma için kullanılabilir.
- v1'den gelen Türkçe kod içi yorumlar, ilgili modül İngilizceye taşınırken çevrilir.

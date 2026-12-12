# ADR-0006: Adlandırma ve dil politikası

- **Durum:** Kabul edildi
- **Tarih:** 2026-12-12

## Bağlam

v1'de modül, sınıf ve fonksiyon adları Türkçeydi (`kosu_yap`, `ozellik_cikar`, `is_al`). Bu, ekip
içinde rahat ama araç ekosistemiyle (SQLAlchemy, pandas, scikit-learn, GitHub) karışık bir
okuma deneyimi veriyor.

## Karar

- **Kod tanımlayıcıları (modül, sınıf, fonksiyon, değişken) İngilizce** olur.
- **Docstring, yorum, ADR, README ve kullanıcıya dönük mesajlar Türkçe** kalır.
- Taşıma, davranışı koruyan testler yazıldıktan **sonra**, küçük adımlarla yapılır; veritabanı
  tablo ve sütun adları Alembic göçleriyle (migration) değiştirilir, canlı veri bozulmaz.
- Tip denetimi (mypy) kademeli sıkılaştırılır: yeni modüller `strict`, eski modüller taşındıkça.

## Sonuçlar

- Adlandırma değişiklikleri kendi PR'larında yapılır, mantık değişikliğiyle karıştırılmaz.
- v1 etiketi (`v1.0-sunum` / commit `f74c14f`) eski adları korur; karşılaştırma için kullanılabilir.

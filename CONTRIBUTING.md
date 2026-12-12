# Katkı rehberi

## Kurulum

```bash
make kur        # uv sync + commit öncesi denetimleri etkinleştirir
make kontrol    # ruff, biçim ve mypy (CI ile aynı)
make test       # birim testleri
```

Windows'ta `make` yoksa Makefile içindeki `uv run ...` komutlarını doğrudan çalıştırın.

## Çalışma düzeni

- `main` her zaman çalışır durumda tutulur; doğrudan push yapılmaz.
- Her iş kendi branch'inde yapılır: `ozellik/…`, `duzeltme/…`, `chore/…`, `docs/…`.
- Değişiklikler PR ile gelir, CI yeşil olmadan birleştirilmez.
- Adlandırma, mantık değişikliği ve biçim düzeltmesi **ayrı** commit'lerde olur.

## Commit mesajı

Başlık Türkçe, emir kipinde ve kısa; gövdede **neden** anlatılır.

```
tür: kısa başlık

Neden yapıldığı ve varsa sonuçlara etkisi.
```

Türler: `özellik`, `düzeltme`, `stil`, `test`, `belge`, `araç`, `refaktör`.

## Kod kuralları (ADR-0006)

- Fonksiyon, sınıf, modül ve değişken adları **İngilizce**; docstring, yorum ve mesajlar **Türkçe**.
- Davranışı değiştiren her iş için test yazılır. Sonuçları (F1 vb.) etkileyen değişiklik
  PR açıklamasında belirtilir.
- Önemli bir teknik karar `docs/adr/0000-sablon.md` şablonuyla ADR olarak kaydedilir.
- Gizli bilgi (API anahtarı, parola) commit edilmez; `.env` kullanılır.

"""Zararlı aile adlarını tek yazımda toplar.

MalwareBazaar aynı aileyi farklı büyük/küçük harfle yazabiliyor (`TeaBot`/`Teabot`, `AhMyth`/`Ahmyth`,
`SpyNote`/`Spynote`, `Hydra`/`hydra`). Düzeltilmezse aynı aile iki ayrı sınıf sayılır; bu hem
"aile dışarıda bırakma" testini hem de aile tablolarını bozar.
"""

from __future__ import annotations

from collections import Counter

import pandas as pd


def normalize_families(names: pd.Series) -> pd.Series:
    """Büyük/küçük harf ve baştaki/sondaki boşluk farkıyla ayrılan adları en yaygın yazıma çevirir.

    Eşitlikte (aynı sayıda geçen iki yazım) büyük harf sayısı fazla olan, o da eşitse alfabetik
    ilk olan seçilir; sonuç her çalıştırmada aynıdır.
    """
    temiz = names.fillna("bilinmiyor").map(lambda ad: str(ad).strip())
    sayac: dict[str, Counter[str]] = {}
    for ad in temiz:
        sayac.setdefault(ad.lower(), Counter())[ad] += 1
    secilen = {
        anahtar: sorted(c.items(), key=lambda kv: (-kv[1], -sum(ch.isupper() for ch in kv[0]), kv[0]))[0][0]
        for anahtar, c in sayac.items()
    }
    return temiz.map(lambda ad: secilen[ad.lower()])

"""Veri seti manifestosu: indirilen her APK'nin kimlik karti.

Neden CSV? Indirme asamasi Docker/veritabani hazir olmadan da calisabilsin diye.
Sonraki asamada `dfa db-yukle` komutu bu dosyayi PostgreSQL'e aktarir.

Hocanin 8. maddesi (SHA-256 ile eslestirme) burada baslar: birincil anahtar `sha256`.
Hocanin 10. maddesi (iliskili APK'lar train/test'e dagilmasin) icin `paket`,
`sertifika_sha256` ve `aile` alanlarini simdiden tutuyoruz; model asamasinda
gruplama bu alanlarla yapilacak.
"""

from __future__ import annotations

import csv
import threading
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any


@dataclass
class ManifestSatiri:
    sha256: str
    etiket: str  # "zararli" | "iyi"
    aile: str  # zararlilar icin MalwareBazaar "signature", iyiler icin "benign"
    kaynak: str  # "malwarebazaar" | "fdroid"
    dosya: str  # data klasorune gore goreli yol
    boyut: int
    paket: str = ""
    min_sdk: int = 0
    target_sdk: int = 0
    abiler: str = ""  # "arm64-v8a;x86_64" gibi; bos = native kod yok
    sertifika_sha256: str = ""
    izin_sayisi: int = 0
    internet_izni: int = 0  # 1/0 - ag davranisi bekleyebilir miyiz?
    uyumlu: int = 0  # emulatorde calisabilir mi (SDK + ABI kontrolu)
    uyumsuzluk_nedeni: str = ""
    ilk_gorulme: str = ""
    kategori: str = ""  # iyi huylular icin F-Droid kategorisi
    vt_durum: str = ""  # v2: "temiz" | "zararli" | "bilinmiyor" | "" (kontrol edilmedi)
    vt_kotu: int = 0  # v2: VirusTotal'da "malicious" diyen motor sayisi


ALANLAR = [f.name for f in fields(ManifestSatiri)]


class Manifest:
    """Is parcacigi guvenli (thread-safe) CSV manifestosu.

    - `var_mi(sha)`: daha once indirildiyse tekrar indirmeyiz (yeniden baslatilabilir indirme).
    - `ekle(satir)`: satiri hemen diske yazar; indirme yarida kesilse bile kayip olmaz.
    """

    def __init__(self, yol: Path) -> None:
        self.yol = yol
        self._kilit = threading.Lock()
        self._satirlar: dict[str, ManifestSatiri] = {}
        if yol.exists():
            with yol.open(newline="", encoding="utf-8") as f:
                okuyucu = csv.DictReader(f)
                eski_baslik = list(okuyucu.fieldnames or [])
                for r in okuyucu:
                    self._satirlar[r["sha256"]] = _satirdan(r)
            if eski_baslik != ALANLAR:
                yedek = yol.with_suffix(".csv.v1yedek")
                if not yedek.exists():  # eski dosya bir kez yedeklenir; sonra basligi yukseltilir
                    yedek.write_bytes(yol.read_bytes())
                self._yeniden_yaz()  # yeni sutunlar eklendiyse dosya tek seferde yukseltilir
        else:
            yol.parent.mkdir(parents=True, exist_ok=True)
            with yol.open("w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=ALANLAR).writeheader()

    def _yeniden_yaz(self) -> None:
        """Basligi guncel `ALANLAR` ile uyumlu hale getirir (eski dosyayi bozmadan: gecici dosya + yer degistirme)."""
        gecici = self.yol.with_suffix(".csv.tmp")
        with gecici.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=ALANLAR)
            w.writeheader()
            for satir in self._satirlar.values():
                w.writerow(asdict(satir))
        gecici.replace(self.yol)

    def guncelle(self, sha256: str, **alanlar) -> None:
        """Mevcut bir satirin alanlarini degistirir ve dosyayi yeniden yazar (VirusTotal sonucu gibi)."""
        with self._kilit:
            eski = self._satirlar[sha256.lower()]
            self._satirlar[sha256.lower()] = replace(eski, **alanlar)
            self._yeniden_yaz()

    def kayitli_paketler(self) -> set[str]:
        return {s.paket for s in self._satirlar.values() if s.paket}

    def sayi(self, etiket: str, kaynak: str | None = None, sadece_uyumlu: bool = True) -> int:
        return sum(
            1
            for s in self._satirlar.values()
            if s.etiket == etiket
            and (kaynak is None or s.kaynak == kaynak)
            and (s.uyumlu or not sadece_uyumlu)
        )

    def var_mi(self, sha256: str) -> bool:
        return sha256.lower() in self._satirlar

    def ekle(self, satir: ManifestSatiri) -> None:
        satir.sha256 = satir.sha256.lower()
        with self._kilit:
            if satir.sha256 in self._satirlar:
                return
            self._satirlar[satir.sha256] = satir
            with self.yol.open("a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=ALANLAR).writerow(asdict(satir))

    def satirlar(self) -> list[ManifestSatiri]:
        return list(self._satirlar.values())

    def uyumlu_sayisi(self, etiket: str) -> int:
        return sum(1 for s in self._satirlar.values() if s.etiket == etiket and s.uyumlu)

    def aile_sayilari(self, etiket: str = "zararli", sadece_uyumlu: bool = True) -> dict[str, int]:
        sayac: dict[str, int] = {}
        for s in self._satirlar.values():
            if s.etiket == etiket and (s.uyumlu or not sadece_uyumlu):
                sayac[s.aile] = sayac.get(s.aile, 0) + 1
        return dict(sorted(sayac.items(), key=lambda kv: -kv[1]))


def _satirdan(r: dict[str, str]) -> ManifestSatiri:
    tamsayi = {"boyut", "min_sdk", "target_sdk", "izin_sayisi", "internet_izni", "uyumlu", "vt_kotu"}
    alanlar: dict[str, Any] = {k: (int(v or 0) if k in tamsayi else v) for k, v in r.items() if k in ALANLAR}
    return ManifestSatiri(**alanlar)


class BasarisizKaydi:
    """Indirilemeyen ya da bozuk cikan APK'lar ayri dosyada (hocanin 9. maddesinin indirme ayagi)."""

    def __init__(self, yol: Path) -> None:
        self.yol = yol
        self._kilit = threading.Lock()
        if not yol.exists():
            with yol.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(["sha256", "kaynak", "neden"])

    def ekle(self, sha256: str, kaynak: str, neden: str) -> None:
        with self._kilit, self.yol.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([sha256, kaynak, neden[:300]])

    def kalici_paketler(self, kaynak: str) -> set[str]:
        """Paket adiyla kaydedilen kalici hatalar (`pkg:<paket>` + `kalici:` oneki). Tekrar denenmez."""
        sonuc: set[str] = set()
        with self._kilit, self.yol.open(newline="", encoding="utf-8") as f:
            for satir in csv.reader(f):
                if (
                    len(satir) >= 3
                    and satir[1] == kaynak
                    and satir[0].startswith("pkg:")
                    and satir[2].startswith("kalici:")
                ):
                    sonuc.add(satir[0][4:])
        return sonuc

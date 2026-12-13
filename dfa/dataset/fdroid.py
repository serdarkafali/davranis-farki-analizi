"""F-Droid'den iyi huylu (zararsiz) APK'lari otomatik toplar.

Neden F-Droid? Kayit/onay gerektirmez, her APK'nin SHA-256'si imzali indekste yazar
(indirdigimizin dogru dosya oldugunu dogrulayabiliriz) ve kaynak kodu acik oldugu icin
"davranisi bilinen zararsiz APK" sartini (hocanin 5. maddesi) en iyi karsilayan kaynaktir.

Secim kurallari:
  - Her paketin en guncel surumu
  - minSdk <= emulator API, ABI uyumlu
  - INTERNET izni olanlar oncelikli: ag fark vektorunun iyi huylularda ~0 ciktigini
    gosterebilmek icin ag kullanan uygulamalara ihtiyacimiz var
  - Kategoriler arasi donusumlu secim (tek turde uygulama yigilmasin)
"""

from __future__ import annotations

import json
import logging
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from itertools import zip_longest

import httpx

from ..config import Ayarlar
from .apk_meta import kimlik_cikar, sha256_hex, uyumluluk
from .malwarebazaar import _hedefe_kadar_isle
from .manifest import BasarisizKaydi, Manifest, ManifestSatiri

log = logging.getLogger(__name__)

REPO = "https://f-droid.org/repo"
INDEKS = f"{REPO}/index-v2.json"
MAKS_BOYUT = 60 * 1024 * 1024


@dataclass
class FdroidAday:
    paket: str
    sha256: str
    url: str
    boyut: int
    kategori: str
    internet: bool


def indeks_yukle(ay: Ayarlar, http: httpx.Client) -> dict:
    dosya = ay.onbellek_dir / "fdroid_index-v2.json"
    if not dosya.exists() or time.time() - dosya.stat().st_mtime > 24 * 3600:
        log.info("F-Droid indeksi indiriliyor (~30-60 MB)...")
        with http.stream("GET", INDEKS) as r:
            r.raise_for_status()
            with dosya.open("wb") as f:
                for parca in r.iter_bytes():
                    f.write(parca)
    return json.loads(dosya.read_text(encoding="utf-8"))


def adaylari_cikar(indeks: dict, emu_api: int) -> list[FdroidAday]:
    adaylar: list[FdroidAday] = []
    for paket, bilgi in indeks.get("packages", {}).items():
        surumler = list((bilgi.get("versions") or {}).values())
        if not surumler:
            continue
        en_yeni = max(surumler, key=lambda v: v.get("manifest", {}).get("versionCode", 0))
        man = en_yeni.get("manifest", {})
        dosya = en_yeni.get("file", {})
        min_sdk = (man.get("usesSdk") or {}).get("minSdkVersion", 1)
        boyut = int(dosya.get("size") or 0)
        if min_sdk > emu_api or not dosya.get("name") or not dosya.get("sha256") or boyut > MAKS_BOYUT:
            continue
        izinler = {p.get("name") for p in man.get("usesPermission", []) if isinstance(p, dict)}
        kategoriler = (bilgi.get("metadata") or {}).get("categories") or ["Diger"]
        adaylar.append(
            FdroidAday(
                paket=paket,
                sha256=dosya["sha256"].lower(),
                url=REPO + dosya["name"],
                boyut=boyut,
                kategori=kategoriler[0],
                internet="android.permission.INTERNET" in izinler,
            )
        )
    return adaylar


def dengeli_sirala(adaylar: list[FdroidAday], tohum: int = 440) -> list[FdroidAday]:
    """Internet izni olanlar once, kategoriler donusumlu, sabit tohumla karistirilmis (tekrarlanabilir)."""
    rnd = random.Random(tohum)  # noqa: S311  (kriptografik değil, tekrarlanabilir karıştırma)
    gruplar: dict[str, list[FdroidAday]] = defaultdict(list)
    for a in adaylar:
        gruplar[a.kategori].append(a)
    for g in gruplar.values():
        rnd.shuffle(g)
        g.sort(key=lambda a: not a.internet)  # internetliler basa
    return [a for tur in zip_longest(*gruplar.values()) for a in tur if a is not None]


def topla(ay: Ayarlar, hedef: int, is_parcacigi: int = 6) -> None:
    manifest = Manifest(ay.manifest_ham_yolu)
    basarisiz = BasarisizKaydi(ay.basarisiz_indirme_yolu)
    http = httpx.Client(
        timeout=httpx.Timeout(180.0, connect=20.0),
        follow_redirects=True,
        headers={"User-Agent": "BMT440-DavranisFarki/1.0"},
    )
    adaylar = adaylari_cikar(indeks_yukle(ay, http), ay.emu_api_level)
    sira = [a for a in dengeli_sirala(adaylar) if not manifest.var_mi(a.sha256)]
    log.info(
        "F-Droid: %d uygun aday. Mevcut uyumlu iyi huylu: %d / hedef %d",
        len(adaylar),
        manifest.uyumlu_sayisi("iyi"),
        hedef,
    )

    def isle(a: FdroidAday) -> str:
        try:
            r = http.get(a.url)
            r.raise_for_status()
            apk = r.content
            if sha256_hex(apk) != a.sha256:
                raise ValueError("SHA-256 indeksle uyusmuyor")
            kimlik = kimlik_cikar(apk)
            ok, neden = uyumluluk(kimlik, ay.emu_api_level, ay.emu_arm_translation)
            yol = ay.ham_iyi_dir / f"{a.sha256}.apk"
            yol.write_bytes(apk)
            manifest.ekle(
                ManifestSatiri(
                    sha256=a.sha256,
                    etiket="iyi",
                    aile="benign",
                    kaynak="fdroid",
                    dosya=str(yol.relative_to(ay.data_dir)),
                    boyut=len(apk),
                    paket=kimlik.paket or a.paket,
                    min_sdk=kimlik.min_sdk,
                    target_sdk=kimlik.target_sdk,
                    abiler=";".join(kimlik.abiler),
                    sertifika_sha256=kimlik.sertifika_sha256,
                    izin_sayisi=kimlik.izin_sayisi,
                    internet_izni=int(kimlik.internet_izni),
                    uyumlu=int(ok),
                    uyumsuzluk_nedeni=neden,
                    kategori=a.kategori,
                )
            )
            return "uyumlu" if ok else "uyumsuz"
        except Exception as e:
            basarisiz.ekle(a.sha256, "fdroid", f"{type(e).__name__}: {e}")
            return "hata"

    _hedefe_kadar_isle(sira, isle, lambda: manifest.uyumlu_sayisi("iyi"), hedef, is_parcacigi, "iyi huylu")

"""manifest.csv -> apk tablosu. Grup kimliği (hocanın 10. maddesi) burada hesaplanır.

Grup: aynı paket adını VEYA aynı imza sertifikasını paylaşan APK'lar tek grup olur
(birleşim-bul / union-find). Model aşamasında GroupKFold bu grupları bölmez; böylece
aynı uygulamanın farklı sürümleri ya da aynı geliştiricinin uygulamaları train ve test'e dağılmaz.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import select

from ..config import ayarlar
from ..dataset.manifest import Manifest
from .modeller import Apk
from .oturum import oturum, tablolari_olustur


# Android'in herkese açık test anahtarı (AOSP "testkey"). İsteyen herkes bununla imzalar; ortak imza ortak geliştirici
# demek değildir. Gruplamada kullanılırsa ilgisiz aileler tek dev gruba yığılır ve parçalar dengesizleşir.
HERKESE_ACIK_SERTIFIKALAR = frozenset({"a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc"})


class _BirlesimBul:
    def __init__(self):
        self.ebeveyn: dict[str, str] = {}

    def bul(self, x: str) -> str:
        self.ebeveyn.setdefault(x, x)
        while self.ebeveyn[x] != x:
            self.ebeveyn[x] = self.ebeveyn[self.ebeveyn[x]]
            x = self.ebeveyn[x]
        return x

    def birlestir(self, a: str, b: str) -> None:
        self.ebeveyn[self.bul(a)] = self.bul(b)


def manifesti_yukle() -> tuple[int, int]:
    tablolari_olustur()
    satirlar = [s for s in Manifest(ayarlar().manifest_yolu).satirlar() if s.uyumlu]
    bb = _BirlesimBul()
    for s in satirlar:
        bb.bul("sha:" + s.sha256)
        if s.paket:
            bb.birlestir("sha:" + s.sha256, "pkt:" + s.paket)
        if s.sertifika_sha256 and s.sertifika_sha256 not in HERKESE_ACIK_SERTIFIKALAR:
            bb.birlestir("sha:" + s.sha256, "crt:" + s.sertifika_sha256)
    yeni = 0
    with oturum() as ses:
        mevcut = set(ses.scalars(select(Apk.sha256)).all())
        for s in satirlar:
            grup = hashlib.sha1(bb.bul("sha:" + s.sha256).encode(), usedforsecurity=False).hexdigest()[:16]
            if s.sha256 in mevcut:
                kayit = ses.get(Apk, s.sha256)
                if kayit is not None:
                    kayit.grup_id = grup
                continue
            ses.add(
                Apk(
                    sha256=s.sha256,
                    etiket=s.etiket,
                    aile=s.aile,
                    kaynak=s.kaynak,
                    dosya=s.dosya,
                    paket=s.paket,
                    sertifika_sha256=s.sertifika_sha256,
                    grup_id=grup,
                    min_sdk=s.min_sdk,
                    target_sdk=s.target_sdk,
                    abiler=s.abiler,
                    internet_izni=bool(s.internet_izni),
                    # öncelik: SHA'dan türetilmiş sözde-rastgele sıra -> iyi/zararlı karışık işlenir,
                    # yarıda kalsak bile elimizdeki örneklem dengeli olur
                    oncelik=int(s.sha256[8:20], 16),
                )
            )
            yeni += 1
    return yeni, len(satirlar)

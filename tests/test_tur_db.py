"""Tur tur koşmada durdur-devam et. Gerçek PostgreSQL gerekir: TEST_DATABASE_URL tanımlı değilse atlanır."""

import os

import pytest
from sqlalchemy import text

URL = os.getenv("TEST_DATABASE_URL", "")
pytestmark = [pytest.mark.integration, pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL yok")]


@pytest.fixture
def db(monkeypatch):
    from dfa.config import ayarlar
    from dfa.db import oturum as o

    monkeypatch.setenv("DATABASE_URL", URL)
    for f in (ayarlar, o.motor):
        f.cache_clear()
    o.tablolari_olustur()
    with o.oturum() as s:
        s.execute(text("DELETE FROM kosu"))
        s.execute(text("DELETE FROM apk"))
    yield o
    for f in (ayarlar, o.motor):
        f.cache_clear()


def _apk(o, ad, durum, tekrarlar, kosu_durumu="basarili"):
    from dfa.db.modeller import Apk, Kosu

    with o.oturum() as s:
        s.add(
            Apk(
                sha256=ad * 64,
                etiket="iyi",
                aile="b",
                kaynak="k",
                dosya="d",
                paket=ad,
                grup_id=ad,
                durum=durum,
            )
        )
        s.flush()
        for t in tekrarlar:
            for ortam in "AB":
                s.add(
                    Kosu(sha256=ad * 64, ortam=ortam, tekrar=t, sure_hedef=180, worker="w", emulator="e",
                         monkey_seed=1, baslangic=0, bitis=180, durum=kosu_durumu)
                )  # fmt: skip


def _durumlar(o):
    with o.oturum() as s:
        return dict(s.execute(text("SELECT paket, durum FROM apk")).all())


def test_ikinci_turda_durdurulunca_birinci_tur_yeniden_kosulmaz(db):
    _apk(db, "a", "tamam", [0, 1])  # iki turu da bitti
    _apk(db, "b", "bekliyor", [0])  # tur 2'yi bekliyor
    _apk(db, "c", "basarisiz", [0], "basarisiz")
    _apk(db, "d", "bekliyor", [0], "basarisiz")  # tur 1'de bir kez başarısız: yeniden denenmeli

    db.turu_bitenleri_kapat(1, 180)
    db.eksik_turlari_kuyruga_al(1, 180)
    assert _durumlar(db) == {"a": "tamam", "b": "tamam", "c": "basarisiz", "d": "bekliyor"}

    db.turu_bitenleri_kapat(2, 180)
    db.eksik_turlari_kuyruga_al(2, 180)
    assert _durumlar(db) == {"a": "tamam", "b": "bekliyor", "c": "basarisiz", "d": "bekliyor"}
    assert db.biten_tekrarlar("b" * 64, 180) == {0}  # worker yalnızca t=1'i koşar
    assert db.cok_turlu_mu()

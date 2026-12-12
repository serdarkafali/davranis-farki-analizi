"""Zararlı adayların aileler arasında dönüşümlü sıralanması (aile baskınlığını azaltır)."""

from dfa.dataset.malwarebazaar import Aday, dengeli_sirala


def _aday(sha, aile, tarih="2026-01-01"):
    return Aday(sha256=sha, aile=aile, boyut=1, ilk_gorulme=tarih)


def test_aileler_donusumlu_siralanir():
    adaylar = [_aday("a1", "A"), _aday("a2", "A"), _aday("a3", "A"), _aday("b1", "B"), _aday("b2", "B")]
    sirali = [a.aile for a in dengeli_sirala(adaylar)]
    assert sirali[:4] == ["A", "B", "A", "B"]
    assert sirali.count("A") == 3


def test_bilinmeyen_aile_sona_kalir():
    adaylar = [_aday("x1", "bilinmiyor"), _aday("a1", "A"), _aday("b1", "B")]
    assert dengeli_sirala(adaylar)[-1].aile == "bilinmiyor"


def test_aile_icinde_en_yeni_once():
    adaylar = [_aday("eski", "A", "2024-01-01"), _aday("yeni", "A", "2026-01-01")]
    assert [a.sha256 for a in dengeli_sirala(adaylar)] == ["yeni", "eski"]


def test_bos_liste():
    assert dengeli_sirala([]) == []

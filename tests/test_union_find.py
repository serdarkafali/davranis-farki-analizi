"""Benzer APK'ları aynı gruba koyan birleşim-bulma yapısı (hocanın 10. maddesi)."""

from dfa.db.yukle import _BirlesimBul


def test_ayni_paket_ayni_grup():
    bb = _BirlesimBul()
    bb.birlestir("sha:1", "pkt:com.a")
    bb.birlestir("sha:2", "pkt:com.a")
    assert bb.bul("sha:1") == bb.bul("sha:2")


def test_zincirleme_birlesme():
    """APK-1 ve APK-2 aynı pakette, APK-2 ve APK-3 aynı sertifikada: üçü tek grup."""
    bb = _BirlesimBul()
    bb.birlestir("sha:1", "pkt:com.a")
    bb.birlestir("sha:2", "pkt:com.a")
    bb.birlestir("sha:2", "crt:X")
    bb.birlestir("sha:3", "crt:X")
    assert len({bb.bul(f"sha:{i}") for i in (1, 2, 3)}) == 1


def test_ilgisiz_apkler_ayri_grup():
    bb = _BirlesimBul()
    bb.birlestir("sha:1", "pkt:com.a")
    bb.birlestir("sha:2", "pkt:com.b")
    assert bb.bul("sha:1") != bb.bul("sha:2")


def test_tek_basina_apk_kendi_grubudur():
    bb = _BirlesimBul()
    assert bb.bul("sha:9") == "sha:9"

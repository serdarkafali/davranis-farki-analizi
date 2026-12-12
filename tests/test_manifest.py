"""Manifest: SHA-256 ile tekilleştirme, yeniden başlatılabilirlik, aile sayımı."""

from dfa.dataset.manifest import Manifest, ManifestSatiri


def _satir(sha: str, etiket="zararli", aile="Ermac", uyumlu=1) -> ManifestSatiri:
    return ManifestSatiri(
        sha256=sha,
        etiket=etiket,
        aile=aile,
        kaynak="malwarebazaar",
        dosya=f"{sha}.zip",
        boyut=10,
        uyumlu=uyumlu,
    )


def test_ayni_sha_iki_kez_eklenmez(tmp_path):
    m = Manifest(tmp_path / "manifest.csv")
    m.ekle(_satir("AA"))
    m.ekle(_satir("aa"))
    assert len(m.satirlar()) == 1
    assert m.var_mi("AA") and m.var_mi("aa")


def test_dosyadan_yeniden_yuklenir(tmp_path):
    yol = tmp_path / "manifest.csv"
    Manifest(yol).ekle(_satir("aa"))
    yeni = Manifest(yol)
    assert yeni.var_mi("aa")
    assert yeni.satirlar()[0].uyumlu == 1


def test_aile_sayilari_sadece_uyumlulari_sayar(tmp_path):
    m = Manifest(tmp_path / "m.csv")
    m.ekle(_satir("a1", aile="Ermac"))
    m.ekle(_satir("a2", aile="Ermac"))
    m.ekle(_satir("a3", aile="Anubis"))
    m.ekle(_satir("a4", aile="Anubis", uyumlu=0))
    m.ekle(_satir("b1", etiket="iyi", aile="benign"))
    assert m.aile_sayilari("zararli") == {"Ermac": 2, "Anubis": 1}
    assert m.uyumlu_sayisi("zararli") == 3
    assert m.uyumlu_sayisi("iyi") == 1

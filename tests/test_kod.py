import io
import zipfile

from dfa.dataset.kod import kod_ozeti
from dfa.dataset.manifest import ManifestSatiri
from dfa.dataset.secim import sec


def _apk(dex: bytes, ek: bytes = b"") -> bytes:
    t = io.BytesIO()
    with zipfile.ZipFile(t, "w") as z:
        z.writestr("classes.dex", dex)
        z.writestr("AndroidManifest.xml", ek)
    return t.getvalue()


def test_kod_ozeti_yalnizca_koda_bakar():
    assert kod_ozeti(_apk(b"kod", b"com.a")) == kod_ozeti(_apk(b"kod", b"com.b")) != ""
    assert kod_ozeti(_apk(b"kod")) != kod_ozeti(_apk(b"kot"))
    assert kod_ozeti(b"bozuk") == ""


def test_secim_kod_kopyasini_eler():
    s = [
        ManifestSatiri(str(i) * 64, "zararli", "X", "mb", "d", 1, paket=f"p.{i}", uyumlu=1) for i in range(4)
    ]
    ozet = {s[0].sha256: "K", s[1].sha256: "K", s[2].sha256: "", s[3].sha256: ""}  # boş = bilinmiyor
    secilen, oz = sec(s, dengele=False, kod_ozetleri=ozet)
    assert len(secilen) == 3 and oz.kod_kopyasi_elenen == 1

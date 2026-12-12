"""Emülatörde çalışabilirlik filtresi: minSdk ve ABI kontrolü."""

from dfa.dataset.apk_meta import ApkKimligi, uyumluluk


def _kimlik(**kw) -> ApkKimligi:
    varsayilan = dict(
        paket="com.ornek", min_sdk=21, target_sdk=30, abiler=[], sertifika_sha256="aa",
        izin_sayisi=3, internet_izni=True,
    )  # fmt: skip
    return ApkKimligi(**{**varsayilan, **kw})


def test_uyumlu_apk():
    assert uyumluluk(_kimlik(), emu_api=30, arm_ceviri=True) == (True, "")


def test_manifest_okunamadiysa_elenir():
    ok, neden = uyumluluk(_kimlik(paket=""), 30, True)
    assert not ok and "manifest" in neden


def test_min_sdk_emulatorden_buyukse_elenir():
    ok, neden = uyumluluk(_kimlik(min_sdk=33), 30, True)
    assert not ok and "minSdk" in neden


def test_sadece_arm_kodu_ve_ceviri_yoksa_elenir():
    ok, neden = uyumluluk(_kimlik(abiler=["arm64-v8a"]), 30, arm_ceviri=False)
    assert not ok and "ABI" in neden


def test_sadece_arm_kodu_ceviri_varsa_kabul():
    assert uyumluluk(_kimlik(abiler=["arm64-v8a"]), 30, arm_ceviri=True)[0]


def test_x86_kodu_ceviri_olmadan_da_kabul():
    assert uyumluluk(_kimlik(abiler=["x86_64"]), 30, arm_ceviri=False)[0]


def test_native_kodu_olmayan_apk_kabul():
    assert uyumluluk(_kimlik(abiler=[]), 30, arm_ceviri=False)[0]

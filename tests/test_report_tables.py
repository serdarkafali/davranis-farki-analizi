"""Rapor tabloları: SDK özeti, tekillik, koşu özeti, eğitim eğrileri."""

import numpy as np
import pandas as pd

from dfa.report import tables


def _manifest():
    return pd.DataFrame(
        {
            "sha256": ["a", "b", "c", "d"],
            "etiket": ["zararli", "zararli", "iyi", "iyi"],
            "kaynak": ["malwarebazaar", "malwarebazaar", "fdroid", "apkpure"],
            "paket": ["p1", "p2", "p3", ""],
            "min_sdk": [19, 0, 21, 24],
            "target_sdk": [30, 33, 34, 31],
        }
    )


def test_sdk_ozeti_okunamayani_disarida_birakir():
    s = tables.sdk_ozeti(_manifest()).set_index(["sinif", "alan"])
    assert s.loc[("zararli", "min_sdk"), "n"] == 1 and s.loc[("zararli", "min_sdk"), "en_dusuk"] == 19
    assert s.loc[("iyi", "target_sdk"), "en_yuksek"] == 34


def test_tekillik_ve_kaynak():
    t = tables.tekillik(_manifest())
    assert t == {"apk": 4, "paket_adi_okunan": 3, "tekil_paket": 3, "tekrar_eden_paket": 0, "tekil_sha256": 4}
    assert tables.kaynak_tablosu(_manifest()).loc["fdroid", "iyi"] == 1


def test_kosu_ozeti():
    apk = pd.DataFrame({"sha256": ["a", "b"], "etiket": ["zararli", "iyi"], "durum": ["tamam", "basarisiz"]})
    k = pd.DataFrame(
        {
            "sha256": ["a", "a", "b", "b"],
            "ortam": ["A", "B", "A", "B"],
            "tekrar": 0,
            "durum": ["basarili", "eksik", "basarisiz", "basarisiz"],
            "cpu_ort": [50.0, 60, 0, 0],
            "ram_maks_mb": [900.0, 1000, 0, 0],
            "sure_sn": [190.0, 185, 5, 5],
        }
    )
    ad, _, kk = tables.kosu_ozeti(k, apk)
    assert ad.loc["toplam"].sum() == 2
    assert kk.loc["A", "kosu"] == 1 and kk.loc["B", "ram_tepe_maks_mb"] == 1000


def test_egitim_egrileri(tmp_path):
    rng = np.random.default_rng(0)
    n = 120
    y = np.array([i % 2 for i in range(n)])
    X = pd.DataFrame(rng.normal(size=(n, 6)) + y[:, None] * 0.8, columns=[f"f{i}" for i in range(6)])
    d = tables.egitim_egrileri(X, y, np.arange(n), tmp_path)
    assert (tmp_path / "egitim_egrileri.png").exists()
    lgb = d.set_index("model").loc["LightGBM"]
    assert 1 <= lgb["en_dusuk_test_kaybi_iterasyonu"] <= 400 and lgb["test_apk"] + lgb["egitim_apk"] == n


def test_sensor_grafigi(tmp_path):
    tables.sensor_grafigi(tmp_path)
    assert (tmp_path / "sensor_senaryosu.png").stat().st_size > 10_000

"""Kontrol karşılaştırması: sentetik veriyle uçtan uca (veritabanı yok)."""

import numpy as np
import pandas as pd

from dfa.model.control import buyukluk, hizala, rapor_yaz, siniflandirma


def _df(n=40, etki=3.0, seed=0):
    rng = np.random.default_rng(seed)
    satirlar = []
    for i in range(n):
        y = i % 2
        taban = {f"s{j}": int(rng.poisson(20 + 10 * y * (j < 3))) for j in range(8)}
        for kamp in ("acik", "kapali"):
            for ortam in "AB":
                sc = {k: max(0, v + int(rng.integers(-2, 3))) for k, v in taban.items()}
                if (
                    ortam == "B" and kamp == "acik" and y == 1
                ):  # katmanlar açıkken zararlı B'de farklı davranır
                    sc["s0"] = int(sc["s0"] * etki)
                satirlar.append(
                    {
                        "sha256": f"{i:064d}",
                        "ortam": ortam,
                        "kampanya": kamp,
                        "etiket": "zararli" if y else "iyi",
                        "aile": "X" if y else "benign",
                        "grup_id": i,
                        "ozellikler": {"sc": sc},
                    }
                )
    return pd.DataFrame(satirlar)


def test_hizala_ortak_sozluk_ve_dort_kosu():
    df = _df(10)
    df = df[~((df.sha256 == f"{3:064d}") & (df.kampanya == "kapali") & (df.ortam == "B"))]  # biri eksik
    v = hizala(df, min_belge=1)
    assert len(v.meta) == 9
    assert all(x.shape == v.X[("acik", "A")].shape for x in v.X.values())
    assert list(v.X[("acik", "A")].columns) == list(v.X[("kapali", "B")].columns)


def test_buyukluk_etkiyi_yakalar():
    v = hizala(_df(40), min_belge=1)
    _, ozet = buyukluk(v)
    h = ozet[ozet.grup == "hepsi"].iloc[0]
    assert h["d_acik_ort"] > h["d_kapali_ort"]
    assert h["auc_d_acik"] > 0.8 and h["auc_d_acik"] > h["auc_d_kapali"]
    assert h["p_acik_vs_kapali"] < 0.05


def test_siniflandirma_ve_rapor(tmp_path):
    from sklearn.linear_model import LogisticRegression

    v = hizala(_df(40), min_belge=1)
    sk, testler = siniflandirma(v, LogisticRegression(max_iter=500), seeds=(1, 2))
    assert set(sk.kume) == {"A", "B", "D", "A+D"} and set(sk.kampanya) == {"acik", "kapali"}
    d = testler[(testler.kume == "D") & (testler.metrik == "mcc")].iloc[0]
    assert d["acik"] > d["kapali"]
    apk, ozet = buyukluk(v)
    yol = rapor_yaz(v, apk, ozet, sk, testler, tmp_path / "k")
    assert "Kontrol karşılaştırması" in yol.read_text(encoding="utf-8")

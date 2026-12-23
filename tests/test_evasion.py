"""Kaçınma analizi: BH düzeltmesi, özellik testleri, çökme asimetrisi, Disarm skoru."""

import numpy as np
import pandas as pd

from dfa.model import evasion


def test_bh_bilinen_degerler():
    # p = [0.01, 0.04, 0.03, nan, 0.5] -> sıralı (0.01, 0.03, 0.04, 0.5), m=4
    # ham: 0.04, 0.06, 0.0533, 0.5 -> sağdan kümülatif min: 0.04, 0.0533, 0.0533, 0.5
    q = evasion.bh_duzelt(np.array([0.01, 0.04, 0.03, np.nan, 0.5]))
    assert np.isnan(q[3])
    assert np.allclose(q[[0, 2, 1, 4]], [0.04, 0.0533333, 0.0533333, 0.5], atol=1e-6)


def test_ozellik_farki_etkiyi_bulur():
    rng = np.random.default_rng(0)
    n = 60
    y = np.array([1] * 30 + [0] * 30)
    XA = pd.DataFrame({"api_imei": rng.poisson(2, n), "sc_read": rng.poisson(20, n)}).astype(float)
    XB = XA.copy()
    XB["sc_read"] += rng.integers(-2, 3, n)
    XB.loc[y == 1, "api_imei"] += 3  # zararlı B'de daha çok IMEI okuyor
    df = evasion.ozellik_farki(np.log1p(XA), np.log1p(XB), y)
    z = df[(df.sinif == "zararli") & (df.ozellik == "api_imei")].iloc[0]
    assert z.q < 0.001 and z.B_fazla_orani == 1.0
    assert (df[(df.sinif == "iyi")].ozellik != "api_imei").all()


def test_cokme_asimetrisi():
    satir = []
    for i in range(10):
        satir += [
            (f"z{i}", "A", "eksik" if i < 6 else "basarili", "zararli"),
            (f"z{i}", "B", "basarili", "zararli"),
        ]
        satir += [(f"i{i}", "A", "basarili", "iyi"), (f"i{i}", "B", "basarili", "iyi")]
    df = pd.DataFrame(satir, columns=["sha256", "ortam", "durum", "etiket"])
    t = evasion.cokme_asimetrisi(df).set_index("sinif")
    assert t.loc["zararli", "B_calisti_A_degil"] == 6 and t.loc["zararli", "A_calisti_B_degil"] == 0
    assert t.loc["zararli", "p_binom"] < 0.05
    assert t.loc["iyi", "ikisi_de_calisti"] == 10 and t.loc["iyi", "p_binom"] == 1.0


def test_kacinma_skoru():
    a = [np.array([1, 1, 0, 0]), np.array([1, 1, 0, 0])]
    b_ayni = [np.array([1, 1, 0, 0]), np.array([1, 1, 0, 0])]
    b_farkli = [np.array([1, 1, 1, 1]), np.array([1, 1, 1, 1])]
    assert evasion.kacinma_skoru(a, b_ayni)["E"] == 0
    s = evasion.kacinma_skoru(a, b_farkli)
    assert s["arasi"] == 0.5 and s["E"] == 0.5


def test_ornek_skorlari_ve_ozet():
    satir = []
    for i in range(12):
        zararli = i < 6
        for ortam in "AB":
            for t in range(3):
                sc = {"read": 10, "write": 5}
                if zararli and ortam == "B":
                    sc |= {"socket": 3, "sendto": 4}  # yalnızca gerçekçi ortamda ağ davranışı
                satir.append(
                    {
                        "sha256": f"{i:02d}",
                        "ortam": ortam,
                        "tekrar": t,
                        "ozellikler": {"sc": sc},
                        "etiket": "zararli" if zararli else "iyi",
                        "aile": "X" if zararli else "benign",
                    }
                )
    s = evasion.ornek_skorlari(pd.DataFrame(satir))
    assert len(s) == 12 and (s.nA == 3).all()
    oz = evasion.skor_ozeti(s).set_index("sinif")
    assert oz.loc["zararli", "E_gt_0_orani"] == 1.0 and oz.loc["iyi", "E_gt_0_orani"] == 0.0
    assert oz["auc_E"].iloc[0] == 1.0


def test_yoklama_raporu(tmp_path):
    from dfa.emulator.yoklama import rapor

    a = [
        {"kontrol": "Build.MODEL", "deger": "sdk_gphone_x86_64", "emulator": True},
        {"kontrol": "SMS.sayisi", "deger": "HATA:izin", "emulator": None},
    ]
    b = [
        {"kontrol": "Build.MODEL", "deger": "SM-G991B", "emulator": False},
        {"kontrol": "SMS.sayisi", "deger": "24", "emulator": False},
    ]
    yol = rapor({"A": a, "B": b}, {"A": [], "B": ["ca=ok"]}, tmp_path)
    metin = yol.read_text(encoding="utf-8")
    assert "| A | 1 | 1 |" in metin and "| B | 0 | 2 |" in metin


def test_d_varyantlari_tanimlari():
    from dfa.model.veri import Veri

    XA = pd.DataFrame({"sc_read": [1.0, 0.0], "api_imei": [0.0, 2.0], "ag_dns": [1.0, 1.0]})
    XB = pd.DataFrame({"sc_read": [2.0, 1.0], "api_imei": [1.0, 0.0], "ag_dns": [1.0, 0.0]})
    v = Veri(
        meta=pd.DataFrame({"y": [1, 0]}),
        XA=XA,
        XB=XB,
        sutun_grubu={"sc_read": "sc", "api_imei": "api", "ag_dns": "ag"},
    )
    assert list(v.kume("Dapi").columns) == ["Dapi__api_imei", "Dapi__ag_dns"]
    dik = v.kume("Dik")
    assert dik.loc[0].tolist() == [0, 1, 0] and dik.loc[1].tolist() == [1, -1, -1]
    assert list(v.kume("A+Dikapi").columns)[-2:] == ["Dikapi__api_imei", "Dikapi__ag_dns"]

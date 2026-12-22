"""Kaçınma analizi (ADR-0011): ortam farkını ortalama yerine ÖRNEK BAŞINA ve ÖZELLİK BAŞINA ölçer.

Neden? Literatür kaçamak davranışın zararlıların küçük bir kısmında (yaklaşık %5–15) görüldüğünü bildiriyor
(Lumus 2018; Ruggia ve ark. 2024). Böyle bir alt grup, bütün APK'ların ortalama |B − A| değerinde kaybolur.
Bu modül üç ölçüm yapar (yöntem sonuca bakılmadan sabitlendi):

1. Özellik başına fark: her özellik için B ile A eşleştirilmiş Wilcoxon testi, sınıf başına ayrı;
   çoklu test için Benjamini–Hochberg (FDR) düzeltmesi. "Hangi davranış B'de sistematik olarak değişiyor?"
2. Çökme asimetrisi: bir ortamda düzgün çalışıp diğerinde çöken / yeniden başlayan APK'lar. Kaçamak zararlının
   en sık tepkisi kendini kapatmaktır. A-çöktü/B-çalıştı ile tersi, sınıf başına kesin binom testiyle karşılaştırılır.
3. Örnek başına kaçınma skoru (Disarm, Lindorfer ve ark. RAID 2011): her APK her ortamda en az 2 kez koşulduysa
       E = ortamlar arası ortalama mesafe − max(A içi çap, B içi çap)
   Mesafe: gerçekleşen davranış kümeleri üzerinde Jaccard (özellik > 0 ise "davranış yapıldı").
   E > 0: ortamlar arasındaki fark, aynı ortamın kendi tekrarları arasındaki en büyük farktan büyük.
"""

from __future__ import annotations

import itertools
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

from .veri import vektorlestir

log = logging.getLogger(__name__)


def bh_duzelt(p: np.ndarray) -> np.ndarray:
    """Benjamini–Hochberg q değerleri (nan'lar korunur)."""
    p = np.asarray(p, dtype=float)
    q = np.full_like(p, np.nan)
    m = ~np.isnan(p)
    pv = p[m]
    if len(pv) == 0:
        return q
    sira = np.argsort(pv)
    duz = pv[sira] * len(pv) / np.arange(1, len(pv) + 1)
    duz = np.minimum.accumulate(duz[::-1])[::-1]
    sonuc = np.empty_like(pv)
    sonuc[sira] = np.clip(duz, 0, 1)
    q[m] = sonuc
    return q


# ---------------------------------------------------------------- 1) özellik başına
def ozellik_farki(XA: pd.DataFrame, XB: pd.DataFrame, y: np.ndarray, en_az: int = 10) -> pd.DataFrame:
    """Her özellik ve sınıf için B − A eşleştirilmiş Wilcoxon testi + BH düzeltmesi.

    Yalnızca o sınıfta en az `en_az` APK'da farkı sıfır olmayan özellikler test edilir (geri kalanı bilgi taşımaz).
    """
    satirlar = []
    for sinif, ad in ((1, "zararli"), (0, "iyi")):
        a, b = XA[y == sinif], XB[y == sinif]
        for c in XA.columns:
            d = (b[c] - a[c]).to_numpy()
            if (d != 0).sum() < en_az:
                continue
            p = float(stats.wilcoxon(b[c], a[c]).pvalue)
            satirlar.append(
                {
                    "sinif": ad,
                    "ozellik": c,
                    "n_farkli": int((d != 0).sum()),
                    "medyan_fark": float(np.median(d)),
                    "ort_fark": float(d.mean()),
                    "B_fazla_orani": float((d > 0).mean()),
                    "p": p,
                }
            )
    df = pd.DataFrame(satirlar)
    if df.empty:
        return df
    df["q"] = np.nan
    for ad in df["sinif"].unique():
        m = df["sinif"] == ad
        df.loc[m, "q"] = bh_duzelt(df.loc[m, "p"].to_numpy())
    return df.sort_values(["sinif", "q", "p"]).reset_index(drop=True)


# ---------------------------------------------------------------- 2) çökme asimetrisi
def cokme_asimetrisi(kosular: pd.DataFrame) -> pd.DataFrame:
    """`kosular`: sha256, ortam, durum, etiket (tekrar 0). 'basarili' dışındaki her durum "çalışmadı" sayılır.

    Sınıf başına: A_calisti_B_degil, B_calisti_A_degil ve bu iki sayının eşit olduğu hipotezine kesin binom
    testi (McNemar'ın kesin hâli). Kaçamak zararlı gerçekçi B'de daha çok çalışıyorsa B_calisti_A_degil büyür.
    """
    tablo = kosular.pivot_table(index=["sha256", "etiket"], columns="ortam", values="durum", aggfunc="first")
    tablo = tablo.dropna(subset=[c for c in ("A", "B") if c in tablo.columns]).reset_index()
    satirlar = []
    for etiket, g in tablo.groupby("etiket"):
        a_ok, b_ok = g["A"] == "basarili", g["B"] == "basarili"
        n10, n01 = int((a_ok & ~b_ok).sum()), int((~a_ok & b_ok).sum())
        p = float(stats.binomtest(n01, n10 + n01).pvalue) if n10 + n01 else 1.0
        satirlar.append(
            {
                "sinif": etiket,
                "n": len(g),
                "ikisi_de_calisti": int((a_ok & b_ok).sum()),
                "A_calisti_B_degil": n10,
                "B_calisti_A_degil": n01,
                "ikisi_de_calismadi": int((~a_ok & ~b_ok).sum()),
                "p_binom": p,
            }
        )
    return pd.DataFrame(satirlar)


# ---------------------------------------------------------------- 3) örnek başına skor
def jaccard(x: np.ndarray, y: np.ndarray) -> float:
    a, b = x > 0, y > 0
    birlesim = (a | b).sum()
    return 0.0 if birlesim == 0 else float(1 - (a & b).sum() / birlesim)


def kacinma_skoru(A: list[np.ndarray], B: list[np.ndarray]) -> dict[str, float]:
    """Bir APK'nın A ve B tekrarlarından Disarm skoru."""
    cap_A = max((jaccard(x, y) for x, y in itertools.combinations(A, 2)), default=np.nan)
    cap_B = max((jaccard(x, y) for x, y in itertools.combinations(B, 2)), default=np.nan)
    arasi = float(np.mean([jaccard(a, b) for a in A for b in B]))
    return {"cap_A": cap_A, "cap_B": cap_B, "arasi": arasi, "E": arasi - max(cap_A, cap_B)}


def ornek_skorlari(df: pd.DataFrame, min_tekrar: int = 2) -> pd.DataFrame:
    """`df`: sha256, ortam, tekrar, ozellikler, etiket, aile (yalnızca başarılı koşular, bütün tekrarlar)."""
    df = df.reset_index(drop=True)
    X = vektorlestir(df).to_numpy()
    satirlar = []
    for sha, g in df.groupby("sha256"):
        A = [X[i] for i in g.index[g["ortam"] == "A"]]
        B = [X[i] for i in g.index[g["ortam"] == "B"]]
        if len(A) < min_tekrar or len(B) < min_tekrar:
            continue
        satirlar.append(
            {
                "sha256": sha,
                "etiket": g["etiket"].iloc[0],
                "aile": g["aile"].iloc[0],
                "nA": len(A),
                "nB": len(B),
            }
            | kacinma_skoru(A, B)
        )
    return pd.DataFrame(satirlar)


def skor_ozeti(s: pd.DataFrame) -> pd.DataFrame:
    if s.empty:
        return s
    satirlar = []
    for etiket, g in s.groupby("etiket"):
        satirlar.append(
            {
                "sinif": etiket,
                "n": len(g),
                "E_medyan": float(g["E"].median()),
                "E_gt_0_orani": float((g["E"] > 0).mean()),
                "E_gt_0_sayisi": int((g["E"] > 0).sum()),
                "cap_medyan": float(np.nanmedian(np.maximum(g["cap_A"], g["cap_B"]))),
                "arasi_medyan": float(g["arasi"].median()),
            }
        )
    ozet = pd.DataFrame(satirlar)
    z, i = s[s.etiket == "zararli"], s[s.etiket == "iyi"]
    if len(z) and len(i):
        tablo = [[int((z.E > 0).sum()), int((z.E <= 0).sum())], [int((i.E > 0).sum()), int((i.E <= 0).sum())]]
        ozet["p_fisher_zararli_vs_iyi"] = float(stats.fisher_exact(tablo).pvalue)
        ozet["auc_E"] = float(roc_auc_score((s.etiket == "zararli").astype(int), s["E"]))
    return ozet


# ---------------------------------------------------------------- rapor
def run(cikti: Path) -> Path:
    from sqlalchemy import text

    from ..db.oturum import motor
    from .veri import veri_kur

    cikti.mkdir(parents=True, exist_ok=True)
    metin = ["# Kaçınma analizi (örnek ve özellik başına)\n"]

    v = veri_kur()  # tekrar 0, iki ortamda da başarılı
    y = v.meta["y"].to_numpy()
    of = ozellik_farki(v.XA, v.XB, y)
    of.to_csv(cikti / "1_ozellik_farki.csv", index=False)
    anlamli = of[of["q"] < 0.05] if len(of) else of
    metin += [
        f"## 1) Özellik başına B − A (tekrar 0, {len(y)} APK)\n",
        "Eşleştirilmiş Wilcoxon, sınıf başına; `q` = Benjamini–Hochberg düzeltilmiş p. "
        "`B_fazla_orani` > 0,5: davranış B'de daha sık/fazla.\n",
        f"Test edilen: {len(of)} (özellik × sınıf). q < 0,05 olan: "
        f"zararlı {int((anlamli.sinif == 'zararli').sum())}, iyi huylu {int((anlamli.sinif == 'iyi').sum())}.\n",
        (anlamli.groupby("sinif").head(15).round(4).to_markdown(index=False) if len(anlamli) else "_Yok._"),
    ]

    with motor().connect() as c:
        kosular = pd.read_sql(
            text(
                "SELECT k.sha256, k.ortam, k.durum, a.etiket FROM kosu k JOIN apk a ON a.sha256=k.sha256 "
                "WHERE k.tekrar=0 AND k.sure_hedef=180"
            ),
            c,
        )
        tum = pd.read_sql(
            text(
                "SELECT k.sha256, k.ortam, k.tekrar, k.ozellikler, a.etiket, a.aile FROM kosu k "
                "JOIN apk a ON a.sha256=k.sha256 WHERE k.sure_hedef=180 AND k.durum='basarili' "
                "AND k.ozellikler IS NOT NULL"
            ),
            c,
        )
    ca = cokme_asimetrisi(kosular)
    ca.to_csv(cikti / "2_cokme_asimetrisi.csv", index=False)
    metin += [
        "\n## 2) Çökme asimetrisi (tekrar 0)\n",
        "'basarili' dışı her durum (eksik: uygulama çöktü/yeniden başladı; basarisiz) çalışmadı sayılır. "
        "`p_binom`: A_calisti_B_degil = B_calisti_A_degil hipotezi.\n",
        ca.round(4).to_markdown(index=False) if len(ca) else "_Yok._",
    ]

    skor = ornek_skorlari(tum)
    if len(skor):
        skor.to_csv(cikti / "3_ornek_skorlari.csv", index=False)
        oz = skor_ozeti(skor)
        oz.to_csv(cikti / "4_skor_ozeti.csv", index=False)
        metin += [
            "\n## 3) Örnek başına kaçınma skoru (Disarm)\n",
            "E = ortamlar arası ortalama Jaccard mesafesi − max(A içi çap, B içi çap). "
            "E > 0: ortam farkı, aynı ortamın kendi tekrarları arasındaki en büyük farkı aşıyor.\n",
            oz.round(4).to_markdown(index=False),
            "\nE > 0 olan zararlılar (aileye göre):\n",
            skor[(skor.E > 0) & (skor.etiket == "zararli")]["aile"]
            .value_counts()
            .to_frame("sayi")
            .to_markdown(),
        ]
    else:
        metin += [
            "\n## 3) Örnek başına kaçınma skoru\n",
            "_Tekrarlı koşu yok (her APK her ortamda en az 2 kez gerekir). `TEKRAR_SAYISI=3` ile yeni kampanya._",
        ]
    yol = cikti / "kacinma_rapor.md"
    yol.write_text("\n".join(metin) + "\n", encoding="utf-8")
    return yol

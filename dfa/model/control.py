"""Kontrol karşılaştırması: B'nin gerçekçilik katmanları A–B farkını (D) değiştiriyor mu?

Aynı APK'lar iki kez koşulmuştur:
  * "açık"  = v2 kampanyası (B'de bütün gerçekçilik katmanları açık)
  * "kapalı" = v2k kontrol kampanyası (`B_KATMANLAR=yok`; B, v1 düzeyinde)

A ortamı iki kampanyada da aynıdır. Bu yüzden A(açık) ile A(kapalı) arasındaki fark, aynı ortamın aynı APK'yı
iki kez koşmasından gelen DOĞAL GÜRÜLTÜDÜR. Bu, A–B farkını değerlendirmek için bir ölçü çubuğu verir.

Sorular ve ölçütler (sonuca bakılmadan sabitlendi):
  1. Büyüklük: APK başına ortalama |B − A| (açık / kapalı) ve gürültü |A_açık − A_kapalı|.
     Katmanlar farkı büyütüyor mu? (eşleştirilmiş Wilcoxon, açık vs kapalı)
  2. Ayırt edicilik: |B − A| tek başına zararlıyı iyi huyludan ayırıyor mu? (ROC-AUC, açık vs kapalı)
  3. Sınıflandırma: D, B ve A+D özellik kümeleriyle model; açık vs kapalı aynı bölmelerde,
     Nadeau–Bengio düzeltmeli eşleştirilmiş test. A(açık) vs A(kapalı) yalnızca gürültü kontrolüdür.

Örneklem küçüktür (~100 APK); "anlamlı değil" sonucu "etki yok" değil, "bu örneklemle gösterilemedi" demektir.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

from .evaluation import FoldScores, corrected_resampled_ttest, repeated_group_cv
from .veri import _grup, vektorlestir

log = logging.getLogger(__name__)

KAMPANYALAR = ("acik", "kapali")
TEST_METRICS = ("mcc", "f1", "pr_auc")


@dataclass
class KontrolVerisi:
    meta: pd.DataFrame  # sha256, etiket, aile, grup_id, y
    X: dict[tuple[str, str], pd.DataFrame]  # (kampanya, ortam) -> özellikler; satırlar meta ile hizalı
    sutun_grubu: dict[str, str]

    def kume(self, kampanya: str, ad: str) -> pd.DataFrame:
        A, B = self.X[(kampanya, "A")], self.X[(kampanya, "B")]
        par = {"A": A.add_prefix("A__"), "B": B.add_prefix("B__"), "D": (B - A).add_prefix("D__")}
        return pd.concat([par[p] for p in ad.split("+")], axis=1)


def hizala(df: pd.DataFrame, min_belge: int = 5) -> KontrolVerisi:
    """İki kampanyanın başarılı koşularını (sütun `kampanya`) ortak sözlükle vektörleştirir ve hizalar.

    Yalnızca dört koşusu da (açık A/B, kapalı A/B) başarılı olan APK'lar kalır.
    """
    X = vektorlestir(df.reset_index(drop=True), min_belge=min_belge)
    X.index = pd.MultiIndex.from_arrays(
        [df["sha256"].to_numpy(), df["kampanya"].to_numpy(), df["ortam"].to_numpy()]
    )
    X = X[~X.index.duplicated(keep="first")]
    shalar = None
    for k in KAMPANYALAR:
        for o in ("A", "B"):
            s = set(X.xs((k, o), level=(1, 2)).index)
            shalar = s if shalar is None else shalar & s
    ortak = sorted(shalar or [])
    parca: dict[tuple[str, str], pd.DataFrame] = {
        (k, o): pd.DataFrame(X.xs((k, o), level=(1, 2)).loc[ortak]).reset_index(drop=True)
        for k in KAMPANYALAR
        for o in "AB"
    }
    meta = (
        df[df["kampanya"] == "acik"]
        .drop_duplicates("sha256")
        .set_index("sha256")
        .loc[ortak, ["etiket", "aile", "grup_id"]]
        .reset_index()
    )
    meta["y"] = (meta["etiket"] == "zararli").astype(int)
    return KontrolVerisi(meta=meta, X=parca, sutun_grubu={c: _grup(c) for c in X.columns})


def buyukluk(v: KontrolVerisi) -> tuple[pd.DataFrame, pd.DataFrame]:
    """APK başına ortalama mutlak fark (tüm özellikler ve gruplar) ve özet testler."""
    satirlar: list[dict[str, object]] = []
    for grup in ("hepsi", "sc", "api", "ag"):
        sut = [c for c in v.sutun_grubu if grup == "hepsi" or v.sutun_grubu[c] == grup]
        if not sut:
            continue

        def ort(a: pd.DataFrame, b: pd.DataFrame, sut: list[str] = sut) -> np.ndarray:
            return (b[sut] - a[sut]).abs().mean(axis=1).to_numpy()

        d_acik = ort(v.X[("acik", "A")], v.X[("acik", "B")])
        d_kapali = ort(v.X[("kapali", "A")], v.X[("kapali", "B")])
        gurultu = ort(v.X[("kapali", "A")], v.X[("acik", "A")])
        for i, sha in enumerate(v.meta["sha256"]):
            satirlar.append(
                {
                    "sha256": sha,
                    "grup": grup,
                    "y": int(v.meta["y"].iloc[i]),
                    "d_acik": d_acik[i],
                    "d_kapali": d_kapali[i],
                    "gurultu_A": gurultu[i],
                }
            )
    apk = pd.DataFrame(satirlar)
    ozet = []
    for grup_adi, g in apk.groupby("grup", sort=False):
        y = g["y"].to_numpy()
        m_acik, m_kapali, gur = (float(g[k].mean()) for k in ("d_acik", "d_kapali", "gurultu_A"))
        fark = g["d_acik"] - g["d_kapali"]
        iki_sinif = 0 < y.sum() < len(y)
        ozet.append(
            {
                "grup": str(grup_adi),
                "n": len(g),
                "d_acik_ort": m_acik,
                "d_kapali_ort": m_kapali,
                "gurultu_A_ort": gur,
                "oran_acik": m_acik / gur if gur else np.nan,
                "oran_kapali": m_kapali / gur if gur else np.nan,
                "p_acik_vs_kapali": float(stats.wilcoxon(g["d_acik"], g["d_kapali"]).pvalue)
                if (fark != 0).any()
                else 1.0,
                "auc_d_acik": float(roc_auc_score(y, g["d_acik"])) if iki_sinif else np.nan,
                "auc_d_kapali": float(roc_auc_score(y, g["d_kapali"])) if iki_sinif else np.nan,
            }
        )
    return apk, pd.DataFrame(ozet)


def siniflandirma(
    v: KontrolVerisi, model, seeds: Sequence[int] = (1, 2, 3, 4, 5)
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aynı bölmelerde açık ve kapalı kampanyanın özellik kümelerini karşılaştırır."""
    y = v.meta["y"].to_numpy()
    g = v.meta["grup_id"].to_numpy()
    skor: dict[str, FoldScores] = {}
    for kume in ("A", "B", "D", "A+D"):
        for k in KAMPANYALAR:
            skor[f"{kume}|{k}"] = repeated_group_cv(v.kume(k, kume), y, g, model, seeds=seeds)
    ozet = pd.DataFrame(
        [
            {"kume": ad.split("|")[0], "kampanya": ad.split("|")[1], **{m: s.mean(m) for m in TEST_METRICS}}
            for ad, s in skor.items()
        ]
    )
    testler = []
    for kume in ("A", "B", "D", "A+D"):
        for m in TEST_METRICS:
            t = corrected_resampled_ttest(skor[f"{kume}|kapali"], skor[f"{kume}|acik"], m)
            testler.append(
                {
                    "kume": kume,
                    "metrik": m,
                    "kapali": t.mean_a,
                    "acik": t.mean_b,
                    "fark": t.mean_diff,
                    "ci95_alt": t.ci_low,
                    "ci95_ust": t.ci_high,
                    "p": t.p_value,
                }
            )
    return ozet, pd.DataFrame(testler)


def rapor_yaz(
    v: KontrolVerisi,
    apk: pd.DataFrame,
    ozet: pd.DataFrame,
    sk: pd.DataFrame,
    testler: pd.DataFrame,
    cikti: Path,
) -> Path:
    cikti.mkdir(parents=True, exist_ok=True)
    apk.to_csv(cikti / "1_apk_buyukluk.csv", index=False)
    ozet.to_csv(cikti / "2_buyukluk_ozet.csv", index=False)
    sk.to_csv(cikti / "3_siniflandirma.csv", index=False)
    testler.to_csv(cikti / "4_testler.csv", index=False)
    n, nz = len(v.meta), int(v.meta["y"].sum())
    metin = [
        "# Kontrol karşılaştırması: B katmanları açık (v2) vs kapalı (v2k)\n",
        f"Aynı {n} APK ({nz} zararlı, {n - nz} iyi huylu), dört koşusu da başarılı olanlar. "
        "A ortamı iki kampanyada aynıdır; |A_açık − A_kapalı| doğal tekrar gürültüsüdür.\n",
        "## 1) A–B farkının büyüklüğü (APK başına ortalama |fark|, log ölçeği)\n",
        "`oran` = A–B farkı / doğal gürültü (1'e yakınsa fark gürültü düzeyinde). "
        "`p_acik_vs_kapali`: eşleştirilmiş Wilcoxon. `auc_*`: farkın büyüklüğü tek başına zararlıyı ne kadar ayırıyor.\n",
        ozet.round(4).to_markdown(index=False),
        "\n## 2) Sınıflandırma (5 tohum × 5 parça, aynı bölmeler)\n",
        sk.round(4).to_markdown(index=False),
        "\n## 3) Açık − kapalı (Nadeau–Bengio düzeltmeli)\n\n"
        "`fark` > 0: katmanlar açıkken daha iyi. A satırı yalnızca gürültü kontrolüdür (A iki kampanyada aynı ortam).\n",
        testler.round(4).to_markdown(index=False),
        "",
    ]
    yol = cikti / "kontrol_rapor.md"
    yol.write_text("\n".join(metin), encoding="utf-8")
    return yol


def kosulari_oku_url(url: str, kampanya: str) -> pd.DataFrame:
    from sqlalchemy import create_engine, text

    sql = text(
        """SELECT k.sha256, k.ortam, k.ozellikler, a.etiket, a.aile, a.grup_id
        FROM kosu k JOIN apk a ON a.sha256 = k.sha256
        WHERE k.tekrar = 0 AND k.sure_hedef = 180 AND k.ozellikler IS NOT NULL AND k.durum = 'basarili'"""
    )
    with create_engine(url).connect() as c:
        df = pd.read_sql(sql, c)
    return df.assign(kampanya=kampanya)


def run(acik_url: str, kapali_url: str, cikti: Path, seeds: Sequence[int] = (1, 2, 3, 4, 5)) -> Path:
    from .egitim import modeller

    kapali = kosulari_oku_url(kapali_url, "kapali")
    acik = kosulari_oku_url(acik_url, "acik")
    acik = acik[acik["sha256"].isin(set(kapali["sha256"]))]
    if kapali.empty or acik.empty:
        raise SystemExit("Karşılaştırılacak koşu yok. Önce iki kampanyada da `dfa ozellik-cikar` çalıştırın.")
    v = hizala(pd.concat([acik, kapali], ignore_index=True))
    log.info("Ortak APK: %d (zararlı %d)", len(v.meta), int(v.meta["y"].sum()))
    apk, ozet = buyukluk(v)
    tum = modeller()
    model = tum.get("LightGBM", tum["HistGB"])
    sk, testler = siniflandirma(v, model, seeds)
    return rapor_yaz(v, apk, ozet, sk, testler, cikti)

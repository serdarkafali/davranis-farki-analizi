"""v4 rapor tabloları ve grafikleri; veritabanı ya da emülatör gerektirmez.

Girdi: sonuclar/v4/veri/ (özellikler + manifest). Çıktı: sonuclar/v4/rapor/.
Çalıştırma: python scripts/v4_rapor.py
"""

from __future__ import annotations

import gzip
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import confusion_matrix

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

import dfa.model.veri as veri  # noqa: E402
from dfa.dataset.families import normalize_families  # noqa: E402
from dfa.dataset.manifest import Manifest  # noqa: E402
from dfa.db.yukle import HERKESE_ACIK_SERTIFIKALAR, _BirlesimBul  # noqa: E402
from dfa.model.egitim import modeller, shap_analizi  # noqa: E402
from dfa.model.evaluation import leave_family_out, out_of_fold, repeated_group_cv  # noqa: E402
from dfa.model.reliability import paired_tests, summarize  # noqa: E402
from dfa.report import tables  # noqa: E402

VERI, CIKTI = KOK / "sonuclar/v4/veri", KOK / "sonuclar/v4/rapor"
log = logging.getLogger("v4")
TOHUM = (1, 2, 3)  # 3 tohum x 5 parça = 15 ölçüm
MODELLER = ("LightGBM", "HistGB", "RandomForest")


def oku(ad: str) -> dict:
    with gzip.open(VERI / ad, "rt", encoding="utf-8") as f:
        return {(o["sha256"], o["ortam"]): o["ozellikler"] for o in map(json.loads, f)}


def gruplar(satirlar) -> dict[str, str]:
    bb = _BirlesimBul()
    for s in satirlar:
        bb.birlestir("sha:" + s.sha256, "pkt:" + s.paket)
        if s.sertifika_sha256 and s.sertifika_sha256 not in HERKESE_ACIK_SERTIFIKALAR:
            bb.birlestir("sha:" + s.sha256, "crt:" + s.sertifika_sha256)
    return {s.sha256: bb.bul("sha:" + s.sha256) for s in satirlar}


def satir(y, pred) -> dict:
    tn, fp, fn, tp = (int(x) for x in confusion_matrix(y, pred).ravel())
    return {
        "accuracy": (tp + tn) / len(y),
        "precision": tp / (tp + fp),
        "recall": tp / (tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn),
        "yanlis_alarm": fp / (fp + tn),
        "TN": tn,
        "FP": fp,
        "FN": fn,
        "TP": tp,
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    CIKTI.mkdir(parents=True, exist_ok=True)
    m = Manifest(VERI / "manifest_v4.csv").satirlar()
    bilgi, grup = {s.sha256: s for s in m}, gruplar(m)
    ilk, ikinci = oku("ozellikler_tur1.jsonl.gz"), oku("ozellikler_yeniden.jsonl.gz")

    def tablo(o: dict) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "sha256": s,
                    "ortam": e,
                    "ozellikler": x,
                    "etiket": bilgi[s].etiket,
                    "aile": bilgi[s].aile,
                    "paket": bilgi[s].paket,
                    "worker": "pc",
                    "grup_id": grup[s],
                }
                for (s, e), x in o.items()
            ]
        )

    veri.kosulari_oku = lambda *a, **k: tablo(ilk)
    v = veri.veri_kur()
    y, g = v.meta["y"].to_numpy(), v.meta["grup_id"].to_numpy()
    lgbm = clone(modeller()["LightGBM"])

    df = pd.DataFrame([vars(s) for s in m])
    tables.sdk_ozeti(df).to_csv(CIKTI / "1_sdk.csv", index=False)
    tables.kaynak_tablosu(df).to_csv(CIKTI / "1_kaynak.csv")
    df["aile"] = normalize_families(df["aile"])
    df["kullanilabilir"] = df["sha256"].isin(set(v.meta["sha256"]))
    df.groupby(["etiket", "aile"])["kullanilabilir"].agg(
        secilen="size", kullanilabilir="sum"
    ).reset_index().sort_values(["etiket", "secilen"], ascending=False).to_csv(
        CIKTI / "1_aileler.csv", index=False
    )

    kume = {k: v.kume(k) for k in ("A", "B", "A+B", "D", "A+D")}
    tables.egitim_egrileri(kume["A+D"], y, g, CIKTI).to_csv(CIKTI / "7_egitim.csv", index=False)
    tables.oof_grafikleri({k: kume[k] for k in ("A", "B", "A+D")}, y, g, lgbm, CIKTI).to_csv(
        CIKTI / "7_oof.csv", index=False
    )
    tables.ogrenme_egrisi(kume["A+D"], y, g, lgbm, CIKTI).to_csv(CIKTI / "7_ogrenme.csv", index=False)
    t, s = tables.erken_durdurma(kume["A+D"], y, g, seeds=(1, 2))
    t.to_csv(CIKTI / "7_erken_durdurma.csv", index=False)
    s.to_csv(CIKTI / "7_erken_durdurma_iterasyon.csv", index=False)
    tables.sensor_grafigi(CIKTI)
    shap_analizi(kume["A+D"], y, clone(lgbm), CIKTI, "A+D")
    log.info("grafikler bitti")
    skor = {k: repeated_group_cv(X, y, g, lgbm, seeds=TOHUM) for k, X in kume.items()}
    summarize(skor).round(4).to_csv(CIKTI / "2_kumeler.csv", index=False)
    paired_tests(skor).round(4).to_csv(CIKTI / "2_testler.csv", index=False)
    log.info("kümeler bitti")

    satirlar = []
    for ad, X in kume.items():
        for mad in MODELLER:
            mm = modeller()[mad]
            pred, _ = out_of_fold(X, y, g, clone(mm))
            satirlar.append({"kume": ad, "model": mad} | satir(y, pred))
    pd.DataFrame(satirlar).round(4).sort_values("f1", ascending=False).to_csv(
        CIKTI / "3_kume_model.csv", index=False
    )
    log.info("modeller bitti")

    pred, _ = out_of_fold(kume["A"], y, g, lgbm)
    kaynak = np.array([bilgi[s].kaynak for s in v.meta["sha256"]])
    pd.DataFrame(
        [
            {
                "kaynak": k,
                "apk": int(((kaynak == k) & (y == 0)).sum()),
                "yanlis_alarm": pred[(kaynak == k) & (y == 0)].mean(),
            }
            for k in ("fdroid", "apkpure")
        ]
    ).round(4).to_csv(CIKTI / "4_kaynak_yanliligi.csv", index=False)
    lfo = leave_family_out(kume["A"], y, g, v.meta["aile"].to_numpy(), lgbm)
    lfo.round(4).to_csv(CIKTI / "4_aile_disarida.csv", index=False)

    abl = []
    for grup_ad in ("", "sc", "api", "ag"):
        for k in ("A", "D"):
            X = kume[k]
            tut = [c for c in X.columns if not grup_ad or v.sutun_grubu.get(c.split("__", 1)[-1]) != grup_ad]
            r = repeated_group_cv(X[tut], y, g, lgbm, seeds=(1,))
            abl.append(
                {
                    "cikarilan": grup_ad or "(yok)",
                    "kume": k,
                    "ozellik": len(tut),
                    "f1": r.mean("f1"),
                    "mcc": r.mean("mcc"),
                }
            )
    pd.DataFrame(abl).round(4).to_csv(CIKTI / "5_ablation.csv", index=False)
    log.info("ablation bitti")

    # Gürültü kontrolü: aynı ortamın iki koşusu
    ortak = [s for s in v.meta["sha256"] if all((s, o) in ikinci for o in "AB")]
    hepsi = pd.DataFrame(
        [{"ozellikler": k[(s, o)], "ortam": o} for s in ortak for k in (ilk, ikinci) for o in "AB"]
    )
    Z = veri.vektorlestir(hepsi)
    A0, B0, A1 = (Z.iloc[i::4].reset_index(drop=True) for i in range(3))
    yk = np.array([bilgi[s].etiket == "zararli" for s in ortak]).astype(int)
    gk = np.array([grup[s] for s in ortak])
    gur = {"D = B - A (aynı an)": B0 - A0, "A - A (iki koşu)": A1 - A0}
    sg = {k: repeated_group_cv(X, yk, gk, lgbm, seeds=TOHUM) for k, X in gur.items()}
    ozet = summarize(sg)[["feature_set", "f1_mean", "mcc_mean", "pr_auc_mean"]]
    ozet["apk"], ozet["zararli"] = len(ortak), int(yk.sum())
    ozet.round(4).to_csv(CIKTI / "6_gurultu_kontrolu.csv", index=False)
    paired_tests(sg, [tuple(reversed(list(gur)))]).round(4).to_csv(CIKTI / "6_gurultu_testi.csv", index=False)
    log.info("gürültü bitti")

    log.info("bitti: %d APK, %d zararlı", len(y), y.sum())


if __name__ == "__main__":
    main()

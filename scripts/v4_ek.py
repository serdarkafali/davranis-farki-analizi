# ruff: noqa: E402
"""Rapor ekleri: statik bilgi ile dinamik kayıt karşılaştırması ve algoritma süreleri. Çalıştırma: python scripts/v4_ek.py"""

import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import numpy as np
import pandas as pd
import v4_rapor as r
from sklearn.base import clone
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold

v_ = r.veri
m = r.Manifest(r.VERI / "manifest_v4.csv").satirlar()
b = {s.sha256: s for s in m}
g_ = r.gruplar(m)
ilk = r.oku("ozellikler_tur1.jsonl.gz")
v_.kosulari_oku = lambda *a, **k: pd.DataFrame(
    [
        dict(
            sha256=s,
            ortam=e,
            ozellikler=x,
            etiket=b[s].etiket,
            aile=b[s].aile,
            paket=b[s].paket,
            worker="p",
            grup_id=g_[s],
        )
        for (s, e), x in ilk.items()
    ]
)
v = v_.veri_kur()
y = v.meta.y.to_numpy()
g = v.meta.grup_id.to_numpy()
A = v.kume("A")
S = pd.DataFrame(
    [
        dict(
            min_sdk=b[s].min_sdk,
            target_sdk=b[s].target_sdk,
            boyut=np.log1p(b[s].boyut),
            izin=b[s].izin_sayisi,
            internet=b[s].internet_izni,
            x86="x86" in b[s].abiler,
            arm="arm" in b[s].abiler,
        )
        for s in v.meta.sha256
    ]
).astype(float)
L = r.modeller()["LightGBM"]
K = {"Yalnız statik (7 bilgi)": S, "Yalnız dinamik (A)": A, "Statik + dinamik": pd.concat([S, A], axis=1)}
sk = {k: r.repeated_group_cv(X, y, g, L, seeds=(1, 2)) for k, X in K.items()}
o = r.summarize(sk)[["feature_set", "f1_mean", "f1_std", "mcc_mean", "pr_auc_mean"]]
print(o.to_string())
o.round(4).to_csv(r.CIKTI / "8_statik_dinamik.csv", index=False)
t = r.paired_tests(
    sk,
    [
        ("Yalnız statik (7 bilgi)", "Statik + dinamik"),
        ("Yalnız dinamik (A)", "Statik + dinamik"),
        ("Yalnız statik (7 bilgi)", "Yalnız dinamik (A)"),
    ],
)
print(t[t.metric != "pr_auc"].to_string())
t.round(4).to_csv(r.CIKTI / "8_statik_dinamik_test.csv", index=False)
tr, te = next(StratifiedGroupKFold(5, shuffle=True, random_state=1).split(A, y, g))
R = []
for ad in ("LightGBM", "XGBoost", "HistGB", "RandomForest"):
    if ad not in r.modeller():
        print("yok", ad, list(r.modeller()))
        continue
    q = clone(r.modeller()[ad])
    q.fit(A.iloc[tr], y[tr])
    t0 = time.perf_counter()
    q = clone(r.modeller()[ad]).fit(A.iloc[tr], y[tr])
    t1 = time.perf_counter()
    p = q.predict(A.iloc[te])
    t2 = time.perf_counter()
    R.append(
        dict(
            model=ad,
            egitim_apk=len(tr),
            test_apk=len(te),
            egitim_sn=t1 - t0,
            test_ms=1000 * (t2 - t1),
            test_f1=f1_score(y[te], p),
        )
    )
d = pd.DataFrame(R).round(3)
print(d)
d.to_csv(r.CIKTI / "8_sureler.csv", index=False)

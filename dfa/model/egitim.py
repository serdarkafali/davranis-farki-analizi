"""Model eğitimi, değerlendirme ve deneyler.

Doğrulama: StratifiedGroupKFold(5) -> aynı grup (aynı paket/imza) train ve test'e asla bölünmez (10. madde).
Metrikler: Accuracy, Precision, Recall, F1, Confusion Matrix (11. madde) + ROC-AUC.

Deneyler (her biri sonuclar/ klasörüne tablo ve grafik yazar):
  1) Özellik kümesi karşılaştırması: A (klasik emülatör) | B | A+B | D | A+D (önerilen)
  2) Algoritma karşılaştırması: LR, RF, ExtraTrees, HistGB, XGBoost, LightGBM (kuruluysa)
  3) Eşik ayarı: her dış katlamada, sadece eğitim verisi üzerinde iç çapraz doğrulamayla F1'i
     en yüksek yapan eşik seçilir (test verisi eşik seçimine hiç karışmaz)
  4) Fark kalibrasyonu: D'den, eğitimdeki iyi huyluların medyan farkı çıkarılır. İki ortam
     arasındaki SİSTEMATİK fark (her uygulamada görülen) böylece sıfırlanır; kalan fark uygulamaya özgüdür.
  5) Ablation: sc / api / ag gruplarının her biri çıkarılarak katkı ölçülür
  6) 6 sınıf: en kalabalık 5 aile + iyi huylu
  7) SHAP: hangi farklar karar verdiriyor
"""

from __future__ import annotations

import json
import logging
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..config import ayarlar
from .veri import GRUPLAR, Veri, veri_kur

log = logging.getLogger(__name__)
warnings.filterwarnings("ignore")
TOHUM = 440


def modeller() -> dict:
    m = {
        "LojistikRegresyon": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=3000, C=0.5, class_weight="balanced")
        ),
        "RandomForest": RandomForestClassifier(
            n_estimators=400, class_weight="balanced_subsample", n_jobs=-1, random_state=TOHUM
        ),
        "ExtraTrees": ExtraTreesClassifier(
            n_estimators=400, class_weight="balanced", n_jobs=-1, random_state=TOHUM
        ),
        "HistGB": HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.06, class_weight="balanced", random_state=TOHUM
        ),
    }
    try:
        from xgboost import XGBClassifier

        m["XGBoost"] = XGBClassifier(
            n_estimators=400,
            max_depth=6,
            learning_rate=0.06,
            subsample=0.9,
            colsample_bytree=0.7,
            eval_metric="logloss",
            n_jobs=-1,
            random_state=TOHUM,
        )
    except ImportError:
        pass
    try:
        from lightgbm import LGBMClassifier

        m["LightGBM"] = LGBMClassifier(
            n_estimators=400,
            learning_rate=0.05,
            num_leaves=31,
            subsample=0.9,
            colsample_bytree=0.7,
            class_weight="balanced",
            verbose=-1,
            random_state=TOHUM,
        )
    except ImportError:
        pass
    return m


def _katlamalar(y, gruplar, n=5):
    return list(
        StratifiedGroupKFold(n_splits=n, shuffle=True, random_state=TOHUM).split(np.zeros(len(y)), y, gruplar)
    )


def _kalibre(X: pd.DataFrame, egitim_idx, y) -> pd.DataFrame:
    """D__ sütunlarından eğitimdeki iyi huyluların medyan farkını çıkarır (sızıntısız: sadece eğitim)."""
    d = [c for c in X.columns if c.startswith("D__")]
    if not d:
        return X
    iyi = X.iloc[egitim_idx][y[egitim_idx] == 0]
    X = X.copy()
    X[d] = X[d] - iyi[d].median()
    return X


def _esik_sec(model, X, y, gruplar) -> float:
    """İç çapraz doğrulamayla (sadece eğitim verisi) F1'i en yüksek yapan eşik."""
    olas = np.zeros(len(y))
    for tr, te in _katlamalar(y, gruplar, 3):
        m = clone(model).fit(X.iloc[tr], y[tr])
        olas[te] = m.predict_proba(X.iloc[te])[:, 1]
    p, r, e = precision_recall_curve(y, olas)
    f1 = 2 * p * r / np.clip(p + r, 1e-9, None)
    return float(e[np.argmax(f1[:-1])]) if len(e) else 0.5


@dataclass
class Sonuc:
    kume: str
    model: str
    esik_ayari: bool
    metrikler: dict
    karisiklik: np.ndarray
    olasiliklar: np.ndarray


def ikili_degerlendir(
    X: pd.DataFrame,
    y: np.ndarray,
    gruplar: np.ndarray,
    model,
    esik_ayari: bool = True,
    kalibrasyon: bool = True,
) -> tuple[dict, np.ndarray, np.ndarray]:
    tahmin = np.zeros(len(y), dtype=int)
    olas = np.zeros(len(y))
    for tr, te in _katlamalar(y, gruplar):
        Xk = _kalibre(X, tr, y) if kalibrasyon else X
        esik = _esik_sec(model, Xk.iloc[tr], y[tr], gruplar[tr]) if esik_ayari else 0.5
        m = clone(model).fit(Xk.iloc[tr], y[tr])
        olas[te] = m.predict_proba(Xk.iloc[te])[:, 1]
        tahmin[te] = (olas[te] >= esik).astype(int)
    metr = {
        "accuracy": accuracy_score(y, tahmin),
        "precision": precision_score(y, tahmin, zero_division=0),
        "recall": recall_score(y, tahmin, zero_division=0),
        "f1": f1_score(y, tahmin, zero_division=0),
        "roc_auc": roc_auc_score(y, olas) if len(set(y)) > 1 else float("nan"),
    }
    return metr, confusion_matrix(y, tahmin, labels=[0, 1]), olas


def _karisiklik_ciz(km: np.ndarray, etiketler: list[str], baslik: str, yol) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(1.2 * len(etiketler) + 2.5, 1.0 * len(etiketler) + 2))
    ax.imshow(km, cmap="Blues")
    ax.set_xticks(range(len(etiketler)), etiketler, rotation=35, ha="right")
    ax.set_yticks(range(len(etiketler)), etiketler)
    for i in range(km.shape[0]):
        for j in range(km.shape[1]):
            ax.text(
                j,
                i,
                str(int(km[i, j])),
                ha="center",
                va="center",
                color="white" if km[i, j] > km.max() / 2 else "black",
            )
    ax.set_xlabel("Tahmin")
    ax.set_ylabel("Gerçek")
    ax.set_title(baslik)
    fig.tight_layout()
    fig.savefig(yol, dpi=150)
    plt.close(fig)


# ------------------------------------------------------------------------------------------
def tum_deneyler(hizli: bool = False) -> None:
    ay = ayarlar()
    cikti = ay.sonuc_dir
    cikti.mkdir(parents=True, exist_ok=True)
    v = veri_kur()
    y = v.meta["y"].to_numpy()
    g = v.meta["grup_id"].to_numpy()
    tum_modeller = modeller()
    rapor: list[str] = [
        f"# Deney sonuçları\n\nAPK: {len(y)} (zararlı {y.sum()}, iyi huylu {len(y) - y.sum()}), "
        f"grup sayısı: {len(set(g))}, özellik/ortam: {v.XA.shape[1]}\n"
    ]

    # 1+2) Özellik kümesi x algoritma
    kumeler = ["A", "B", "A+B", "D", "A+D"]
    model_adlari = (
        ["RandomForest", "LightGBM" if "LightGBM" in tum_modeller else "HistGB"]
        if hizli
        else list(tum_modeller)
    )
    satirlar = []
    for kume in kumeler:
        X = v.kume(kume)
        for ad in model_adlari:
            metr, km, _ = ikili_degerlendir(X, y, g, tum_modeller[ad])
            satirlar.append(
                {
                    "kume": kume,
                    "model": ad,
                    **{k: round(val, 4) for k, val in metr.items()},
                    "TN": km[0, 0],
                    "FP": km[0, 1],
                    "FN": km[1, 0],
                    "TP": km[1, 1],
                }
            )
            log.info(
                "%-5s %-18s F1=%.4f Acc=%.4f AUC=%.4f",
                kume,
                ad,
                metr["f1"],
                metr["accuracy"],
                metr["roc_auc"],
            )
    tablo = pd.DataFrame(satirlar).sort_values(["kume", "f1"], ascending=[True, False])
    tablo.to_csv(cikti / "1_kume_model_karsilastirma.csv", index=False)
    rapor += [
        "## 1) Özellik kümesi × algoritma (ikili: zararlı / iyi huylu)\n",
        tablo.to_markdown(index=False),
        "",
    ]

    en_iyi = tablo.sort_values("f1", ascending=False).iloc[0]
    en_iyi_kume, en_iyi_model = en_iyi["kume"], en_iyi["model"]
    model = tum_modeller[en_iyi_model]
    rapor.append(f"**En iyi:** {en_iyi_kume} + {en_iyi_model} (F1={en_iyi['f1']})\n")
    X_best = v.kume(en_iyi_kume)
    metr, km, _ = ikili_degerlendir(X_best, y, g, model)
    _karisiklik_ciz(
        km, ["iyi huylu", "zararlı"], f"{en_iyi_kume} + {en_iyi_model}", cikti / "karisiklik_ikili.png"
    )

    # 3+4) Eşik ayarı ve kalibrasyonun etkisi (A+D ve en iyi model üzerinde)
    X_ad = v.kume("A+D")
    etki = []
    for esik in (False, True):
        for kal in (False, True):
            m, _, _ = ikili_degerlendir(X_ad, y, g, model, esik_ayari=esik, kalibrasyon=kal)
            etki.append(
                {"esik_ayari": esik, "fark_kalibrasyonu": kal, **{k: round(val, 4) for k, val in m.items()}}
            )
    etki_df = pd.DataFrame(etki)
    etki_df.to_csv(cikti / "2_esik_kalibrasyon.csv", index=False)
    rapor += ["## 2) Eşik ayarı ve fark kalibrasyonunun etkisi (A+D)\n", etki_df.to_markdown(index=False), ""]

    # 5) Ablation
    abl = []
    for cikar in (None, *GRUPLAR):
        gruplar = tuple(x for x in GRUPLAR if x != cikar)
        for kume in ("A", "A+D"):
            m, _, _ = ikili_degerlendir(v.kume(kume, gruplar), y, g, model)
            abl.append(
                {
                    "cikarilan_grup": cikar or "(hiçbiri)",
                    "kume": kume,
                    **{k: round(val, 4) for k, val in m.items()},
                }
            )
    for tek in GRUPLAR:
        m, _, _ = ikili_degerlendir(v.kume("D", (tek,)), y, g, model)
        abl.append(
            {"cikarilan_grup": f"sadece {tek}", "kume": "D", **{k: round(val, 4) for k, val in m.items()}}
        )
    abl_df = pd.DataFrame(abl)
    abl_df.to_csv(cikti / "3_ablation.csv", index=False)
    rapor += [
        "## 3) Ablation (sc=sistem çağrısı, api=Frida API+kontrol, ag=ağ)\n",
        abl_df.to_markdown(index=False),
        "",
    ]

    # 6) 6 sınıf
    rapor += cok_sinif(v, model, cikti)

    # Ortam dedektörü, saklanma ve ağ doğrulama
    rapor += ortam_dedektoru(v, cikti)
    rapor += saklanma_analizi(v, cikti)
    rapor += ag_dogrulama(v, cikti)
    rapor += kaynak_kullanimi(cikti)

    # 7) SHAP
    rapor += shap_analizi(X_best, y, model, cikti, en_iyi_kume)

    (cikti / "rapor.md").write_text("\n".join(rapor), encoding="utf-8")
    log.info("Bitti. Sonuçlar: %s", cikti)


def cok_sinif(v: Veri, model, cikti) -> list[str]:
    zararli = v.meta[v.meta.y == 1]
    ust5 = zararli["aile"].value_counts().head(5).index.tolist()
    maske = (v.meta.y == 0) | v.meta["aile"].isin(ust5)
    meta = v.meta[maske].reset_index(drop=True)
    etiket = np.where(meta.y == 0, "iyi huylu", meta["aile"])
    siniflar = ["iyi huylu", *ust5]
    y = np.array([siniflar.index(e) for e in etiket])
    X = v.kume("A+D")[maske.to_numpy()].reset_index(drop=True)
    g = meta["grup_id"].to_numpy()
    tahmin = np.zeros(len(y), dtype=int)
    for tr, te in _katlamalar(y, g):
        Xk = _kalibre(X, tr, (y != 0).astype(int))
        m = clone(model)
        tahmin[te] = m.fit(Xk.iloc[tr], y[tr]).predict(Xk.iloc[te]).astype(int).ravel()
    km = confusion_matrix(y, tahmin, labels=range(len(siniflar)))
    _karisiklik_ciz(km, siniflar, "6 sınıf (5 aile + iyi huylu)", cikti / "karisiklik_6sinif.png")
    metr = {
        "accuracy": accuracy_score(y, tahmin),
        "precision_macro": precision_score(y, tahmin, average="macro", zero_division=0),
        "recall_macro": recall_score(y, tahmin, average="macro", zero_division=0),
        "f1_macro": f1_score(y, tahmin, average="macro", zero_division=0),
    }
    sinif_f1 = f1_score(y, tahmin, average=None, labels=range(len(siniflar)), zero_division=0)
    df = pd.DataFrame(
        {"sinif": siniflar, "f1": np.round(sinif_f1, 4), "ornek": np.bincount(y, minlength=len(siniflar))}
    )
    df.to_csv(cikti / "4_cok_sinif.csv", index=False)
    return [
        "## 4) 6 sınıflı sınıflandırma (A+D)\n",
        json.dumps({k: round(x, 4) for k, x in metr.items()}),
        "",
        df.to_markdown(index=False),
        "",
    ]


def ortam_dedektoru(v: Veri, cikti) -> list[str]:
    """İyi huylu uygulamalarda 'bu kayıt A'dan mı B'den mi?' tahmini.
    Doğruluk ~%50 ise iyi huylular iki ortamda aynı davranıyor; yüksekse ortamın kendisi iz bırakıyor.
    En önemli özellikler = ortamı ele veren (ortam kaynaklı) özellikler."""
    iyi = v.meta.y == 0
    XA, XB = v.XA[iyi.to_numpy()], v.XB[iyi.to_numpy()]
    X = pd.concat([XA, XB], ignore_index=True)
    y = np.r_[np.zeros(len(XA)), np.ones(len(XB))].astype(int)
    g_iyi = v.meta.loc[iyi, "grup_id"].to_numpy()
    g = np.concatenate([g_iyi, g_iyi])  # aynı APK'nın A ve B kaydı aynı grupta
    rf = RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=TOHUM)
    tahmin = np.zeros(len(y), dtype=int)
    for tr, te in _katlamalar(y, g):
        tahmin[te] = clone(rf).fit(X.iloc[tr], y[tr]).predict(X.iloc[te])
    acc = accuracy_score(y, tahmin)
    onem = (
        pd.Series(clone(rf).fit(X, y).feature_importances_, index=X.columns)
        .sort_values(ascending=False)
        .head(20)
    )
    onem.to_csv(cikti / "5_ortam_dedektoru_ozellikler.csv", header=["onem"])
    return [
        "## 5) Ortam dedektörü (sadece iyi huylular: A mı B mi?)\n",
        f"Doğruluk: **{acc:.3f}** (0.5 = iki ortam ayırt edilemiyor). Ortamı en çok ele veren özellikler:\n",
        onem.round(4).to_frame("onem").to_markdown(),
        "",
    ]


def saklanma_analizi(v: Veri, cikti) -> list[str]:
    """Her farkı 'zararlı' saymamak için (5. madde): farklar iyi huyluların fark dağılımına göre ölçeklenir.
    Bir APK'nın api/kontrol/ag farklarının, iyi huyluların %95'lik dilimini aşan sayısı = saklanma skoru.
    Ayrıca: B'de ortaya çıkıp A'da HİÇ görülmeyen hassas API sayısı."""
    D = v.D
    hassas = [c for c in D.columns if v.sutun_grubu[c] in ("api", "ag")]
    iyi = (v.meta.y == 0).to_numpy()
    esik = D.loc[iyi, hassas].abs().quantile(0.95)
    asan = (D[hassas].abs() > esik + 1e-9).sum(axis=1)
    sadece_b = ((v.XA[hassas] == 0) & (v.XB[hassas] > 0)).sum(axis=1)
    kontrol_cols = [c for c in v.XA.columns if c.startswith("kontrol_")]
    kontrol_var = (
        (v.XA[kontrol_cols].sum(axis=1) + v.XB[kontrol_cols].sum(axis=1)) > 0
        if kontrol_cols
        else pd.Series(False, index=v.XA.index)
    )
    df = v.meta[["sha256", "etiket", "aile"]].copy()
    df["saklanma_skoru"] = asan.values
    df["sadece_B_de_hassas_api"] = sadece_b.values
    df["ortam_kontrolu_yapti"] = kontrol_var.values.astype(int)
    df.to_csv(cikti / "6_saklanma_apk.csv", index=False)
    ozet = (
        df.groupby("aile")
        .agg(
            n=("sha256", "size"),
            ort_skor=("saklanma_skoru", "mean"),
            supheli_orani=("saklanma_skoru", lambda s: (s > 0).mean()),
            ortam_kontrolu_orani=("ortam_kontrolu_yapti", "mean"),
            ort_sadece_B=("sadece_B_de_hassas_api", "mean"),
        )
        .round(3)
        .sort_values("n", ascending=False)
    )
    ozet.to_csv(cikti / "6_saklanma_aile.csv")
    return [
        "## 6) Saklanma analizi (iyi huylu %95 dilimine göre)\n",
        "İyi huylularda şüpheli oranı tanım gereği ~%5 olmalı; zararlı aileler bunun belirgin üstündeyse saklanma işareti.\n",
        ozet.head(20).to_markdown(),
        "",
    ]


def ag_dogrulama(v: Veri, cikti) -> list[str]:
    """Hocanın uyarısı: ağ vektörleri doğru mu? İyi huylularda ağ farkı ~0 olmalı."""
    ag = [c for c in v.D.columns if v.sutun_grubu[c] == "ag"]
    if not ag:
        return ["## 7) Ağ doğrulama\n", "Ağ özelliği yok.", ""]
    satir = []
    for c in ag:
        for etiket, m in (("iyi", v.meta.y == 0), ("zararli", v.meta.y == 1)):
            d = v.D.loc[m.to_numpy(), c]
            satir.append(
                {
                    "ozellik": c,
                    "grup": etiket,
                    "ort_mutlak_fark": round(d.abs().mean(), 4),
                    "fark_sifir_orani": round((d.abs() < 1e-9).mean(), 3),
                    "A_ort": round(v.XA.loc[m.to_numpy(), c].mean(), 3),
                    "B_ort": round(v.XB.loc[m.to_numpy(), c].mean(), 3),
                }
            )
    df = pd.DataFrame(satir)
    df.to_csv(cikti / "7_ag_dogrulama.csv", index=False)
    return [
        "## 7) Ağ özelliklerinin doğrulanması\n",
        "İyi huylularda `fark_sifir_orani` yüksek ve `ort_mutlak_fark` düşükse ağ vektörleri ortamdan bağımsız, güvenilir.\n",
        df.to_markdown(index=False),
        "",
    ]


def kaynak_kullanimi(cikti) -> list[str]:
    from .veri import kosulari_oku

    df = kosulari_oku(durumlar=("basarili", "eksik"))
    if df.empty:
        return []
    oz = (
        df.groupby("ortam")
        .agg(
            kosu=("sha256", "size"),
            cpu_ort=("cpu_ort", "mean"),
            ram_maks_mb=("ram_maks_mb", "mean"),
            sure_sn=("sure_sn", "mean"),
        )
        .round(1)
    )
    oz.to_csv(cikti / "8_kaynak.csv")
    return ["## 8) Kaynak kullanımı (emülatör süreci, host tarafı)\n", oz.to_markdown(), ""]


def shap_analizi(X: pd.DataFrame, y, model, cikti, kume: str) -> list[str]:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import shap
    except ImportError:
        return ["## 9) SHAP\n", "shap kurulu değil.", ""]
    agac = (
        model
        if not hasattr(model, "steps")
        else RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=TOHUM)
    )
    m = clone(agac).fit(X, y)
    ornek = X.sample(min(400, len(X)), random_state=TOHUM)
    try:
        degerler = shap.TreeExplainer(m).shap_values(ornek)
    except Exception:
        m = RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=TOHUM).fit(X, y)
        degerler = shap.TreeExplainer(m).shap_values(ornek)
    if isinstance(degerler, list):
        degerler = degerler[1]
    if getattr(degerler, "ndim", 2) == 3:
        degerler = degerler[:, :, 1]
    plt.figure()
    shap.summary_plot(degerler, ornek, max_display=20, show=False)
    plt.tight_layout()
    plt.savefig(cikti / "shap_ozet.png", dpi=150, bbox_inches="tight")
    plt.close()
    onem = pd.Series(np.abs(degerler).mean(axis=0), index=ornek.columns).sort_values(ascending=False).head(20)
    onem.to_csv(cikti / "9_shap_onem.csv", header=["ort_mutlak_shap"])
    d_payi = onem[[c for c in onem.index if c.startswith("D__")]].sum() / max(onem.sum(), 1e-9)
    return [
        "## 9) SHAP (en etkili 20 özellik)\n",
        f"İlk 20 içinde fark (D__) özelliklerinin payı: **{d_payi:.1%}**\n",
        onem.round(4).to_frame("ort_mutlak_shap").to_markdown(),
        "",
    ]


# ------------------------------------------------------------------------------------------
def sure_deneyi() -> None:
    """60 / 180 / (300) sn karşılaştırması. 60 sn: 180'lik koşuların ilk 60 sn kesiti.
    300 sn: `python -m dfa sure-kosusu` ile küçük örneklemde ayrıca toplanır."""
    ay = ayarlar()
    model = modeller()["RandomForest"]
    satir = []
    for ad, kw in (("60 sn (kesit)", {"kesit": "60"}), ("180 sn", {}), ("300 sn", {"sure": 300})):
        try:
            v = veri_kur(**kw, min_belge=2 if kw.get("sure") == 300 else 5)
        except SystemExit:
            continue
        y, g = v.meta.y.to_numpy(), v.meta.grup_id.to_numpy()
        if len(set(y)) < 2 or min(np.bincount(y)) < 5:
            continue
        for kume in ("A", "A+D"):
            m, _, _ = ikili_degerlendir(v.kume(kume), y, g, model)
            satir.append(
                {
                    "sure": ad,
                    "kume": kume,
                    "n": len(y),
                    **{k: round(x, 4) for k, x in m.items()},
                    "ort_mutlak_fark": round(v.D.abs().mean().mean(), 4),
                }
            )
    df = pd.DataFrame(satir)
    df.to_csv(ay.sonuc_dir / "10_sure_deneyi.csv", index=False)
    print(df.to_markdown(index=False))


def tekrarlanabilirlik() -> None:
    """Aynı APK aynı ortamda birden çok kez: doğal (rastlantısal) fark ne kadar?
    Karşılaştırma: tekrar-içi değişim vs A-B farkı. A-B farkı doğal değişimden belirgin büyük olmalı."""
    from .veri import kosulari_oku

    ay = ayarlar()
    df = pd.concat([kosulari_oku(tekrar=t) for t in range(0, 6)], ignore_index=True)
    sayim = df.groupby(["sha256", "ortam"]).size()
    tekrarli = sayim[sayim >= 2].index
    if len(tekrarli) == 0:
        print("Tekrar koşusu yok. Önce: python -m dfa tekrar-kosusu")
        return
    satir = []
    for sha, ortam in tekrarli:
        alt = df[(df.sha256 == sha) & (df.ortam == ortam)]
        sc = pd.DataFrame([o.get("sc", {}) for o in alt.ozellikler]).fillna(0)
        api = pd.DataFrame([{**o.get("api", {}), **o.get("ag", {})} for o in alt.ozellikler]).fillna(0)
        for ad, tablo in (("sc", sc), ("api+ag", api)):
            if tablo.empty:
                continue
            logtablo = np.log1p(tablo)
            satir.append(
                {
                    "sha256": sha[:12],
                    "ortam": ortam,
                    "grup": ad,
                    "tekrar": len(alt),
                    "tekrar_ici_ort_std": round(float(logtablo.std().mean()), 4),
                }
            )
    df_t = pd.DataFrame(satir)
    df_t.to_csv(ay.sonuc_dir / "11_tekrarlanabilirlik.csv", index=False)
    print(df_t.groupby(["ortam", "grup"])["tekrar_ici_ort_std"].describe().round(4).to_markdown())

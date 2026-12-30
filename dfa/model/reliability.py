"""Güvenilirlik deneyi (M1): `python -m dfa degerlendir`.

Sorulara cevap verir:
  * Sonuç şansa mı bağlı? (5 tohum × 5 parça = 25 bölme, güven aralığı)
  * "Emülatör farkı (D) gerçekten işe yarıyor mu?" A ile A+D eşleştirilmiş testle karşılaştırılır.
  * Dengesizlikte metrikler yanıltıyor mu? MCC, dengeli doğruluk, PR-AUC, TPR@FPR=%5.
  * Model hiç görmediği bir aileyi yakalıyor mu? (aile dışarıda bırakma)
  * Eğitim ve tahmin ne kadar sürüyor? (parça başına saniye)

Çıktılar `sonuclar/m1/` altına yazılır; hepsi tek komutla yeniden üretilir.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import ayarlar
from .egitim import modeller
from .evaluation import (
    METRIC_NAMES,
    FoldScores,
    corrected_resampled_ttest,
    group_bootstrap_ci,
    leave_family_out,
    out_of_fold,
    repeated_group_cv,
)
from .veri import Veri, veri_kur

log = logging.getLogger(__name__)

FEATURE_SETS = ("A", "B", "A+B", "D", "A+D")
# (daha zayıf, daha güçlü) çiftleri: asıl iddiam "D, A'ya bilgi katıyor mu?" sorusu
PAIRS = (("A", "A+D"), ("A", "B"), ("A", "A+B"), ("D", "A+D"))
TEST_METRICS = ("f1", "mcc", "pr_auc")


def summarize(scores: dict[str, FoldScores]) -> pd.DataFrame:
    """Özellik kümesi başına metriklerin ortalaması ve standart sapması + ortalama süreler."""
    satirlar = []
    for ad, fs in scores.items():
        t = fs.table
        satir: dict[str, float | str] = {"feature_set": ad, "n_splits": len(t)}
        for m in METRIC_NAMES:
            satir[f"{m}_mean"] = round(float(t[m].mean()), 4)
            satir[f"{m}_std"] = round(float(t[m].std(ddof=1)), 4)
        satir["fit_seconds_mean"] = round(float(t["fit_seconds"].mean()), 2)
        satir["predict_seconds_mean"] = round(float(t["predict_seconds"].mean()), 3)
        satirlar.append(satir)
    return pd.DataFrame(satirlar)


def paired_tests(scores: dict[str, FoldScores], pairs: Sequence[tuple[str, str]] = PAIRS) -> pd.DataFrame:
    """Her çift ve metrik için düzeltilmiş eşleştirilmiş t-testi sonuçları."""
    satirlar = []
    for zayif, guclu in pairs:
        for metrik in TEST_METRICS:
            r = corrected_resampled_ttest(scores[zayif], scores[guclu], metrik)
            satirlar.append(
                {
                    "baseline": zayif,
                    "candidate": guclu,
                    "metric": metrik,
                    "baseline_mean": round(r.mean_a, 4),
                    "candidate_mean": round(r.mean_b, 4),
                    "diff": round(r.mean_diff, 4),
                    "ci95_low": round(r.ci_low, 4),
                    "ci95_high": round(r.ci_high, 4),
                    "p_value": round(r.p_value, 4),
                    "n_pairs": r.n_pairs,
                }
            )
    return pd.DataFrame(satirlar)


SUBSETS = ("all", "x86", "unique", "x86_unique")
# ARM işlemcili bilgisayarların worker adları; veritabanındaki ada göre `.env` ile değiştirilebilir
ARM_WORKERS = tuple(w.strip() for w in os.getenv("ARM_WORKERS", "mac-arm").split(",") if w.strip())


def select_subset(v: Veri, subset: str, arm_workers: Sequence[str] = ARM_WORKERS) -> Veri:
    """Veri setinin bir alt kümesini seçer (hocanın "aynı donanım" ve "aynı paket tek" şartları için).

    * `all`: hepsi.
    * `x86`: ARM bilgisayarlarda (`arm_workers`) koşulanlar çıkarılır (madde 1: aynı donanım).
    * `unique`: paket başına tek APK (en küçük sha256 tutulur, deterministik). Paket adı boş olanlar
      tekilleştirilmez, olduğu gibi kalır.
    * `x86_unique`: ikisi birden.
    """
    if subset not in SUBSETS:
        raise ValueError(f"Bilinmeyen alt küme: {subset} (geçerli: {', '.join(SUBSETS)})")
    maske = np.ones(len(v.meta), dtype=bool)
    if subset in ("x86", "x86_unique"):
        arm = v.meta["worker"].str.lower().isin([w.lower() for w in arm_workers]).to_numpy()
        if not arm.any():  # yanlış ad verilirse ARM koşuları sessizce içeride kalmasın
            log.warning(
                "ARM worker bulunamadı: %s. Doğru adı --arm-worker ile verin.", ", ".join(arm_workers)
            )
        maske &= ~arm
    if subset in ("unique", "x86_unique"):
        meta = v.meta.assign(_i=np.arange(len(v.meta)))[maske].sort_values("sha256")
        dolu = meta["paket"].fillna("") != ""
        tekrar = meta[dolu].duplicated("paket", keep="first")
        atilacak = set(meta[dolu][tekrar]["_i"])
        maske &= ~np.isin(np.arange(len(v.meta)), list(atilacak))
    return v.subset(maske)


def run(
    model_name: str = "LightGBM",
    seeds: tuple[int, ...] = (1, 2, 3, 4, 5),
    fast: bool = False,
    subset: str = "all",
    arm_workers: Sequence[str] = ARM_WORKERS,
) -> None:
    """Tüm güvenilirlik deneylerini çalıştırır ve `sonuclar/m1[_altküme]/` altına yazar."""
    cikti = ayarlar().sonuc_dir / ("m1" if subset == "all" else f"m1_{subset}")
    cikti.mkdir(parents=True, exist_ok=True)
    v = select_subset(veri_kur(), subset, arm_workers)
    y = v.meta["y"].to_numpy()
    g = v.meta["grup_id"].to_numpy()
    aile = v.meta["aile"].fillna("bilinmiyor").to_numpy()
    tum = modeller()
    if model_name not in tum:
        model_name = "HistGB"
        log.warning("İstenen model kurulu değil, HistGB kullanılıyor.")
    model = tum[model_name]
    if fast:
        seeds = seeds[:2]
    log.info("Model: %s, tohumlar: %s, APK: %d", model_name, seeds, len(y))

    scores: dict[str, FoldScores] = {}
    for kume in FEATURE_SETS:
        scores[kume] = repeated_group_cv(v.kume(kume), y, g, model, seeds=seeds)
        scores[kume].table.assign(feature_set=kume).to_csv(
            cikti / f"folds_{kume.replace('+', '_')}.csv", index=False
        )
        log.info("%-4s F1=%.4f MCC=%.4f", kume, scores[kume].mean("f1"), scores[kume].mean("mcc"))

    ozet = summarize(scores)
    ozet.to_csv(cikti / "1_feature_set_summary.csv", index=False)
    testler = paired_tests(scores)
    testler.to_csv(cikti / "2_paired_tests.csv", index=False)

    # Güven aralıkları: en iyi küme için tek bölmede toplanmış tahminlerden
    en_iyi = str(ozet.sort_values("mcc_mean", ascending=False).iloc[0]["feature_set"])
    X_en_iyi = v.kume(en_iyi)
    pred, proba = out_of_fold(X_en_iyi, y, g, model, seed=seeds[0])
    ci = group_bootstrap_ci(y, pred, proba, g, n_boot=300 if fast else 1000)
    ci.to_csv(cikti / "3_bootstrap_ci.csv", index=False)

    # Aile dışarıda bırakma
    lfo = leave_family_out(X_en_iyi, y, g, aile, model)
    lfo.to_csv(cikti / "4_leave_family_out.csv", index=False)

    rapor = [
        f"# Güvenilirlik raporu (M1) · alt küme: {subset}\n\nModel: {model_name} · APK: {len(y)} "
        f"(zararlı {int(y.sum())}, iyi huylu {int(len(y) - y.sum())}) · grup: {len(set(g))} · "
        f"tohum: {len(seeds)} × 5 parça\n",
        "## 1) Özellik kümeleri (ortalama ± std, parçalar arası)\n",
        ozet[
            [
                "feature_set",
                "f1_mean",
                "f1_std",
                "mcc_mean",
                "mcc_std",
                "pr_auc_mean",
                "tpr_at_fpr5_mean",
                "fit_seconds_mean",
                "predict_seconds_mean",
            ]
        ].to_markdown(index=False),
        "\n## 2) Eşleştirilmiş testler (Nadeau-Bengio düzeltmeli)\n\n"
        "`diff` = aday − taban. `p_value` < 0,05 ve güven aralığı 0'ı içermiyorsa fark şans değildir.\n",
        testler.to_markdown(index=False),
        f"\n## 3) {en_iyi} için %95 güven aralığı (gruplu bootstrap)\n",
        ci.round(4).to_markdown(index=False),
        "\n## 4) Aile dışarıda bırakma\n\n"
        "Aile eğitimden tamamen çıkarılır; `recall` modelin hiç görmediği aileyi yakalama oranıdır.\n",
        lfo.round(4).to_markdown(index=False) if len(lfo) else "_Yeterli örnekli aile yok._",
        "",
    ]
    (cikti / "m1_rapor.md").write_text("\n".join(rapor), encoding="utf-8")
    log.info("Yazıldı: %s", cikti / "m1_rapor.md")


# --- Fark vektörünün (D) farklı tanımları (ADR-0012) -------------------------------------------------
# Tanımlar sonuca bakılmadan, sütun adına göre sabitlendi:
#   Dapi   : D'nin yalnızca API/ağ sütunları (sistem çağrısı sayımları hariç; gürültüyü azaltmak için)
#   Dik    : ikili fark: davranış B'de var A'da yok = +1, A'da var B'de yok = −1, değişmedi = 0 (Disarm mantığı)
#   Dikapi : ikili fark, yalnızca API/ağ sütunları
D_VARYANT_KUMELERI = ("A", "D", "Dapi", "Dik", "Dikapi", "A+D", "A+Dapi", "A+Dik", "A+Dikapi")
D_VARYANT_CIFTLERI = (
    ("A", "A+D"),
    ("A", "A+Dapi"),
    ("A", "A+Dik"),
    ("A", "A+Dikapi"),
    ("D", "Dapi"),
    ("D", "Dik"),
)


def run_d_variants(
    model_name: str = "LightGBM",
    seeds: tuple[int, ...] = (1, 2, 3, 4, 5),
    fast: bool = False,
    subset: str = "all",
    arm_workers: Sequence[str] = ARM_WORKERS,
) -> Path:
    """D'nin farklı tanımlarını A ile aynı bölmelerde karşılaştırır. Çıktı: sonuclar/<kampanya>/m1_d[_altküme]/"""
    cikti = ayarlar().sonuc_dir / ("m1_d" if subset == "all" else f"m1_d_{subset}")
    cikti.mkdir(parents=True, exist_ok=True)
    v = select_subset(veri_kur(), subset, arm_workers)
    y = v.meta["y"].to_numpy()
    g = v.meta["grup_id"].to_numpy()
    tum = modeller()
    model = tum.get(model_name, tum["HistGB"])
    if fast:
        seeds = seeds[:2]
    scores: dict[str, FoldScores] = {}
    for kume in D_VARYANT_KUMELERI:
        scores[kume] = repeated_group_cv(v.kume(kume), y, g, model, seeds=seeds)
        log.info("%-9s F1=%.4f MCC=%.4f", kume, scores[kume].mean("f1"), scores[kume].mean("mcc"))
    ozet = summarize(scores)
    ozet.to_csv(cikti / "1_feature_set_summary.csv", index=False)
    testler = paired_tests(scores, D_VARYANT_CIFTLERI)
    testler.to_csv(cikti / "2_paired_tests.csv", index=False)
    metin = [
        f"# Fark vektörünün farklı tanımları · alt küme: {subset}\n",
        f"Model: {model_name} · APK: {len(y)} (zararlı {int(y.sum())}, iyi huylu {int(len(y) - y.sum())}) · "
        f"{len(seeds)} tohum × 5 parça, bütün kümeler aynı bölmelerde.\n",
        "Tanımlar (sonuca bakılmadan sabitlendi): `Dapi` = D'nin yalnızca API/ağ sütunları; "
        "`Dik` = ikili fark (B'de var A'da yok +1, tersi −1); `Dikapi` = ikili fark, yalnızca API/ağ.\n",
        "## Özellik kümeleri\n",
        ozet[["feature_set", "f1_mean", "f1_std", "mcc_mean", "mcc_std", "pr_auc_mean"]].to_markdown(
            index=False
        ),
        "\n## Eşleştirilmiş testler (Nadeau–Bengio)\n",
        f"Bu raporda {len(D_VARYANT_CIFTLERI)} çift × {len(TEST_METRICS)} metrik test edildi; tek bir p < 0,05 "
        "çoklu test nedeniyle şans olabilir.\n",
        testler.to_markdown(index=False),
        "",
    ]
    yol = cikti / "m1_d_rapor.md"
    yol.write_text("\n".join(metin), encoding="utf-8")
    return yol

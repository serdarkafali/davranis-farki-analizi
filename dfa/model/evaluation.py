"""Güvenilir değerlendirme araçları (M1).

Neden bu modül var? v1'de tek bir 5 katlı çapraz doğrulama ve F1 ile karar verdik. Üç sorun vardı:

1. Sınıflar dengesiz (≈%70 zararlı); Accuracy ve F1 bunu gizleyebilir. Bu yüzden MCC, dengeli
   doğruluk, PR-AUC ve "belirli yanlış alarm oranında yakalama" (TPR@FPR) de raporlanır.
2. Tek bir bölmenin sonucu şansa bağlıdır. Bu yüzden farklı tohumlarla tekrarlanan gruplu çapraz
   doğrulama yapılır ve iki yöntem *eşleştirilmiş* karşılaştırılır (Nadeau-Bengio düzeltmeli t-testi).
3. Zararlı ailesi (Ermac, Anubis...) eğitim ve teste dağılabilir. "Aile dışarıda bırakma" testi,
   modelin hiç görmediği bir aileyi yakalayıp yakalamadığını ölçer.

Hiçbir fonksiyon veritabanına dokunmaz; hepsi pandas/numpy girdisiyle çalışır ve birim testlidir.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import BaseEstimator, clone
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    f1_score,
    matthews_corrcoef,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedGroupKFold

from .egitim import _esik_sec, _kalibre

log = logging.getLogger(__name__)

METRIC_NAMES = (
    "accuracy",
    "balanced_accuracy",
    "precision",
    "recall",
    "f1",
    "mcc",
    "roc_auc",
    "pr_auc",
    "tpr_at_fpr5",
)


def tpr_at_fpr(y: np.ndarray, proba: np.ndarray, max_fpr: float = 0.05) -> float:
    """Yanlış alarm oranı `max_fpr`'yi aşmadan yakalanabilen zararlı oranı (TPR).

    Güvenlik uygulamasında "iyi huylu uygulamaların en fazla %5'ine yanlış alarm verirsem
    zararlıların yüzde kaçını yakalarım?" sorusunun cevabıdır.
    """
    if len(set(y)) < 2:
        return float("nan")
    fpr, tpr, _ = roc_curve(y, proba)
    return float(tpr[fpr <= max_fpr].max())


def compute_metrics(y: np.ndarray, pred: np.ndarray, proba: np.ndarray) -> dict[str, float]:
    """Tek bir tahmin kümesi için tüm metrikleri hesaplar.

    `pred` eşikten sonra çıkan 0/1 tahminidir, `proba` ham olasılıktır (AUC ve TPR@FPR için).
    Tek sınıflı bir parçada AUC gibi tanımsız metrikler `nan` döner (hata vermez).
    """
    iki_sinif = len(set(y)) > 1
    return {
        "accuracy": float(accuracy_score(y, pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "mcc": float(matthews_corrcoef(y, pred)),
        "roc_auc": float(roc_auc_score(y, proba)) if iki_sinif else float("nan"),
        "pr_auc": float(average_precision_score(y, proba)) if iki_sinif else float("nan"),
        "tpr_at_fpr5": tpr_at_fpr(y, proba, 0.05),
    }


def group_bootstrap_ci(
    y: np.ndarray,
    pred: np.ndarray,
    proba: np.ndarray,
    groups: np.ndarray,
    n_boot: int = 1000,
    seed: int = 440,
    alpha: float = 0.05,
) -> pd.DataFrame:
    """Gruplu bootstrap ile her metrik için %95 güven aralığı.

    Örnekleri değil **grupları** yeniden örnekleriz: aynı paketin sürümleri birbirine benzediği için
    tek tek örneklemek aralığı olduğundan dar gösterirdi. Çıktı sütunları: metric, value, low, high.
    """
    rng = np.random.default_rng(seed)
    grup_idx = {g: np.flatnonzero(groups == g) for g in np.unique(groups)}
    anahtarlar = list(grup_idx)
    deger = compute_metrics(y, pred, proba)
    ornekler: dict[str, list[float]] = {m: [] for m in METRIC_NAMES}
    for _ in range(n_boot):
        secilen = rng.choice(len(anahtarlar), size=len(anahtarlar), replace=True)
        idx = np.concatenate([grup_idx[anahtarlar[i]] for i in secilen])
        if len(set(y[idx])) < 2:
            continue
        for ad, d in compute_metrics(y[idx], pred[idx], proba[idx]).items():
            ornekler[ad].append(d)
    satirlar = []
    for ad in METRIC_NAMES:
        dizi = np.array(ornekler[ad], dtype=float)
        dizi = dizi[~np.isnan(dizi)]
        alt, ust = np.quantile(dizi, [alpha / 2, 1 - alpha / 2]) if len(dizi) else (np.nan, np.nan)
        satirlar.append({"metric": ad, "value": deger[ad], "low": float(alt), "high": float(ust)})
    return pd.DataFrame(satirlar)


@dataclass
class FoldScores:
    """Tekrarlı çapraz doğrulamanın her parçası için metrikler (satır = tohum × parça)."""

    table: pd.DataFrame  # sütunlar: seed, fold, n_train, n_test, fit_seconds, predict_seconds + METRIC_NAMES

    def mean(self, metric: str = "f1") -> float:
        return float(self.table[metric].mean())


def repeated_group_cv(
    X: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
    model: BaseEstimator,
    seeds: Sequence[int] = (1, 2, 3, 4, 5),
    n_splits: int = 5,
    tune_threshold: bool = True,
    calibrate: bool = True,
    calibrator: Callable[[pd.DataFrame, np.ndarray, np.ndarray], pd.DataFrame] = _kalibre,
) -> FoldScores:
    """Her tohum için yeni bir `StratifiedGroupKFold` bölmesiyle çapraz doğrulama yapar.

    v1'deki `ikili_degerlendir` ile aynı adımları izler (kalibrasyon ve eşik seçimi yalnızca eğitim
    verisinde), ama parça başına metrik tutar. Böylece iki yöntem aynı bölmelerde eşleştirilebilir.
    Aynı grup hiçbir zaman hem eğitimde hem testte olmaz.
    """
    satirlar: list[dict[str, float]] = []
    for seed in seeds:
        bolme = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
        for fold, (tr, te) in enumerate(bolme.split(np.zeros(len(y)), y, groups)):
            Xk = calibrator(X, tr, y) if calibrate else X
            esik = _esik_sec(model, Xk.iloc[tr], y[tr], groups[tr]) if tune_threshold else 0.5
            t0 = time.perf_counter()
            m = clone(model).fit(Xk.iloc[tr], y[tr])
            egitim_sn = time.perf_counter() - t0
            t0 = time.perf_counter()
            proba = m.predict_proba(Xk.iloc[te])[:, 1]
            test_sn = time.perf_counter() - t0
            pred = (proba >= esik).astype(int)
            satirlar.append(
                {
                    "seed": seed,
                    "fold": fold,
                    "n_train": len(tr),
                    "n_test": len(te),
                    "fit_seconds": egitim_sn,
                    "predict_seconds": test_sn,
                    **compute_metrics(y[te], pred, proba),
                }
            )
    return FoldScores(pd.DataFrame(satirlar))


def out_of_fold(
    X: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
    model: BaseEstimator,
    seed: int = 1,
    n_splits: int = 5,
    tune_threshold: bool = True,
    calibrate: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Tek bir bölmede her örneğin "test kümesindeyken" aldığı tahmin ve olasılığı döndürür.

    Güven aralığı (`group_bootstrap_ci`) tüm örneklerin tahminini bir arada ister; her örnek
    tam bir kez test parçasına düştüğü için sızıntısız bir tahmin dizisi elde edilir.
    """
    proba = np.zeros(len(y))
    pred = np.zeros(len(y), dtype=int)
    bolme = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    for tr, te in bolme.split(np.zeros(len(y)), y, groups):
        Xk = _kalibre(X, tr, y) if calibrate else X
        esik = _esik_sec(model, Xk.iloc[tr], y[tr], groups[tr]) if tune_threshold else 0.5
        m = clone(model).fit(Xk.iloc[tr], y[tr])
        proba[te] = m.predict_proba(Xk.iloc[te])[:, 1]
        pred[te] = (proba[te] >= esik).astype(int)
    return pred, proba


@dataclass
class PairedTest:
    metric: str
    mean_a: float
    mean_b: float
    mean_diff: float  # b - a
    t: float
    p_value: float
    ci_low: float
    ci_high: float
    n_pairs: int


def corrected_resampled_ttest(
    a: FoldScores, b: FoldScores, metric: str = "f1", alpha: float = 0.05
) -> PairedTest:
    """İki yöntemi aynı bölmeler üzerinde eşleştirilmiş karşılaştırır (Nadeau & Bengio, 2003).

    Sıradan eşleştirilmiş t-testi çapraz doğrulamada yanlışlıkla çok "anlamlı" çıkar, çünkü
    parçaların eğitim kümeleri birbiriyle örtüşür (bağımsız değildir). Düzeltme, varyansı
    `(1/k + n_test/n_train)` ile çarpar: yöntem farkının gerçekten var olduğunu iddia etmeden önce
    belirsizliği büyütür. `b - a` pozitifse B yöntemi daha iyidir.
    """
    ta = a.table.set_index(["seed", "fold"]).sort_index()
    tb = b.table.set_index(["seed", "fold"]).sort_index()
    if not ta.index.equals(tb.index):
        raise ValueError("İki sonuç kümesi aynı tohum ve parçalara sahip olmalı (eşleştirme bozuk).")
    fark_tum = (tb[metric] - ta[metric]).to_numpy(dtype=float)
    # Küçük örneklemde bir parça tek sınıflı kalabilir; o parçada AUC tanımsızdır (nan) ve eşleştirmeden çıkar.
    gecerli = ~np.isnan(fark_tum)
    fark = fark_tum[gecerli]
    k = len(fark)
    if k < 2:
        raise ValueError("En az 2 eşleşmiş parça gerekir.")
    oran = float((ta["n_test"] / ta["n_train"]).to_numpy()[gecerli].mean())
    var = float(np.var(fark, ddof=1))
    ort = float(fark.mean())
    se = math.sqrt((1 / k + oran) * var)
    if se == 0:
        t = 0.0 if ort == 0 else math.copysign(math.inf, ort)
        p = 1.0 if ort == 0 else 0.0
        yari = 0.0
    else:
        t = ort / se
        p = float(2 * stats.t.sf(abs(t), df=k - 1))
        yari = float(stats.t.ppf(1 - alpha / 2, df=k - 1) * se)
    return PairedTest(
        metric=metric,
        mean_a=float(ta[metric].to_numpy(dtype=float)[gecerli].mean()),
        mean_b=float(tb[metric].to_numpy(dtype=float)[gecerli].mean()),
        mean_diff=ort,
        t=t,
        p_value=p,
        ci_low=ort - yari,
        ci_high=ort + yari,
        n_pairs=k,
    )


def leave_family_out(
    X: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
    families: np.ndarray,
    model: BaseEstimator,
    min_samples: int = 15,
    benign_fraction: float = 0.2,
    seed: int = 440,
    threshold: float = 0.5,
    calibrate: bool = True,
) -> pd.DataFrame:
    """Her büyük zararlı ailesini tamamen teste ayırır ve modelin onu yakalayıp yakalamadığına bakar.

    Her aile F için: F'nin tüm örnekleri teste girer; eğitimden F ile `grup_id` paylaşan her örnek de
    çıkarılır (sızıntı olmasın). Yanlış alarm oranı için iyi huyluların `benign_fraction` kadarı
    (gruplar bütün olarak) teste ayrılır. Eşik sabittir (`threshold`) çünkü iç doğrulamada F'ye ait
    veri olmamalı. Çıktı: aile başına yakalama oranı (recall) ve iyi huylularda yanlış alarm oranı.
    """
    rng = np.random.default_rng(seed)
    iyi_gruplar = np.unique(groups[y == 0])
    n_iyi_test = max(1, round(len(iyi_gruplar) * benign_fraction))
    satirlar = []
    for aile in sorted({f for f, yy in zip(families, y, strict=True) if yy == 1}):
        aile_maske = (families == aile) & (y == 1)
        if aile_maske.sum() < min_samples:
            continue
        test_iyi_grup = set(rng.choice(iyi_gruplar, size=n_iyi_test, replace=False))
        yasak_grup = set(groups[aile_maske]) | test_iyi_grup
        te = np.flatnonzero(aile_maske | (np.isin(groups, list(test_iyi_grup)) & (y == 0)))
        tr = np.flatnonzero(~np.isin(groups, list(yasak_grup)))
        if len(set(y[tr])) < 2:
            continue
        Xk = _kalibre(X, tr, y) if calibrate else X
        m = clone(model).fit(Xk.iloc[tr], y[tr])
        proba = m.predict_proba(Xk.iloc[te])[:, 1]
        pred = (proba >= threshold).astype(int)
        zararli = y[te] == 1
        satirlar.append(
            {
                "family": aile,
                "n_family": int(aile_maske.sum()),
                "n_train": len(tr),
                "recall": float(pred[zararli].mean()),
                "false_alarm_rate": float(pred[~zararli].mean()) if (~zararli).any() else float("nan"),
            }
        )
    return pd.DataFrame(satirlar)

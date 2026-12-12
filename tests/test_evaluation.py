"""M1 değerlendirme araçlarının birim testleri (sentetik veriyle; veritabanı gerekmez)."""

import numpy as np
import pandas as pd
import pytest
from sklearn.datasets import make_classification
from sklearn.linear_model import LogisticRegression

from dfa.model.evaluation import (
    FoldScores,
    compute_metrics,
    corrected_resampled_ttest,
    group_bootstrap_ci,
    leave_family_out,
    repeated_group_cv,
    tpr_at_fpr,
)


def _data(n=240, seed=0):
    X, y = make_classification(n_samples=n, n_features=12, n_informative=6, random_state=seed)
    groups = np.arange(n) // 2  # her grupta 2 örnek
    return pd.DataFrame(X, columns=[f"f{i}" for i in range(12)]), y, groups


def test_perfect_prediction_metrics():
    y = np.array([0, 0, 1, 1])
    m = compute_metrics(y, y, y.astype(float))
    assert m["f1"] == 1 and m["mcc"] == 1 and m["pr_auc"] == 1 and m["tpr_at_fpr5"] == 1


def test_mcc_catches_predicting_all_positive_on_imbalanced_data():
    y = np.array([1] * 90 + [0] * 10)
    pred = np.ones(100, dtype=int)
    m = compute_metrics(y, pred, np.full(100, 0.9))
    assert m["accuracy"] == pytest.approx(0.9)  # yanıltıcı derecede yüksek
    assert m["mcc"] == 0 and m["balanced_accuracy"] == pytest.approx(0.5)


def test_tpr_at_fpr_respects_limit():
    y = np.array([0] * 20 + [1] * 20)
    proba = np.concatenate([np.linspace(0, 0.6, 20), np.linspace(0.4, 1, 20)])
    assert 0 < tpr_at_fpr(y, proba, 0.05) < 1
    assert np.isnan(tpr_at_fpr(np.ones(5), np.ones(5)))


def test_bootstrap_ci_contains_value_and_is_ordered():
    X, y, g = _data()
    proba = LogisticRegression(max_iter=500).fit(X, y).predict_proba(X)[:, 1]
    ci = group_bootstrap_ci(y, (proba > 0.5).astype(int), proba, g, n_boot=100)
    assert (ci["low"] <= ci["high"]).all()
    assert (ci["low"] - 1e-9 <= ci["value"]).all() and (ci["value"] <= ci["high"] + 1e-9).all()


def test_repeated_cv_never_splits_groups_and_is_deterministic():
    X, y, g = _data()
    model = LogisticRegression(max_iter=500)
    a = repeated_group_cv(X, y, g, model, seeds=(1, 2), tune_threshold=False, calibrate=False)
    b = repeated_group_cv(X, y, g, model, seeds=(1, 2), tune_threshold=False, calibrate=False)
    assert len(a.table) == 10  # 2 tohum × 5 parça
    sure = ["fit_seconds", "predict_seconds"]  # süreler her koşuda değişir
    pd.testing.assert_frame_equal(a.table.drop(columns=sure), b.table.drop(columns=sure))
    assert (a.table["n_train"] + a.table["n_test"] == len(y)).all()


def test_ttest_detects_clear_difference_and_ignores_identical():
    X, y, g = _data(300)
    model = LogisticRegression(max_iter=500)
    iyi = repeated_group_cv(X, y, g, model, seeds=(1, 2, 3), tune_threshold=False, calibrate=False)
    gurultu = X.copy()
    gurultu[:] = np.random.default_rng(1).normal(size=X.shape)  # bilgisiz özellikler
    kotu = repeated_group_cv(gurultu, y, g, model, seeds=(1, 2, 3), tune_threshold=False, calibrate=False)
    t = corrected_resampled_ttest(kotu, iyi, "mcc")
    assert t.mean_diff > 0.3 and t.p_value < 0.05 and t.ci_low > 0
    ayni = corrected_resampled_ttest(iyi, iyi, "mcc")
    assert ayni.p_value == 1.0 and ayni.mean_diff == 0


def test_ttest_rejects_mismatched_splits():
    X, y, g = _data()
    model = LogisticRegression(max_iter=500)
    a = repeated_group_cv(X, y, g, model, seeds=(1,), tune_threshold=False, calibrate=False)
    b = repeated_group_cv(X, y, g, model, seeds=(2,), tune_threshold=False, calibrate=False)
    with pytest.raises(ValueError, match="eşleştirme"):
        corrected_resampled_ttest(a, b)


def test_fold_scores_mean():
    fs = FoldScores(pd.DataFrame({"f1": [0.5, 1.0]}))
    assert fs.mean() == 0.75


def test_leave_family_out_removes_family_and_linked_groups_from_training():
    X, y, g = _data(300)
    aileler = np.where(y == 1, np.where(np.arange(300) % 3 == 0, "A", "B"), "iyi")
    sonuc = leave_family_out(X, y, g, aileler, LogisticRegression(max_iter=500), min_samples=10)
    assert set(sonuc["family"]) == {"A", "B"}
    assert (sonuc["n_train"] < 300).all()
    assert sonuc["recall"].between(0, 1).all()


def test_fold_table_has_timing_columns():
    X, y, g = _data()
    fs = repeated_group_cv(
        X, y, g, LogisticRegression(max_iter=500), seeds=(1,), tune_threshold=False, calibrate=False
    )
    assert (fs.table["fit_seconds"] > 0).all() and "predict_seconds" in fs.table


def test_out_of_fold_predicts_every_sample_once():
    from dfa.model.evaluation import out_of_fold

    X, y, g = _data()
    pred, proba = out_of_fold(
        X, y, g, LogisticRegression(max_iter=500), tune_threshold=False, calibrate=False
    )
    assert len(pred) == len(y) and ((proba > 0) & (proba < 1)).all()


def test_reliability_summary_and_paired_tests_shapes():
    from dfa.model.reliability import FEATURE_SETS, PAIRS, paired_tests, summarize

    X, y, g = _data()
    model = LogisticRegression(max_iter=500)
    fs = repeated_group_cv(X, y, g, model, seeds=(1, 2), tune_threshold=False, calibrate=False)
    skorlar = {k: fs for k in FEATURE_SETS}
    assert len(summarize(skorlar)) == len(FEATURE_SETS)
    testler = paired_tests(skorlar)
    assert len(testler) == len(PAIRS) * 3 and (testler["p_value"] == 1.0).all()


def test_reliability_run_end_to_end_on_synthetic_data(tmp_path, monkeypatch):
    """Gerçek veritabanı olmadan `degerlendir` komutunun tüm çıktıları üretip üretmediğini sınar."""
    from types import SimpleNamespace

    from dfa.model import reliability
    from dfa.model.veri import Veri

    n = 200
    X, y, g = _data(n)
    rng = np.random.default_rng(0)
    XA = pd.DataFrame(rng.normal(size=(n, 6)), columns=[f"sc_{i}" for i in range(6)])
    XB = XA + X.iloc[:, :6].to_numpy() * 0.5 * (y[:, None] * 2 - 1)  # B, etiketle ilişkili fark taşır
    meta = pd.DataFrame(
        {
            "sha256": [f"{i:064x}" for i in range(n)],
            "etiket": np.where(y == 1, "zararli", "iyi"),
            "aile": np.where(y == 1, np.where(np.arange(n) % 2 == 0, "A", "B"), None),
            "grup_id": g,
            "y": y,
        }
    )
    v = Veri(meta=meta, XA=XA, XB=XB, sutun_grubu={c: "sc" for c in XA.columns})
    monkeypatch.setattr(reliability, "veri_kur", lambda: v)
    monkeypatch.setattr(reliability, "ayarlar", lambda: SimpleNamespace(sonuc_dir=tmp_path))
    reliability.run("HistGB", fast=True)
    cikti = tmp_path / "m1"
    for ad in (
        "1_feature_set_summary.csv",
        "2_paired_tests.csv",
        "3_bootstrap_ci.csv",
        "4_leave_family_out.csv",
        "m1_rapor.md",
    ):
        assert (cikti / ad).exists(), ad
    assert "Eşleştirilmiş testler" in (cikti / "m1_rapor.md").read_text(encoding="utf-8")

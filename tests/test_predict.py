"""Tek APK tahmini: sözlük toplu hatla aynı sütunları üretmeli, bilinen APK kendi eğitiminde yer almamalı."""

import gzip
import json

import numpy as np
import pandas as pd
import pytest

from dfa.model import predict
from dfa.model.veri import vektorlestir


@pytest.fixture(scope="module")
def p():
    return predict.Predictor()


def test_vocabulary_matches_batch_pipeline(p):
    with gzip.open(predict.VERI / "ozellikler_tur1.jsonl.gz", "rt", encoding="utf-8") as f:
        rows = [json.loads(s) for s in f]
    batch = vektorlestir(pd.DataFrame(rows))
    assert set(batch.columns) == set(p.vocab.columns)
    some = list(range(0, len(rows), 97))
    single = p.vocab.transform([rows[i]["ozellikler"] for i in some])
    np.testing.assert_allclose(single.to_numpy(), batch.iloc[some][single.columns].to_numpy())


def test_known_apk_is_excluded_from_its_own_training(p):
    sha = p.shas[0]
    s = p.info[sha]
    r = p.predict("A", p.runs["A"][sha], sha, s.paket, s.sertifika_sha256)
    assert r["excluded"] >= 1
    assert r["train_apks"] + r["excluded"] == len(p.shas) == 987
    assert 0 <= r["score"] <= 1 and len(r["reasons"]) == 8


def test_unknown_apk_uses_all_training_data(p):
    r = p.predict("A", {}, "f" * 64, "com.hic.gorulmemis", "")
    assert r["excluded"] == 0


def test_same_package_new_version_is_excluded(p):
    s = p.info[p.shas[0]]
    assert p.predict("A", {}, "f" * 64, s.paket, "")["excluded"] >= 1


def test_labels_are_readable():
    assert predict.label("sc_bi_read>write") == "Sistem çağrısı sırası: read → write"
    assert predict.label("api_SMS.gonder") == "Uygulama davranışı: SMS.gonder"

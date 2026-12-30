"""Alt küme seçimi ve aile adı normalleştirme testleri."""

import numpy as np
import pandas as pd
import pytest

from dfa.dataset.families import normalize_families
from dfa.model.reliability import select_subset
from dfa.model.veri import Veri


def _veri() -> Veri:
    meta = pd.DataFrame(
        {
            "sha256": ["a", "b", "c", "d", "e", "f"],
            "etiket": ["zararli"] * 5 + ["iyi"],
            "aile": ["X"] * 6,
            "grup_id": list("123456"),
            "paket": ["p1", "p1", "p2", "", "", "p3"],
            "worker": ["DESKTOP", "mac-arm", "windows-2", "MAC-ARM", "windows-2", "mac-arm"],
            "y": [1, 1, 1, 1, 1, 0],
        }
    )
    X = pd.DataFrame(np.arange(12).reshape(6, 2), columns=["sc_a", "sc_b"])
    return Veri(meta=meta, XA=X, XB=X + 1, sutun_grubu={"sc_a": "sc", "sc_b": "sc"})


def test_x86_removes_arm_workers_case_insensitively():
    v = select_subset(_veri(), "x86", ("mac-arm",))
    assert list(v.meta["sha256"]) == ["a", "c", "e"]
    assert len(v.XA) == len(v.XB) == 3 and list(v.XA.index) == [0, 1, 2]


def test_unique_keeps_smallest_sha_per_package_and_keeps_empty_packages():
    v = select_subset(_veri(), "unique")
    assert list(v.meta["sha256"]) == ["a", "c", "d", "e", "f"]  # b, p1 tekrarı, atıldı


def test_x86_unique_combines_both():
    v = select_subset(_veri(), "x86_unique", ("mac-arm",))
    assert list(v.meta["sha256"]) == ["a", "c", "e"]
    assert v.XB.iloc[0, 0] == 1  # XB satırı meta ile hizalı


def test_unknown_subset_raises():
    with pytest.raises(ValueError, match="Bilinmeyen"):
        select_subset(_veri(), "foo")


def test_all_returns_everything():
    assert len(select_subset(_veri(), "all").meta) == 6


def test_normalize_families_merges_case_variants_deterministically():
    s = pd.Series(["Hydra", "hydra", "Hydra", "TeaBot", "Teabot", " SpyNote", "Spynote", None])
    t = normalize_families(s)
    assert list(t) == ["Hydra", "Hydra", "Hydra", "TeaBot", "TeaBot", "SpyNote", "SpyNote", "bilinmiyor"]

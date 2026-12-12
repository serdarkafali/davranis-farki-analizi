"""Veri akış hunisi testleri (sentetik tablolarla; veritabanı gerekmez)."""

import pandas as pd

from dfa.report.funnel import (
    Frames,
    build_stage_table,
    duplicate_packages,
    family_table,
    funnel,
    group_summary,
    loss_reasons,
    machine_table,
    one_per_package,
    to_markdown,
)


def _frames() -> Frames:
    # a1,a2: aynı paket (zararlı, modelde); b1: iyi, modelde; c1: eksik; d1: hiç çalışmadı;
    # e1: uyumsuz; f1: bir ortamda başarısız; g1: başarısız; i1: yalnız A'da başarılı
    satir = [
        ("a1", "zararli", "Ermac", "com.x", 1),
        ("a2", "zararli", "Ermac", "com.x", 1),
        ("b1", "iyi", "benign", "org.y", 1),
        ("c1", "zararli", "Hydra", "com.c", 1),
        ("d1", "iyi", "benign", "org.d", 1),
        ("e1", "zararli", "Hydra", "com.e", 0),
        ("f1", "zararli", "Hydra", "com.f", 1),
        ("g1", "zararli", "Hydra", "com.g", 1),
        ("i1", "zararli", "Hydra", "com.i", 1),
    ]
    manifest = pd.DataFrame(satir, columns=["sha256", "etiket", "aile", "paket", "uyumlu"])
    queued = manifest[manifest["uyumlu"] == 1]
    apk = queued[["sha256", "etiket", "aile", "paket"]].assign(grup_id=lambda d: "g_" + d["paket"])
    apk.loc[apk["sha256"] == "a2", "grup_id"] = "g_com.x"
    r = []
    for sha in ("a1", "a2", "b1"):
        for o in "AB":
            r.append((sha, o, "basarili", True, "pc1"))
    r += [("c1", "A", "eksik", False, "pc2"), ("c1", "B", "eksik", False, "pc2")]
    r += [("i1", "A", "basarili", True, "pc2"), ("i1", "B", "eksik", False, "pc2")]
    r += [("f1", "A", "basarili", True, "pc2"), ("f1", "B", "basarisiz", False, "pc2")]
    r += [("g1", "A", "basarisiz", False, "pc2"), ("g1", "B", "basarisiz", False, "pc2")]
    runs = pd.DataFrame(r, columns=["sha256", "ortam", "durum", "has_features", "worker"])
    return Frames(manifest=manifest, apk=apk, runs=runs)


def test_funnel_counts_are_nested_and_correct():
    st = build_stage_table(_frames())
    toplam = funnel(st, None).iloc[0].to_dict()
    assert toplam == {"downloaded": 9, "compatible": 8, "queued": 8, "ran_both": 3, "in_model": 3}
    sayilar = [toplam[s] for s in ("downloaded", "compatible", "queued", "ran_both", "in_model")]
    assert sayilar == sorted(sayilar, reverse=True)


def test_outcomes_explain_every_loss():
    st = build_stage_table(_frames()).set_index("sha256")["outcome"]
    assert st.to_dict() == {
        "a1": "in_model",
        "a2": "in_model",
        "b1": "in_model",
        "c1": "incomplete",
        "d1": "not_run",
        "e1": "not_queued",
        "f1": "failed",
        "g1": "failed",
        "i1": "one_env_only",
    }
    assert loss_reasons(build_stage_table(_frames()))["total"].sum() == 9


def test_family_table_and_kept_percentage():
    t = family_table(build_stage_table(_frames()))
    assert t.loc["Ermac", "kept_pct"] == 100.0
    assert t.loc["Hydra", "in_model"] == 0 and t.loc["Hydra", "downloaded"] == 5


def test_duplicate_packages_and_one_per_package():
    st = build_stage_table(_frames())
    dup = duplicate_packages(st)
    assert list(dup.index) == ["com.x"] and dup.loc["com.x", "n"] == 2
    tek = one_per_package(st)
    assert len(tek) == 2 and set(tek["sha256"]) == {"a1", "b1"}  # a1 < a2


def test_group_is_not_apk_count():
    gs = group_summary(build_stage_table(_frames()))
    assert gs == {
        "apks_in_model": 3,
        "groups_in_model": 2,
        "distinct_packages": 2,
        "one_per_package_would_keep": 2,
    }


def test_machine_table_shows_label_share_per_worker():
    f = _frames()
    t = machine_table(f.runs, f.apk)
    assert t.loc["pc1", "total"] == 6 and t.loc["pc1", "iyi_pct"] == 33.3


def test_markdown_report_contains_all_sections():
    f = _frames()
    md = to_markdown(build_stage_table(f), machine_table(f.runs, f.apk))
    for baslik in ("Etikete göre", "nedenleri", "Aile × aşama", "Paket tekrarları", "Bilgisayar"):
        assert baslik in md

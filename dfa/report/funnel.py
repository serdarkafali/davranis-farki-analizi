"""Veri akış hunisi: indirilen APK'lardan modele giren APK'lara kadar her aşamada kaç APK kaldı?

Hocanın sunumdaki eleştirisi: "1100 → 895 → 395 tutarsız" ve "aile dağılımını aşama aşama göster".
Bu modül sayıları elle yazmak yerine manifest ve veritabanından **otomatik** üretir; böylece rapor ve
sunum her zaman gerçek veriyle aynıdır.

Aşamalar (her biri bir öncekinin alt kümesidir):
  downloaded -> compatible -> queued -> ran_both -> in_model
  (indirildi)   (uyumlu)      (kuyrukta)  (A ve B'de başarılı)  (özellikleri çıkarıldı, modelde)

Not: 395 bir APK sayısı değil, **grup** sayısıdır (ADR-0005); bu rapor gruplar ve APK'ları
ayrı satırlarda gösterir.

Fonksiyonlar saf pandas girdisiyle çalışır (birim testlidir); veritabanı okuma `load_frames` içindedir.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ..dataset.families import normalize_families

log = logging.getLogger(__name__)

STAGES = ("downloaded", "compatible", "queued", "ran_both", "in_model")

OUTCOMES = {
    "in_model": "Modelde",
    "not_run": "Henüz çalıştırılmadı",
    "failed": "Başarısız (en az bir ortamda)",
    "incomplete": "Eksik (en az bir ortamda)",
    "one_env_only": "Yalnızca tek ortamda başarılı",
    "no_features": "Çalıştı ama özellik çıkarılamadı",
    "not_queued": "Uyumsuz, kuyruğa alınmadı",
}


@dataclass
class Frames:
    """Huninin ham girdileri (veritabanından ve manifestten okunur)."""

    manifest: pd.DataFrame  # sha256, etiket, aile, paket, uyumlu
    apk: pd.DataFrame  # sha256, etiket, aile, paket, grup_id
    runs: pd.DataFrame  # sha256, ortam, durum, has_features, worker


def build_stage_table(f: Frames) -> pd.DataFrame:
    """Her APK için bir satır; aşama sütunları True/False, ayrıca `outcome` (neden elendi?)."""
    m = f.manifest[["sha256", "etiket", "aile", "paket", "uyumlu"]].copy()
    m["downloaded"] = True
    a = f.apk[["sha256", "etiket", "aile", "paket", "grup_id"]].copy()
    tablo = m.merge(a, on="sha256", how="outer", suffixes=("", "_db"))
    for ad in ("etiket", "aile", "paket"):  # manifestte yoksa veritabanındaki değeri kullan
        tablo[ad] = tablo[ad].fillna(tablo[f"{ad}_db"])
        tablo = tablo.drop(columns=f"{ad}_db")
    tablo["downloaded"] = tablo["downloaded"].fillna(False).astype(bool)
    tablo["compatible"] = tablo["uyumlu"].fillna(0).astype(int).eq(1)
    tablo["queued"] = tablo["grup_id"].notna()
    tablo["grup_id"] = tablo["grup_id"].fillna("")
    tablo["paket"] = tablo["paket"].fillna("")
    tablo["aile"] = normalize_families(tablo["aile"])
    tablo = tablo.drop(columns="uyumlu")

    r = f.runs
    iyi = r[r["durum"] == "basarili"]
    ok_ortam = iyi.groupby("sha256")["ortam"].nunique()
    feat_ortam = iyi[iyi["has_features"]].groupby("sha256")["ortam"].nunique()
    durumlar = r.groupby("sha256")["durum"].agg(set)
    tablo["ran_both"] = tablo["sha256"].map(ok_ortam).fillna(0).ge(2)
    tablo["in_model"] = tablo["sha256"].map(feat_ortam).fillna(0).ge(2)
    tablo["_ok_envs"] = tablo["sha256"].map(ok_ortam).fillna(0).astype(int)
    tablo["_statuses"] = tablo["sha256"].map(durumlar).apply(lambda s: s if isinstance(s, set) else set())
    tablo["outcome"] = tablo.apply(_outcome, axis=1)
    return tablo.drop(columns=["_ok_envs", "_statuses"]).reset_index(drop=True)


def _outcome(row: pd.Series) -> str:
    """Bir APK'nın hunide neden bu noktada kaldığını söyler."""
    if row["in_model"]:
        return "in_model"
    if not row["queued"]:
        return "not_queued"
    st = row["_statuses"]
    if not st:
        return "not_run"
    if row["ran_both"]:
        return "no_features"
    if "basarisiz" in st:
        return "failed"
    if row["_ok_envs"] == 1:
        return "one_env_only"
    return "incomplete"


def funnel(stage: pd.DataFrame, by: str | None = "etiket") -> pd.DataFrame:
    """Aşama başına APK sayıları (`by` verilirse o sütuna göre kırılımlı)."""
    if by is None:
        return pd.DataFrame({"count": {s: int(stage[s].sum()) for s in STAGES}}).T
    sonuc = pd.DataFrame({s: stage[stage[s]].groupby(by).size() for s in STAGES}).fillna(0).astype(int)
    return sonuc


def family_table(stage: pd.DataFrame) -> pd.DataFrame:
    """Aile × aşama tablosu, modele girenlerin yüzdesi ile (hocanın aile dağılımı isteği)."""
    t = funnel(stage, "aile")
    t["kept_pct"] = (100 * t["in_model"] / t["downloaded"].replace(0, pd.NA)).astype(float).round(1)
    return t.sort_values(["downloaded"], ascending=False)


def loss_reasons(stage: pd.DataFrame) -> pd.DataFrame:
    """Modele girmeyen APK'ların nedenleri (etiket kırılımlı)."""
    t = stage.groupby(["outcome", "etiket"]).size().unstack(fill_value=0)
    t["total"] = t.sum(axis=1)
    t.index = [OUTCOMES.get(i, i) for i in t.index]
    return t.sort_values("total", ascending=False)


def duplicate_packages(stage: pd.DataFrame, only_in_model: bool = True) -> pd.DataFrame:
    """Birden çok APK'sı olan paket adları (aynı uygulamanın farklı sürümleri/imzaları).

    Hocanın kuralı: aynı paket adı veri setinde bir kereden fazla bulunmamalı. Boş paket adı
    (okunamadı) tekrar sayılmaz.
    """
    d = stage[stage["in_model"]] if only_in_model else stage
    d = d[d["paket"] != ""]
    g = d.groupby("paket").agg(n=("sha256", "size"), labels=("etiket", lambda s: ",".join(sorted(set(s)))))
    return g[g["n"] > 1].sort_values("n", ascending=False)


def one_per_package(stage: pd.DataFrame) -> pd.DataFrame:
    """Modeldeki APK'lardan paket başına yalnızca birini tutar (deterministik: en küçük sha256).

    Paket adı boş olanlar elenmez, olduğu gibi kalır. Dönen tablo `in_model` APK'larının
    tekilleştirilmiş halidir; v2 veri setinin kuralını mevcut veri üzerinde denemek içindir.
    """
    d = stage[stage["in_model"]].sort_values("sha256")
    dolu = d[d["paket"] != ""].drop_duplicates("paket", keep="first")
    return pd.concat([dolu, d[d["paket"] == ""]]).sort_values("sha256").reset_index(drop=True)


def group_summary(stage: pd.DataFrame) -> dict[str, int]:
    """Modeldeki APK sayısı ve grup sayısı (grup ≠ APK; karışıklığı önlemek için ayrı verilir)."""
    d = stage[stage["in_model"]]
    return {
        "apks_in_model": len(d),
        "groups_in_model": int(d["grup_id"].replace("", pd.NA).nunique()),
        "distinct_packages": int(d.loc[d["paket"] != "", "paket"].nunique()),
        "one_per_package_would_keep": len(one_per_package(stage)),
    }


def machine_table(runs: pd.DataFrame, apk: pd.DataFrame) -> pd.DataFrame:
    """Hangi worker (bilgisayar) kaç başarılı koşu yaptı, etiket dağılımı ne?

    Etiket dağılımı bilgisayarlar arasında çok farklıysa model "hangi bilgisayar" bilgisini
    öğrenip etiketi tahmin edebilir (makine karışıklığı).
    """
    ok = runs[runs["durum"] == "basarili"].merge(apk[["sha256", "etiket"]], on="sha256")
    t = ok.groupby(["worker", "etiket"]).size().unstack(fill_value=0)
    t["total"] = t.sum(axis=1)
    for c in [c for c in t.columns if c != "total"]:
        t[f"{c}_pct"] = (100 * t[c] / t["total"]).round(1)
    return t


def to_markdown(stage: pd.DataFrame, machines: pd.DataFrame | None = None) -> str:
    """Tüm tabloları tek bir Markdown raporuna birleştirir."""
    gs = group_summary(stage)
    dup = duplicate_packages(stage)
    satirlar = [
        "# Veri akış hunisi\n",
        "Aşamalar sırayla bir öncekinin alt kümesidir. **Grup sayısı APK sayısı değildir**: "
        f"modeldeki {gs['apks_in_model']} APK, {gs['groups_in_model']} gruba bölünür (ADR-0005).\n",
        "## 1) Etikete göre\n",
        funnel(stage, "etiket").to_markdown(),
        "\n## 2) Modele girmeyenlerin nedenleri\n",
        loss_reasons(stage).to_markdown(),
        "\n## 3) Aile × aşama\n",
        family_table(stage).to_markdown(),
        "\n## 4) Paket tekrarları (modeldeki APK'lar)\n",
        f"- Farklı paket adı: **{gs['distinct_packages']}**\n"
        f"- Aynı paket adı birden çok APK'da olan paket sayısı: **{len(dup)}**\n"
        f"- Paket başına tek APK tutulsaydı modelde kalacak APK: **{gs['one_per_package_would_keep']}**\n",
        dup.head(30).to_markdown() if len(dup) else "_Tekrar eden paket yok._",
    ]
    if machines is not None and len(machines):
        satirlar += ["\n## 5) Bilgisayar (worker) × etiket\n", machines.to_markdown()]
    return "\n".join(satirlar) + "\n"


def plot_funnel(stage: pd.DataFrame, yol: Path) -> None:
    """Etikete göre aşama çubuk grafiği (rapora konur)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.container import BarContainer

    t = funnel(stage, "etiket")
    ax = t.T.plot(kind="bar", figsize=(8, 4.5), color={"zararli": "#c0392b", "iyi": "#2e7d32"}, width=0.75)
    for k in ax.containers:
        if isinstance(k, BarContainer):
            ax.bar_label(k, fontsize=8)
    ax.set_xlabel("")
    ax.set_ylabel("APK sayısı")
    ax.set_title("Veri akış hunisi (etikete göre)")
    ax.tick_params(axis="x", rotation=0)
    plt.tight_layout()
    plt.savefig(yol, dpi=150)
    plt.close()


def load_frames(manifest_yolu: Path | None = None) -> Frames:
    """Manifesti ve veritabanını okuyup `Frames` döndürür (tek veritabanı bağımlı yer).

    `manifest_yolu` verilirse o dosya okunur (örnek: v1 hunisini v2 indirmeleri karışmadan üretmek için
    `data/manifest.csv.v1yedek`)."""
    from sqlalchemy import text

    from ..config import ayarlar
    from ..dataset.manifest import Manifest
    from ..db.oturum import motor

    satirlar = Manifest(manifest_yolu or ayarlar().manifest_yolu).satirlar()
    manifest = pd.DataFrame(
        [
            {"sha256": s.sha256, "etiket": s.etiket, "aile": s.aile, "paket": s.paket, "uyumlu": s.uyumlu}
            for s in satirlar
        ]
    )
    with motor().connect() as c:
        apk = pd.read_sql(text("SELECT sha256, etiket, aile, paket, grup_id FROM apk"), c)
        runs = pd.read_sql(
            text(
                "SELECT sha256, ortam, durum, (ozellikler IS NOT NULL) AS has_features, worker "
                "FROM kosu WHERE tekrar = 0 AND sure_hedef = 180"
            ),
            c,
        )
    return Frames(manifest=manifest, apk=apk, runs=runs)


def run(manifest_yolu: Path | None = None) -> None:
    """`python -m dfa veri-hunisi`: tüm tabloları `sonuclar/veri/` altına yazar."""
    from ..config import ayarlar

    cikti = ayarlar().sonuc_dir / "veri"
    cikti.mkdir(parents=True, exist_ok=True)
    f = load_frames(manifest_yolu)
    stage = build_stage_table(f)
    machines = machine_table(f.runs, f.apk)
    stage.to_csv(cikti / "apk_stages.csv", index=False)
    funnel(stage, "etiket").to_csv(cikti / "funnel_by_label.csv")
    family_table(stage).to_csv(cikti / "funnel_by_family.csv")
    loss_reasons(stage).to_csv(cikti / "loss_reasons.csv")
    duplicate_packages(stage).to_csv(cikti / "duplicate_packages.csv")
    machines.to_csv(cikti / "machines.csv")
    plot_funnel(stage, cikti / "funnel.png")
    (cikti / "veri_hunisi.md").write_text(to_markdown(stage, machines), encoding="utf-8")
    log.info("Yazıldı: %s", cikti / "veri_hunisi.md")

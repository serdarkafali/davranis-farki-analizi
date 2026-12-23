"""v4 ana analizi (ADR-0013): anlamlı eylemlerle örnek başına kaçınma ve gürültü kontrollü fark vektörü.

Kurallar v4 verisi toplanmadan ÖNCE sabitlendi (v3 kayıtları keşif için kullanıldı):

1. Örnek başına skor: E = ortamlar arası ortalama Jaccard − max(A içi çap, B içi çap); kümeler
   `ozellik/anlamsal.py` olaylarıdır. APK, E ≥ 0,1 ise "ortama göre davranış değiştiriyor" sayılır.
   Ana hipotez: bu oran zararlılarda iyi huylulardan yüksektir (Fisher kesin testi). İyi huyluların oranı
   yöntemin yanlış alarm oranıdır. E > 0 ve E ≥ 0,4 (Disarm'ın eşiği) duyarlılık analizi olarak verilir.
2. Gürültü kontrollü D: aynı APK'nın tekrarları ortalanınca fark vektöründeki gürültü azalır.
   `D_tek` (tek koşu, B0 − A0) ile `AA_tek` (aynı ortamın iki tekrarı, A1 − A0) yan yana verilir: D gerçekten
   ortam farkı taşıyorsa AA'dan daha ayırt edici olmalıdır.
"""

from __future__ import annotations

import itertools
import logging
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

from ..ozellik.anlamsal import kosu_olaylari, kume_mesafesi
from .veri import vektorlestir

log = logging.getLogger(__name__)
ESIK = 0.1
ESIKLER = (0.0, ESIK, 0.4)  # 0.0: "E > 0"; diğerleri "E >= eşik"
TURLER = ("api", "dns", "baglan", "calistir", "yaz", "sil", "klasor", "tasi")


def esik_asti(E: pd.Series, esik: float) -> pd.Series:
    return E > 0 if esik == 0 else esik <= E


def arka_plani_cikar(kumeler: list[set[str]], oran: float = 0.4) -> list[set[str]]:
    """Koşuların en az `oran` kadarında görünen alan adları sistem trafiğidir; uygulamanın kararı değildir."""
    sayac: Counter[str] = Counter(o for k in kumeler for o in k if o.startswith("dns:"))
    arka = {o for o, n in sayac.items() if n >= oran * len(kumeler)}
    return [k - arka for k in kumeler]


def skorla(A: list[set[str]], B: list[set[str]]) -> dict:
    """Bir APK'nın A ve B tekrarlarından skor ve kararlı farklar.

    `yalniz_B`: B'nin BÜTÜN tekrarlarında olup A'nın hiçbirinde olmayan eylemler (gürültü değil, kararlı fark).
    """
    cap = max(kume_mesafesi(x, y) for G in (A, B) for x, y in itertools.combinations(G, 2))
    arasi = float(np.mean([kume_mesafesi(a, b) for a in A for b in B]))
    return {
        "cap": cap,
        "arasi": arasi,
        "E": arasi - cap,
        "yalniz_A": sorted(A[0].intersection(*A) - B[0].union(*B)),
        "yalniz_B": sorted(B[0].intersection(*B) - A[0].union(*A)),
    }


def skor_tablosu(df: pd.DataFrame, min_tekrar: int = 2) -> pd.DataFrame:
    """`df`: sha256, etiket, aile, ortam, olaylar (küme). Her ortamda en az `min_tekrar` koşusu olan APK'lar."""
    satirlar = []
    for sha, g in df.groupby("sha256"):
        A, B = (list(g.loc[g["ortam"] == o, "olaylar"]) for o in ("A", "B"))
        if len(A) < min_tekrar or len(B) < min_tekrar:
            continue
        ilk = g.iloc[0]
        satirlar.append(
            {"sha256": sha, "etiket": ilk["etiket"], "aile": ilk["aile"], "nA": len(A), "nB": len(B)}
            | skorla(A, B)
        )
    return pd.DataFrame(satirlar)


def oran_testi(s: pd.DataFrame) -> pd.DataFrame:
    """Her eşik için zararlı ve iyi huylu oranı + tek yönlü Fisher testi (zararlı > iyi)."""
    z, i = s[s.etiket == "zararli"], s[s.etiket == "iyi"]
    satirlar = []
    for e in ESIKLER:
        nz, ni = int(esik_asti(z.E, e).sum()), int(esik_asti(i.E, e).sum())
        satir: dict = {"esik": "E > 0" if e == 0 else f"E >= {e}", "ana_test": e == ESIK}
        for ad, n, g in (("zararli", nz, z), ("iyi", ni, i)):
            satir[ad] = f"{n}/{len(g)}"
            if len(g):
                a = stats.binomtest(n, len(g)).proportion_ci(method="wilson")
                satir[f"{ad}_yuzde"] = f"{100 * n / len(g):.1f} [{100 * a.low:.1f}–{100 * a.high:.1f}]"
        if len(z) and len(i):
            satir["p_fisher"] = float(
                stats.fisher_exact([[nz, len(z) - nz], [ni, len(i) - ni]], alternative="greater").pvalue
            )
        satirlar.append(satir)
    return pd.DataFrame(satirlar)


def anlam_ozellikleri(s: pd.DataFrame) -> pd.DataFrame:
    """Kararlı farkları modele uygun az sayıda sütuna çevirir (tür başına kaç eylem yalnızca A'da / B'de)."""
    X = pd.DataFrame({"AN__E": s["E"], "AN__arasi": s["arasi"], "AN__cap": s["cap"]})
    for yon in ("yalniz_A", "yalniz_B"):
        for t in TURLER:
            X[f"AN__{yon}_{t}"] = [np.log1p(sum(o.startswith(t + ":") for o in x)) for x in s[yon]]
    return X.reset_index(drop=True)


def tekrar_kumeleri(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Her ortamda en az iki tekrarı olan APK'lar için ortalama ve tek koşuluk özellik kümeleri.

    `df`: sha256, ortam, tekrar, ozellikler, etiket, aile, grup_id. Dönen `meta` satır sırası kümelerle aynıdır.
    """
    df = df.reset_index(drop=True)
    X = vektorlestir(df)
    parcalar: dict[str, list[np.ndarray]] = {k: [] for k in ("A", "B", "D_tek", "AA_tek")}
    meta = []
    for sha, g in df.sort_values("tekrar").groupby("sha256"):
        a, b = (g.index[g["ortam"] == o] for o in ("A", "B"))
        if len(a) < 2 or len(b) < 2:
            continue
        parcalar["A"].append(X.loc[a].to_numpy().mean(axis=0))
        parcalar["B"].append(X.loc[b].to_numpy().mean(axis=0))
        parcalar["D_tek"].append((X.loc[b[0]] - X.loc[a[0]]).to_numpy())
        parcalar["AA_tek"].append((X.loc[a[1]] - X.loc[a[0]]).to_numpy())
        ilk = g.iloc[0]
        meta.append({"sha256": sha, "grup_id": ilk["grup_id"], "y": int(ilk["etiket"] == "zararli")})
    t = {k: pd.DataFrame(np.array(v), columns=[f"{k}__{c}" for c in X.columns]) for k, v in parcalar.items()}
    D = pd.DataFrame(t["B"].to_numpy() - t["A"].to_numpy(), columns=[f"D__{c}" for c in X.columns])
    kumeler = {
        "A_ort": t["A"],
        "D_ort": D,
        "D_tek": t["D_tek"],
        "AA_tek": t["AA_tek"],
        "A_ort+D_ort": pd.concat([t["A"], D], axis=1),
    }
    return pd.DataFrame(meta), kumeler


CIFTLER = (("A_ort", "A_ort+D_ort"), ("A_ort", "A_ort+Anlam"), ("AA_tek", "D_tek"), ("D_tek", "D_ort"))


def _oku(is_: tuple[str, str]) -> set[str]:
    return kosu_olaylari(Path(is_[0]), is_[1])


def _kosulari_oku(sure: int = 180) -> pd.DataFrame:
    from sqlalchemy import text

    from ..db.oturum import motor

    with motor().connect() as c:
        return pd.read_sql(
            text(
                "SELECT k.sha256, k.ortam, k.tekrar, k.ham_dizin, k.ozellikler, a.etiket, a.aile, a.paket, a.grup_id "
                "FROM kosu k JOIN apk a ON a.sha256=k.sha256 "
                "WHERE k.sure_hedef=:s AND k.durum='basarili' AND k.tekrar < 90"
            ),
            c,
            params={"s": sure},
        )


def _onceki_kume() -> set[str]:
    """v3 keşif kümesi: ölçüm yöntemi bu APK'lara bakılarak geliştirildi; ayrıca dışarıda bırakılıp test edilir."""
    from ..config import ayarlar
    from ..dataset.manifest import Manifest

    yol = ayarlar().data_dir / "manifest_v3.csv"
    return {s.sha256 for s in Manifest(yol).satirlar()} if yol.exists() else set()


def run(cikti: Path) -> Path:
    from ..dataset.families import normalize_families
    from .egitim import modeller
    from .evaluation import repeated_group_cv
    from .reliability import paired_tests, summarize

    cikti.mkdir(parents=True, exist_ok=True)
    df = _kosulari_oku()
    df = df[[Path(d).exists() for d in df["ham_dizin"]]].reset_index(drop=True)
    if df.empty:
        raise SystemExit("Başarılı koşu yok.")
    log.info("%d koşudan anlamsal olaylar okunuyor (ilk seferde uzun sürer)...", len(df))
    with ProcessPoolExecutor(max_workers=8) as h:
        kumeler = list(h.map(_oku, zip(df["ham_dizin"], df["paket"], strict=True), chunksize=16))
    df["olaylar"] = pd.Series(arka_plani_cikar(kumeler), index=df.index, dtype=object)
    df["aile"] = normalize_families(df["aile"])
    s = skor_tablosu(df)
    if s.empty:
        raise SystemExit("Her ortamda en az 2 tekrar gerekir: python -m dfa calistir --tur 3")
    s.assign(yalniz_A=s.yalniz_A.str.join(" | "), yalniz_B=s.yalniz_B.str.join(" | ")).sort_values(
        "E", ascending=False
    ).to_csv(cikti / "1_ornek_skorlari.csv", index=False)
    test = oran_testi(s)
    test.to_csv(cikti / "2_oran_testi.csv", index=False)
    yeni = s[~s.sha256.isin(_onceki_kume())]
    test_yeni = oran_testi(yeni)
    test_yeni.to_csv(cikti / "2_oran_testi_yeni_apkler.csv", index=False)
    z = s[s.etiket == "zararli"]
    aile = (
        z.assign(kacan=z.E >= ESIK).groupby("aile")["kacan"].agg(apk="size", degistiren="sum").reset_index()
    )
    aile = aile.sort_values(["degistiren", "apk"], ascending=False)
    aile.to_csv(cikti / "3_aileler.csv", index=False)
    vaka = z[z.E >= ESIK].sort_values("E", ascending=False).head(25)
    vaka = pd.DataFrame(
        {
            "apk": vaka.sha256.str[:10],
            "aile": vaka.aile,
            "E": vaka.E.round(2),
            "yalniz_A": vaka.yalniz_A.map(lambda x: ", ".join(x[:4]).replace("|", "/")),
            "yalniz_B": vaka.yalniz_B.map(lambda x: ", ".join(x[:4]).replace("|", "/")),
        }
    )
    auc = roc_auc_score(s.etiket == "zararli", s.E) if s.etiket.nunique() == 2 else float("nan")
    cap = s.groupby("etiket")[["cap", "arasi", "E"]].mean().round(3).reset_index()
    metin = [
        "# Anlamsal kaçınma analizi\n",
        f"APK: {len(s)} (her ortamda en az 2 başarılı koşu). Olay kümeleri: yazılan/silinen dosya, başlatılan "
        "program, ağ hedefi, hassas API. Kurallar ve eşik veri toplanmadan önce sabitlendi (ADR-0013).\n",
        "## 1) Ortama göre davranış değiştiren APK oranı\n",
        "`ana_test` satırı ana hipotezdir; diğer eşikler duyarlılık analizidir. Köşeli parantez: %95 güven "
        "aralığı. İyi huylu oranı, yöntemin yanlış alarm oranı olarak okunur.\n",
        test.to_markdown(index=False),
        f"\nE'nin zararlı/iyi ayırma gücü (AUC): {auc:.3f}\n",
        "\nYalnızca v3 keşif kümesinde OLMAYAN APK'lar (yöntem bunlar hiç görülmeden sabitlendi):\n",
        test_yeni.to_markdown(index=False),
        "\n### Ortalama mesafeler (cap = aynı ortamın tekrar gürültüsü)\n",
        cap.to_markdown(index=False),
        "\n## 2) Davranış değiştiren zararlı aileler\n",
        aile.to_markdown(index=False),
        "\n## 3) Vakalar: yalnızca bir ortamın bütün tekrarlarında görülen eylemler\n",
        vaka.to_markdown(index=False) if len(vaka) else "_Yok._",
    ]

    dfo = df[df["ozellikler"].notna()]
    meta, kume = tekrar_kumeleri(dfo)
    sirali = s.set_index("sha256").reindex(meta["sha256"])
    if len(meta) >= 50 and meta["y"].nunique() == 2 and sirali["E"].notna().all():
        kume["A_ort+Anlam"] = pd.concat([kume["A_ort"], anlam_ozellikleri(sirali)], axis=1)
        y, g = meta["y"].to_numpy(), meta["grup_id"].to_numpy()
        tum = modeller()
        model = tum.get("LightGBM", tum["HistGB"])
        skor = {}
        for ad, X in kume.items():
            skor[ad] = repeated_group_cv(X, y, g, model)
            log.info("%-12s F1=%.4f MCC=%.4f", ad, skor[ad].mean("f1"), skor[ad].mean("mcc"))
        oz = summarize(skor)
        oz.to_csv(cikti / "4_kume_ozeti.csv", index=False)
        pt = paired_tests(skor, CIFTLER)
        pt.to_csv(cikti / "5_eslestirilmis_testler.csv", index=False)
        metin += [
            f"\n## 4) Gürültü kontrollü fark vektörü ({len(y)} APK)\n",
            "`_ort`: tekrarların ortalaması. `D_tek` = B0 − A0. `AA_tek` = A1 − A0 (aynı ortam; yalnızca gürültü). "
            "`Anlam`: kararlı anlamsal farkların tür başına sayıları ve E.\n",
            oz[["feature_set", "f1_mean", "f1_std", "mcc_mean", "mcc_std", "pr_auc_mean"]].to_markdown(
                index=False
            ),
            "\n### Eşleştirilmiş testler (Nadeau–Bengio)\n",
            pt.to_markdown(index=False),
        ]
    else:
        metin.append(
            "\n_Sınıflandırma bölümü atlandı: önce `ozellik-cikar` çalıştırın (en az 50 APK gerekir)._"
        )
    yol = cikti / "anlamsal_rapor.md"
    yol.write_text("\n".join(metin) + "\n", encoding="utf-8")
    return yol

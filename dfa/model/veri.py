"""Koşu özelliklerinden model matrislerini kurar.

Her APK için üç vektör:
  XA = log(1 + A ortamı sayımları)
  XB = log(1 + B ortamı sayımları)
  D  = XB - XA        -> DAVRANIŞ FARK VEKTÖRÜ (hocanın 4. maddesi)
log ölçeği: sayımlar 0..10^6 arası değişiyor; farkın birkaç çok sık çağrı tarafından ezilmemesi için.

Ağ arka plan gürültüsü: pcap DNS listesinde koşuların büyük çoğunluğunda görünen alan adları
(Google servisleri vb.) "arka plan" sayılır ve uygulamanın DNS sayımından çıkarılır.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sqlalchemy import text

from ..dataset.families import normalize_families
from ..db.oturum import motor

log = logging.getLogger(__name__)
GRUPLAR = ("sc", "api", "ag")  # ablation grupları


@dataclass
class Veri:
    meta: pd.DataFrame  # sha256, etiket, aile, grup_id, paket, worker, y (0/1)
    XA: pd.DataFrame
    XB: pd.DataFrame
    sutun_grubu: dict[str, str]  # sütun -> sc | api | ag

    @property
    def D(self) -> pd.DataFrame:
        return self.XB - self.XA

    def subset(self, mask: pd.Series | np.ndarray) -> Veri:
        """`mask` doğru olan APK'lardan oluşan yeni bir `Veri` döndürür (satır sırası korunur)."""
        m = np.asarray(mask, dtype=bool)
        return Veri(
            meta=self.meta[m].reset_index(drop=True),
            XA=self.XA[m].reset_index(drop=True),
            XB=self.XB[m].reset_index(drop=True),
            sutun_grubu=self.sutun_grubu,
        )

    def kume(self, ad: str, gruplar: tuple[str, ...] = GRUPLAR) -> pd.DataFrame:
        """Özellik kümeleri: A | B | D | Dapi | Dik | Dikapi ve bunların "+" ile birleşimleri (ör. A+Dik)."""
        sutunlar = [c for c in self.XA.columns if self.sutun_grubu[c] in gruplar]
        api = [c for c in sutunlar if self.sutun_grubu[c] in ("api", "ag")]
        ikili = (self.XB[sutunlar] > 0).astype(int) - (self.XA[sutunlar] > 0).astype(int)
        par = {
            "A": self.XA[sutunlar].add_prefix("A__"),
            "B": self.XB[sutunlar].add_prefix("B__"),
            "D": self.D[sutunlar].add_prefix("D__"),
            # ADR-0012: D'nin alternatif tanımları
            "Dapi": self.D[api].add_prefix("Dapi__"),
            "Dik": ikili.add_prefix("Dik__"),
            "Dikapi": ikili[api].add_prefix("Dikapi__"),
        }
        return pd.concat([par[p] for p in ad.split("+")], axis=1)


def kosulari_oku(tekrar: int = 0, sure: int = 180, durumlar=("basarili",)) -> pd.DataFrame:
    sql = text("""
        SELECT k.sha256, k.ortam, k.durum, k.ozellikler, k.cpu_ort, k.ram_maks_mb, k.bitis - k.baslangic AS sure_sn,
               a.etiket, a.aile, a.grup_id, a.paket, k.worker
        FROM kosu k JOIN apk a ON a.sha256 = k.sha256
        WHERE k.tekrar = :t AND k.sure_hedef = :s AND k.ozellikler IS NOT NULL AND k.durum = ANY(:d)""")
    with motor().connect() as c:
        return pd.read_sql(sql, c, params={"t": tekrar, "s": sure, "d": list(durumlar)})


def _duzlestir(o: dict, arka_plan: set[str], kesit: str | None, bigramlar: set[str]) -> dict[str, float]:
    v: dict[str, float] = {}
    if kesit:  # süre deneyi: sadece ilk `kesit` saniyedeki sayımlar
        for ad, n in (o.get("sc_kesit", {}).get(kesit) or {}).items():
            v[f"sc_{ad}"] = n
        for ad, n in (o.get("frida_kesit", {}).get(kesit) or {}).items():
            v[ad] = n
        return v
    for ad, n in (o.get("sc") or {}).items():
        v[f"sc_{ad}"] = n
    for ad, n in (o.get("sc_hata") or {}).items():
        v[f"sc_hata_{ad}"] = n
    for ad, n in (o.get("sc_bi") or {}).items():
        if ad in bigramlar:
            v[f"sc_bi_{ad}"] = n
    v["sc_toplam"] = o.get("sc_toplam", 0)
    for ad, n in (o.get("api") or {}).items():
        v[f"api_{ad}"] = n
    for ad, n in (o.get("kontrol") or {}).items():
        v[f"kontrol_{ad}"] = n
    v["kontrol_toplam"] = sum((o.get("kontrol") or {}).values())
    for ad, n in (o.get("ag") or {}).items():
        v[f"ag_{ad}"] = n
    for ad, n in (o.get("pcap") or {}).items():
        v[f"ag_pcap_{ad}"] = n
    on_plan = [d for d in o.get("pcap_dns_listesi", []) if d not in arka_plan]
    v["ag_pcap_dns_onplan"] = len(on_plan)
    v["ag_frida_dns_onplan"] = len([d for d in o.get("ag_dns_listesi", []) if d not in arka_plan])
    v["uygulama_oldu"] = 1 if (o.get("meta") or {}).get("pid_olu_sn", -1) >= 0 else 0
    return v


def _grup(sutun: str) -> str:
    if sutun.startswith("sc_"):
        return "sc"
    if sutun.startswith("ag_"):
        return "ag"
    return "api"  # api_*, kontrol_*, uygulama_oldu


def vektorlestir(df: pd.DataFrame, kesit: str | None = None, min_belge: int = 5) -> pd.DataFrame:
    """Koşu satırlarının `ozellikler` JSON'unu sayısal özellik tablosuna çevirir (satır sırası `df` ile aynı).

    Sözlük (arka plan alan adları, en yaygın 300 bigram, en az `min_belge` koşuda görülen sütunlar) verilen
    satırların hepsinden kurulur. İki kampanyayı karşılaştırırken satırlar birlikte verilmelidir ki iki taraf
    aynı sütunlarla ölçülsün. Sayımlara `log1p` uygulanır (bkz. ADR-0004).
    """
    # Arka plan alan adları: koşuların %40'ından fazlasında görünenler (uygulamadan bağımsız sistem trafiği)
    sayac: Counter = Counter()
    for o in df["ozellikler"]:
        sayac.update(set(o.get("pcap_dns_listesi", [])) | set(o.get("ag_dns_listesi", [])))
    arka_plan = {d for d, n in sayac.items() if n >= 0.4 * len(df)}
    # Bigram sözlüğü: belge frekansına göre en yaygın 300
    bi: Counter = Counter()
    for o in df["ozellikler"]:
        bi.update((o.get("sc_bi") or {}).keys())
    bigramlar = {b for b, _ in bi.most_common(300)}

    satirlar = [_duzlestir(o, arka_plan, kesit, bigramlar) for o in df["ozellikler"]]
    X = pd.DataFrame(satirlar).fillna(0.0)
    # Bazı modeller (LightGBM) sütun adında ':' '>' '.' gibi karakter kabul etmiyor
    X.columns = [re.sub(r"[^0-9A-Za-z_]", "_", c) for c in X.columns]
    X = X.T.groupby(level=0).sum().T
    # çok nadir sütunları at (gürültü)
    belge = (X > 0).sum()
    X = X.loc[:, belge >= min_belge]
    log.debug("Arka plan alan adı: %d", len(arka_plan))
    return pd.DataFrame(np.log1p(X.clip(lower=0)), index=X.index, columns=X.columns)


def veri_kur(tekrar: int = 0, sure: int = 180, kesit: str | None = None, min_belge: int = 5) -> Veri:
    df = kosulari_oku(tekrar, sure)
    if df.empty:
        raise SystemExit("Özelliği çıkarılmış başarılı koşu yok. Önce: python -m dfa ozellik-cikar")
    X = vektorlestir(df, kesit, min_belge)
    X.index = pd.MultiIndex.from_arrays([df["sha256"], df["ortam"]])
    A = pd.DataFrame(X.xs("A", level=1))
    B = pd.DataFrame(X.xs("B", level=1))
    ortak = A.index.intersection(B.index)  # iki ortamda da başarılı olan APK'lar
    A, B = A.loc[ortak].sort_index(), B.loc[ortak].sort_index()
    meta = (
        df.sort_values("ortam")  # A koşusunun worker'ı esas alınır (iki ortam aynı çiftte koşar)
        .drop_duplicates("sha256")
        .set_index("sha256")
        .loc[ortak, ["etiket", "aile", "grup_id", "paket", "worker"]]
        .sort_index()
        .reset_index()
    )
    meta["aile"] = normalize_families(meta["aile"])
    meta["y"] = (meta["etiket"] == "zararli").astype(int)
    log.info(
        "Model verisi: %d APK (%d zararlı, %d iyi), %d özellik",
        len(meta),
        meta.y.sum(),
        (1 - meta.y).sum(),
        A.shape[1],
    )
    return Veri(
        meta=meta,
        XA=A.reset_index(drop=True),
        XB=B.reset_index(drop=True),
        sutun_grubu={c: _grup(c) for c in A.columns},
    )

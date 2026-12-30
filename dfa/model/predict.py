"""Tek bir APK için karar: v4 verisiyle eğitilen LightGBM modeli, yeni bir koşunun özelliklerini değerlendirir.

Değerlendirilen APK (ya da aynı paketi/imzayı taşıyan kardeşi) eğitim verisinde varsa, o grup eğitimden ÇIKARILIR
ve model o an yeniden eğitilir (yaklaşık 1–2 sn). Böylece model hiçbir zaman ezberlediği bir örneği "tahmin" etmez.
Veritabanı ya da emülatör gerektirmez; girdi `sonuclar/v4/veri/` klasörüdür.
"""

from __future__ import annotations

import gzip
import json
import re
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..config import PROJE_KOKU
from ..dataset.manifest import Manifest, ManifestSatiri
from ..db.yukle import HERKESE_ACIK_SERTIFIKALAR, _BirlesimBul
from .egitim import modeller
from .veri import _duzlestir

VERI = PROJE_KOKU / "sonuclar" / "v4" / "veri"
THRESHOLD = 0.5  # rapordaki karar eşiği
MODEL = "LightGBM"


def _clean(name: str) -> str:
    return re.sub(r"[^0-9A-Za-z_]", "_", name)


def label(raw: str) -> str:
    """Özellik adını okunur Türkçeye çevirir: `sc_bi_read>write` -> `Sistem çağrısı sırası: read → write`."""
    for prefix, text in (
        ("sc_hata_", "Hata dönen sistem çağrısı: "),
        ("sc_bi_", "Sistem çağrısı sırası: "),
        ("api_", "Uygulama davranışı: "),
        ("kontrol_", "Ortam kontrolü: "),
        ("ag_", "Ağ: "),
        ("sc_", "Sistem çağrısı: "),
    ):
        if raw.startswith(prefix):
            rest = raw[len(prefix) :]
            rest = {"toplam": "toplam sayı"}.get(rest, rest)
            return text + rest.replace(">", " → ")
    return {"uygulama_oldu": "Uygulama süre dolmadan kapandı"}.get(raw, raw)


@dataclass
class Vocabulary:
    """Eğitim koşularından sabitlenen sütun sözlüğü; yeni koşu aynı sütunlara oturtulur (`vektorlestir` ile aynı kural)."""

    background: set[str]
    bigrams: set[str]
    columns: list[str]
    labels: dict[str, str]

    @classmethod
    def build(cls, runs: list[dict], min_doc: int = 5) -> tuple[Vocabulary, pd.DataFrame]:
        dns: Counter = Counter()
        bi: Counter = Counter()
        for o in runs:
            dns.update(set(o.get("pcap_dns_listesi", [])) | set(o.get("ag_dns_listesi", [])))
            bi.update((o.get("sc_bi") or {}).keys())
        vocab = cls(
            background={d for d, n in dns.items() if n >= 0.4 * len(runs)},
            bigrams={b for b, _ in bi.most_common(300)},
            columns=[],
            labels={},
        )
        X = vocab._table(runs)
        X = X.loc[:, (X > 0).sum() >= min_doc]
        vocab.columns = list(X.columns)
        return vocab, pd.DataFrame(np.log1p(X.clip(lower=0)), columns=X.columns)

    def _table(self, runs: list[dict]) -> pd.DataFrame:
        rows = []
        for o in runs:
            row: dict[str, float] = {}
            for k, n in _duzlestir(o, self.background, None, self.bigrams).items():
                c = _clean(k)
                self.labels.setdefault(c, label(k))
                row[c] = row.get(c, 0.0) + n
            rows.append(row)
        X = pd.DataFrame(rows).fillna(0.0)
        return X[sorted(X.columns)]

    def transform(self, runs: list[dict]) -> pd.DataFrame:
        X = self._table(runs).reindex(columns=self.columns, fill_value=0.0)
        return pd.DataFrame(np.log1p(X.clip(lower=0)), columns=self.columns)


class Predictor:
    def __init__(self, folder: Path = VERI) -> None:
        self.info: dict[str, ManifestSatiri] = {
            s.sha256: s for s in Manifest(folder / "manifest_v4.csv").satirlar()
        }
        self._groups = _BirlesimBul()
        for s in self.info.values():
            for key in self._keys(s.sha256, s.paket, s.sertifika_sha256):
                self._groups.birlestir("sha:" + s.sha256, key)
        with gzip.open(folder / "ozellikler_tur1.jsonl.gz", "rt", encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        self.vocab, X = Vocabulary.build([r["ozellikler"] for r in rows])
        self.runs: dict[str, dict[str, dict]] = {"A": {}, "B": {}}
        pos: dict[str, dict[str, int]] = {"A": {}, "B": {}}
        for i, r in enumerate(rows):
            self.runs[r["ortam"]][r["sha256"]] = r["ozellikler"]
            pos[r["ortam"]][r["sha256"]] = i
        self.shas = sorted(pos["A"].keys() & pos["B"].keys())
        self.X = {
            e: X.iloc[[pos[e][s] for s in self.shas]].reset_index(drop=True).add_prefix(f"{e}__")
            for e in "AB"
        }
        self.y = np.array([self.info[s].etiket == "zararli" for s in self.shas], dtype=int)
        self.group = np.array([self._groups.bul("sha:" + s) for s in self.shas])
        self._cache: dict[tuple, tuple[Any, int, float]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _keys(sha: str, package: str, cert: str) -> list[str]:
        keys = ["sha:" + sha]
        if package:
            keys.append("pkt:" + package)
        if cert and cert not in HERKESE_ACIK_SERTIFIKALAR:
            keys.append("crt:" + cert)
        return keys

    def _related(self, sha: str, package: str, cert: str) -> frozenset[str]:
        known = self._groups.ebeveyn
        return frozenset(self._groups.bul(k) for k in self._keys(sha, package, cert) if k in known)

    def _fit(self, env: str, excluded: frozenset[str]) -> tuple[Any, int, float]:
        with self._lock:
            key = (env, excluded & set(self.group))
            if key not in self._cache:
                keep = ~np.isin(self.group, list(excluded))
                t0 = time.perf_counter()
                model = modeller()[MODEL].fit(self.X[env][keep], self.y[keep])
                self._cache[key] = (model, int(keep.sum()), time.perf_counter() - t0)
            return self._cache[key]

    def predict(self, env: str, run: dict, sha: str, package: str = "", cert: str = "", top: int = 8) -> dict:
        """`run`: `kosu_ozellik` çıktısı. Skor 0–1 arasıdır; 1'e yaklaştıkça "zararlı"."""
        model, n, seconds = self._fit(env, self._related(sha, package, cert))
        x = self.vocab.transform([run]).add_prefix(f"{env}__")
        score = float(model.predict_proba(x)[0, 1])
        contrib = model.booster_.predict(x, pred_contrib=True)[0][:-1]  # SHAP; son sütun taban değerdir
        order = np.argsort(-np.abs(contrib))[:top]
        return {
            "score": score,
            "malicious": score >= THRESHOLD,
            "train_apks": n,
            "excluded": len(self.shas) - n,
            "train_seconds": round(seconds, 2),
            "reasons": [
                {
                    "label": self.vocab.labels[self.vocab.columns[i]],
                    "count": round(float(np.expm1(x.iloc[0, i]))),
                    "effect": round(float(contrib[i]), 3),
                }
                for i in order
            ],
        }


def compare(a: dict, b: dict) -> dict:
    """İki koşunun okunur karşılaştırması: izlenen davranışlar, ortam kontrolleri ve ağ (sayılar A | B)."""

    def table(key: str) -> list[dict]:
        x, y = a.get(key) or {}, b.get(key) or {}
        rows = [{"name": k, "A": int(x.get(k, 0)), "B": int(y.get(k, 0))} for k in set(x) | set(y)]
        return sorted(rows, key=lambda r: (-(r["A"] + r["B"]), r["name"]))

    net = [
        {"name": text, "A": int((a.get("ag") or {}).get(k, 0)), "B": int((b.get("ag") or {}).get(k, 0))}
        for k, text in (
            ("dns_tekil", "Sorulan farklı alan adı"),
            ("connect_tekil", "Bağlanılan farklı adres"),
            ("url_sayi", "Açılan URL"),
            ("gonderilen_bayt", "Gönderilen bayt"),
        )
    ]
    return {
        "api": table("api"),
        "checks": table("kontrol"),
        "net": net,
        "syscalls": {"A": int(a.get("sc_toplam", 0)), "B": int(b.get("sc_toplam", 0))},
        "domains": {
            "A": list(a.get("ag_dns_listesi", []))[:20],
            "B": list(b.get("ag_dns_listesi", []))[:20],
        },
    }

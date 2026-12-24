"""Pozitif kontrol: boru hattı BİLİNEN bir kaçınmayı yakalıyor mu? (ADR-0013)

Kaynağı `pozitif_kontrol/` klasöründe olan üç zararsız APK, gerçek örneklerle aynı koşu koduyla çalıştırılır.
Geçme ölçütleri koşudan önce sabittir. Bu sınav geçilmeden bulunan "fark yok" sonucu yorumlanamaz: fark
gerçekten yok mu, yoksa ölçüm mü kör, ayırt edilemez.
"""

from __future__ import annotations

import gzip
import logging
from pathlib import Path

import pandas as pd

from ..config import PROJE_KOKU
from ..dataset.apk_meta import sha256_hex
from ..db.modeller import Apk
from ..model.semantic import ESIK, skorla
from ..ozellik.anlamsal import kosu_olaylari

log = logging.getLogger(__name__)
SURE = 60
YUK = "dns:komut-a.kontrol.example"  # gizlenen davranışın işareti
# ad -> (açıklama, E'nin eşiği aşması bekleniyor mu)
BEKLENEN = {
    "acik": ("hiçbir şeyi kontrol etmez", False),
    "emulator": ("emülatör görürse susar", True),
    "arac": ("Frida ya da strace görürse susar", False),
}


def degerlendir(ad: str, A: list[set[str]], B: list[set[str]]) -> dict:
    s = skorla(A, B)
    aciklama, beklenen = BEKLENEN[ad]
    return {
        "apk": ad,
        "davranis": aciklama,
        "E": round(s["E"], 3),
        "cap": round(s["cap"], 3),
        "yuk_A": f"{sum(YUK in x for x in A)}/{len(A)}",
        "yuk_B": f"{sum(YUK in x for x in B)}/{len(B)}",
        "beklenen": f"E >= {ESIK}" if beklenen else f"E < {ESIK}",
        "sonuc": "GEÇTİ" if (s["E"] >= ESIK) == beklenen else "KALDI",
    }


def dns_kancasi_calisiyor(dizin: Path) -> bool:
    """Java'dan yapılan ad sorgusunu Frida kancası gördü mü? (v1–v3'te görmüyordu.)"""
    yol = dizin / "frida.jsonl.gz"
    if not yol.exists():
        return False
    with gzip.open(yol, "rt", encoding="utf-8", errors="replace") as f:
        return any('"a": "dns"' in s and "sunucu-a.kontrol.example" in s for s in f)


def run(cikti: Path, tekrar: int = 3) -> Path:
    from .worker import _emulatorleri_ac, _kapat, cift_analiz

    if tekrar < 2:
        raise SystemExit("En az 2 tekrar gerekir")
    cikti.mkdir(parents=True, exist_ok=True)
    satirlar = []
    dns_ok = {"A": False, "B": False}
    a, b = _emulatorleri_ac(0)
    try:
        for ad in BEKLENEN:
            yol = PROJE_KOKU / "pozitif_kontrol" / "apk" / f"kontrol_{ad}.apk"
            apk = Apk(
                sha256=sha256_hex(yol.read_bytes()), paket=f"dfa.kontrol.{ad}", etiket="iyi", aile="kontrol"
            )
            kume: dict[str, list[set[str]]] = {"A": [], "B": []}
            for t in range(tekrar):
                for s in cift_analiz(a, b, apk, yol, sure=SURE, tekrar=t, kaydet=False):
                    log.info("%s t=%d %s=%s %s", ad, t, s.ortam, s.durum, s.hata)
                    if s.durum == "basarili":
                        dns_ok[s.ortam] |= dns_kancasi_calisiyor(Path(s.ham_dizin))
                        kume[s.ortam].append(kosu_olaylari(Path(s.ham_dizin), apk.paket, onbellek=False))
            if min(len(x) for x in kume.values()) < 2:
                satirlar.append(
                    {"apk": ad, "davranis": BEKLENEN[ad][0], "sonuc": "KALDI (koşular başarısız)"}
                )
            else:
                satirlar.append(degerlendir(ad, kume["A"], kume["B"]))
    finally:
        _kapat(a, b)
    tablo = pd.DataFrame(satirlar)
    tablo.to_csv(cikti / "pozitif_kontrol.csv", index=False)
    gecti = bool((tablo["sonuc"] == "GEÇTİ").all()) and all(dns_ok.values())
    metin = [
        "# Pozitif kontrol: boru hattı bilinen kaçınmayı yakalıyor mu?\n",
        f"Üç zararsız test APK'sı, her ortamda {tekrar} kez, {SURE} sn. `yuk_*`: gizlenen davranışın görüldüğü "
        "koşu sayısı. Ölçütler koşudan önce belirlendi.\n",
        tablo.to_markdown(index=False),
        f"\nAd sorgusu (DNS) kancası: A {'çalışıyor' if dns_ok['A'] else 'ÇALIŞMIYOR'}, "
        f"B {'çalışıyor' if dns_ok['B'] else 'ÇALIŞMIYOR'}\n",
        f"\n**Genel sonuç: {'GEÇTİ' if gecti else 'KALDI'}**\n",
        "`arac` satırı bilinen bir sınırı gösterir: Frida ve strace iki ortamda da vardır. `yuk_A` ve `yuk_B` "
        "ikisi de 0 ise, araçları arayan bir zararlı iki ortamda da susar ve A–B farkında GÖRÜNMEZ.\n",
    ]
    yol_md = cikti / "pozitif_kontrol.md"
    yol_md.write_text("\n".join(metin), encoding="utf-8")
    log.info(
        "\n%s\nDNS kancası: %s\nGENEL SONUÇ: %s",
        tablo.to_string(index=False),
        dns_ok,
        "GEÇTİ" if gecti else "KALDI",
    )
    return yol_md

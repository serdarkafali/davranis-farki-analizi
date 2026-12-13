"""VirusTotal ile "bu APK temiz mi?" kontrolü (iyi huylu APK'lar için; hocanın 5. maddesi).

Yalnızca SHA-256 ile sorgulanır; dosya YÜKLENMEZ (gizlilik ve kota). VirusTotal'ın bilmediği bir
dosya `bilinmiyor` olarak işaretlenir: temiz DEĞİL, bilinmiyor.

Ücretsiz API sınırı: dakikada 4, günde 500 sorgu. Bu yüzden:
  * istekler arasında en az `aralik_sn` bekler (varsayılan 15,5 sn),
  * her sonuç diskte önbelleğe alınır (aynı SHA-256 bir daha sorulmaz; yeniden başlatılabilir),
  * günlük kota dolarsa `VtKotaAsildi` fırlatılır; komut ertesi gün kaldığı yerden devam eder.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

URL = "https://www.virustotal.com/api/v3/files/{sha256}"


class VtKotaAsildi(RuntimeError):
    """Günlük (ya da kalıcı) kota doldu; bugün devam edilemez."""


@dataclass(frozen=True)
class VtSonuc:
    sha256: str
    durum: str  # "temiz" | "zararli" | "bilinmiyor"
    kotu: int = 0  # "malicious" diyen motor sayısı
    supheli: int = 0  # "suspicious" diyen motor sayısı
    toplam: int = 0  # sonuç veren motor sayısı


def durum_belirle(kotu: int, en_fazla_kotu: int = 0) -> str:
    """`kotu` motor sayısı eşiği aşmıyorsa temiz. Varsayılan eşik 0: tek bir motor bile işaretlediyse temiz değil."""
    return "temiz" if kotu <= en_fazla_kotu else "zararli"


class VtIstemci:
    def __init__(
        self,
        api_key: str,
        onbellek: Path | None = None,
        http: httpx.Client | None = None,
        aralik_sn: float = 15.5,
        uyku: Callable[[float], None] = time.sleep,
        saat: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = http or httpx.Client(timeout=30.0)
        self._anahtar = api_key
        self._aralik = aralik_sn
        self._uyku = uyku
        self._saat = saat
        self._kilit = threading.Lock()  # istekler tek tek ve aralıklı gitsin
        self._son_istek = -1e9
        self._onbellek_yolu = onbellek
        self._onbellek: dict[str, VtSonuc] = {}
        if onbellek is not None and onbellek.exists():
            for satir in onbellek.read_text(encoding="utf-8").splitlines():
                if satir.strip():
                    d = json.loads(satir)
                    self._onbellek[d["sha256"]] = VtSonuc(**d)

    def onbellekte_mi(self, sha256: str) -> bool:
        return sha256.lower() in self._onbellek

    def sorgula(self, sha256: str) -> VtSonuc:
        sha256 = sha256.lower()
        if sha256 in self._onbellek:
            return self._onbellek[sha256]
        with self._kilit:
            if sha256 in self._onbellek:  # beklerken başka iş parçacığı sorgulamış olabilir
                return self._onbellek[sha256]
            bekle = self._aralik - (self._saat() - self._son_istek)
            if bekle > 0:
                self._uyku(bekle)
            sonuc = self._istek(sha256)
            self._son_istek = self._saat()
            self._kaydet(sonuc)
            return sonuc

    def _istek(self, sha256: str, deneme: int = 3) -> VtSonuc:
        for i in range(deneme):
            r = self._http.get(URL.format(sha256=sha256), headers={"x-apikey": self._anahtar})
            if r.status_code == 404:
                return VtSonuc(sha256, "bilinmiyor")
            if r.status_code == 200:
                istatistik = r.json()["data"]["attributes"].get("last_analysis_stats", {})
                kotu = int(istatistik.get("malicious", 0))
                return VtSonuc(
                    sha256,
                    durum_belirle(kotu),
                    kotu=kotu,
                    supheli=int(istatistik.get("suspicious", 0)),
                    toplam=sum(int(v) for v in istatistik.values()),
                )
            if r.status_code == 429:
                if "QuotaExceeded" in r.text or i == deneme - 1:
                    raise VtKotaAsildi(f"VirusTotal kotası doldu (HTTP 429): {r.text[:120]}")
                log.warning("VirusTotal hız sınırı; 60 sn bekleniyor")
                self._uyku(60)
                continue
            if r.status_code in (401, 403):
                raise VtKotaAsildi(
                    f"VirusTotal anahtarı reddedildi (HTTP {r.status_code}); VT_API_KEY'i kontrol edin"
                )
            r.raise_for_status()
        raise VtKotaAsildi("VirusTotal yanıt vermedi")

    def _kaydet(self, sonuc: VtSonuc) -> None:
        self._onbellek[sonuc.sha256] = sonuc
        if self._onbellek_yolu is not None:
            self._onbellek_yolu.parent.mkdir(parents=True, exist_ok=True)
            with self._onbellek_yolu.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(sonuc)) + "\n")

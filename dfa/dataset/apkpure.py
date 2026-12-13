"""APKPure'dan (ve yerel klasörden) ikinci bir iyi huylu APK kaynağı toplar.

Neden ikinci kaynak? v1'de bütün iyi huylu APK'lar F-Droid'den, bütün zararlılar MalwareBazaar'dan
geliyordu. Model bu durumda "zararlı mı?" yerine "hangi kaynaktan?" sorusunu da öğrenebilir
(kaynak karıştırıcı etkeni). APKPure, Google Play'deki gerçek ticari uygulamaları yansıtır; böylece
iyi huylu sınıf yalnızca küçük, açık kaynaklı uygulamalardan oluşmaz.

Sınırlar (bilerek):
  * Yalnızca DÜZ APK alınır. Büyük uygulamaların çoğu APKPure'da "XAPK" (bölünmüş paket) olarak
    gelir; hattımız tek APK kurar, bu yüzden XAPK'lar elenir ve nedeni kaydedilir.
  * Her APK SHA-256 ile VirusTotal'da sorgulanır (anahtar `.env` içinde `VT_API_KEY`).
    "zararlı" çıkan elenir; VirusTotal'ın bilmediği dosya `bilinmiyor` olarak işaretlenir ve
    seçim aşamasında (`dfa v2-sec`) kabul edilip edilmeyeceği ayrıca belirlenir.
  * APKPure otomasyonu engellerse (HTTP 403) komut bunu açıkça söyler; çözüm olarak APK'lar elle ya da
    `apkeep` ile bir klasöre indirilip `dfa ice-aktar <klasor>` ile aynı hattan geçirilebilir.
"""

from __future__ import annotations

import io
import logging
import random
import threading
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..config import Ayarlar
from .apk_meta import ApkKimligi, kimlik_cikar, sha256_hex, uyumluluk
from .malwarebazaar import _hedefe_kadar_isle
from .manifest import BasarisizKaydi, Manifest, ManifestSatiri
from .virustotal import VtIstemci, VtKotaAsildi

log = logging.getLogger(__name__)

URL = "https://d.apkpure.com/b/APK/{paket}?version=latest"
MAKS_BOYUT = 80 * 1024 * 1024
ADAY_DOSYASI = Path(__file__).parent / "veri" / "apkpure_adaylar.txt"
KAYNAK = "apkpure"


class EngelDurdur(RuntimeError):
    """APKPure art arda istekleri reddetti; bugun devam etmek bosuna."""


@dataclass(frozen=True)
class Aday:
    paket: str
    kategori: str


def adaylari_oku(yol: Path = ADAY_DOSYASI) -> list[Aday]:
    """`# [kategori]` başlıklı metin dosyasından aday paketleri okur (tekrarlar atılır)."""
    adaylar: list[Aday] = []
    gorulen: set[str] = set()
    kategori = "diger"
    for satir in yol.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if not satir:
            continue
        if satir.startswith("# ["):
            kategori = satir[3:].split("]")[0]
            continue
        if satir.startswith("#") or satir in gorulen:
            continue
        gorulen.add(satir)
        adaylar.append(Aday(satir, kategori))
    return adaylar


def paket_turu(veri: bytes) -> str:
    """ "apk" | "xapk" | "gecersiz". XAPK, içinde `manifest.json` ve .apk dosyaları olan bir zip'tir."""
    try:
        with zipfile.ZipFile(io.BytesIO(veri)) as z:
            adlar = set(z.namelist())
    except zipfile.BadZipFile:
        return "gecersiz"
    if "AndroidManifest.xml" in adlar:
        return "apk"
    if "manifest.json" in adlar or any(a.endswith(".apk") for a in adlar):
        return "xapk"
    return "gecersiz"


def indir(http: httpx.Client, paket: str) -> bytes:
    r = http.get(URL.format(paket=paket))
    r.raise_for_status()
    if len(r.content) > MAKS_BOYUT:
        raise ValueError(f"cok buyuk: {len(r.content) // 1024 // 1024} MB")
    return r.content


def apk_isle(
    ay: Ayarlar,
    manifest: Manifest,
    veri: bytes,
    kaynak: str,
    kategori: str,
    vt: VtIstemci | None,
    kimlik_fn: Callable[[bytes], ApkKimligi] = kimlik_cikar,
) -> tuple[str, str]:
    """Bir APK'yı doğrular, VirusTotal'a sorar ve manifeste ekler. (sonuç, neden) döndürür.

    sonuç: "uyumlu" | "uyumsuz" | "xapk" | "gecersiz" | "vt_zararli" | "zaten_var".
    """
    tur = paket_turu(veri)
    if tur != "apk":
        return tur, "XAPK/bolunmus paket: tek APK kurulamaz" if tur == "xapk" else "gecerli APK degil"
    sha = sha256_hex(veri)
    if manifest.var_mi(sha):
        return "zaten_var", ""
    kimlik = kimlik_fn(veri)
    ok, neden = uyumluluk(kimlik, ay.emu_api_level, ay.emu_arm_translation)
    vt_durum, vt_kotu = "", 0
    if vt is not None:
        sonuc = vt.sorgula(sha)
        vt_durum, vt_kotu = sonuc.durum, sonuc.kotu
        if sonuc.durum == "zararli":
            return "vt_zararli", f"VirusTotal: {sonuc.kotu} motor zararli dedi"
    ay.ham_iyi_dir.mkdir(parents=True, exist_ok=True)
    yol = ay.ham_iyi_dir / f"{sha}.apk"
    yol.write_bytes(veri)
    manifest.ekle(
        ManifestSatiri(
            sha256=sha,
            etiket="iyi",
            aile="benign",
            kaynak=kaynak,
            dosya=str(yol.relative_to(ay.data_dir)),
            boyut=len(veri),
            paket=kimlik.paket,
            min_sdk=kimlik.min_sdk,
            target_sdk=kimlik.target_sdk,
            abiler=";".join(kimlik.abiler),
            sertifika_sha256=kimlik.sertifika_sha256,
            izin_sayisi=kimlik.izin_sayisi,
            internet_izni=int(kimlik.internet_izni),
            uyumlu=int(ok),
            uyumsuzluk_nedeni=neden,
            kategori=kategori,
            vt_durum=vt_durum,
            vt_kotu=vt_kotu,
        )
    )
    return ("uyumlu" if ok else "uyumsuz"), neden


def topla(
    ay: Ayarlar,
    hedef: int,
    is_parcacigi: int = 1,
    bekleme_sn: float = 4.0,
    sogutma_sn: float = 180.0,
    en_fazla_engel: int = 5,
) -> None:
    """APKPure'dan, bu kaynaktan uyumlu `hedef` kadar iyi huylu APK'ya ulaşana dek indirir."""
    manifest = Manifest(ay.manifest_ham_yolu)
    basarisiz = BasarisizKaydi(ay.basarisiz_indirme_yolu)
    vt = VtIstemci(ay.vt_api_key, onbellek=ay.vt_onbellek_yolu) if ay.vt_api_key else None
    if vt is None:
        log.warning("VT_API_KEY yok: VirusTotal kontrolu ATLANIYOR (iyi huylu APK'lar dogrulanmayacak)")
    http = httpx.Client(
        timeout=httpx.Timeout(180.0, connect=20.0),
        follow_redirects=True,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
        },
    )
    atlanacak = manifest.kayitli_paketler() | basarisiz.kalici_paketler(KAYNAK)
    sira = [a for a in adaylari_oku() if a.paket not in atlanacak]
    log.info(
        "APKPure: %d yeni aday paket. Bu kaynaktan uyumlu: %d / hedef %d",
        len(sira),
        manifest.sayi("iyi", KAYNAK),
        hedef,
    )
    engellendi = [0]
    dur_bitis = [0.0]  # engellenince TUM is parcaciklari bu ana kadar bekler (sogutma)
    kilit = threading.Lock()

    def isle(a: Aday) -> str:
        bekle = dur_bitis[0] - time.monotonic()
        if bekle > 0:
            time.sleep(bekle)
        time.sleep(bekleme_sn + random.uniform(0, bekleme_sn / 2))  # noqa: S311 - nazik hiz siniri, guvenlik degil
        try:
            veri = indir(http, a.paket)
            sonuc, neden = apk_isle(ay, manifest, veri, KAYNAK, a.kategori, vt)
        except (VtKotaAsildi, EngelDurdur):
            raise
        except httpx.HTTPStatusError as e:
            kod = e.response.status_code
            if kod in (403, 429):
                with kilit:
                    engellendi[0] += 1
                    dur_bitis[0] = time.monotonic() + sogutma_sn
                    log.warning("APKPure HTTP %d verdi: %d sn sogutma", kod, int(sogutma_sn))
                    if engellendi[0] >= en_fazla_engel:
                        raise EngelDurdur(f"{engellendi[0]} kez engellendi") from e
                return "engel"  # kalici hata degil: kayda yazilmaz, sonraki calistirmada tekrar denenir
            kalici = "kalici:" if kod in (404, 410) else ""
            basarisiz.ekle(f"pkg:{a.paket}", KAYNAK, f"{kalici}HTTP {kod}")
            return "hata"
        except Exception as e:
            basarisiz.ekle(f"pkg:{a.paket}", KAYNAK, f"{type(e).__name__}: {e}")
            return "hata"
        if sonuc in ("xapk", "gecersiz", "vt_zararli"):
            basarisiz.ekle(f"pkg:{a.paket}", KAYNAK, f"kalici:{sonuc}: {neden}")
        return sonuc

    try:
        _hedefe_kadar_isle(
            sira, isle, lambda: manifest.sayi("iyi", KAYNAK), hedef, is_parcacigi, "apkpure iyi huylu"
        )
    except VtKotaAsildi as e:
        log.error("%s. Komutu yarin tekrar calistirin; kaldigi yerden devam eder (VT onbellegi korunur).", e)
    except EngelDurdur as e:
        log.error(
            "APKPure engelledi (%s). Biraz (1-2 saat) bekleyip ayni komutu tekrar calistirin; kaldigi yerden devam eder.",
            e,
        )
    if engellendi[0] >= 3:
        log.warning(
            "APKPure %d istegi reddetti (403/429): otomasyon engellenmis olabilir. "
            "APK'lari elle/apkeep ile bir klasore indirip `dfa ice-aktar <klasor>` kullanin.",
            engellendi[0],
        )


def klasorden_aktar(ay: Ayarlar, klasor: Path, kaynak: str = "manuel") -> dict[str, int]:
    """Bir klasördeki .apk dosyalarını (elle ya da apkeep ile indirilmiş) aynı hattan geçirir."""
    manifest = Manifest(ay.manifest_ham_yolu)
    vt = VtIstemci(ay.vt_api_key, onbellek=ay.vt_onbellek_yolu) if ay.vt_api_key else None
    sayac: dict[str, int] = {}
    for dosya in sorted(klasor.glob("*.apk")):
        try:
            sonuc, _ = apk_isle(ay, manifest, dosya.read_bytes(), kaynak, "diger", vt)
        except VtKotaAsildi as e:
            log.error("%s. Kalan dosyalar yarin islenebilir.", e)
            break
        except Exception as e:
            log.warning("%s islenemedi: %s", dosya.name, e)
            sonuc = "hata"
        sayac[sonuc] = sayac.get(sonuc, 0) + 1
    return sayac

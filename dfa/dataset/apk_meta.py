"""APK'nin icinden kimlik bilgilerini cikarir ve emulatorde calisip calismayacagina karar verir.

Bu bir STATIK ANALIZ DEGILDIR: davranis ozelligi cikarmiyorum. Sadece hocanin istedigi
"Android surumu (minSdk/targetSdk) ve ABI uygunlugu" filtresini ve gruplama icin gereken
paket adi / imza sertifikasini okuyorum.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)
logging.getLogger("androguard").setLevel(logging.ERROR)
try:  # androguard 4.x cok konusur; loguru kullaniyorsa sustur
    from loguru import logger as _lg

    _lg.remove()
except Exception:  # pragma: no cover
    logging.getLogger(__name__).debug("loguru susturulamadı", exc_info=True)

from androguard.core.apk import APK  # noqa: E402

X86_ABILER = {"x86_64", "x86"}
ARM_ABILER = {"arm64-v8a", "armeabi-v7a", "armeabi"}


@dataclass
class ApkKimligi:
    paket: str
    min_sdk: int
    target_sdk: int
    abiler: list[str]
    sertifika_sha256: str
    izin_sayisi: int
    internet_izni: bool


def kimlik_cikar(apk_baytlari: bytes) -> ApkKimligi:
    apk = APK(apk_baytlari, raw=True)
    abiler = sorted(
        {
            parca.split("/")[1]
            for parca in apk.get_files()
            if parca.startswith("lib/") and parca.count("/") >= 2 and parca.endswith(".so")
        }
    )
    izinler = apk.get_permissions() or []
    return ApkKimligi(
        paket=apk.get_package() or "",
        min_sdk=_int(apk.get_min_sdk_version()),
        target_sdk=_int(apk.get_target_sdk_version()),
        abiler=abiler,
        sertifika_sha256=_sertifika_parmak_izi(apk),
        izin_sayisi=len(izinler),
        internet_izni="android.permission.INTERNET" in izinler,
    )


def uyumluluk(kimlik: ApkKimligi, emu_api: int, arm_ceviri: bool) -> tuple[bool, str]:
    """(uyumlu_mu, neden). Neden bos ise uyumludur."""
    if not kimlik.paket:
        return False, "manifest okunamadi"
    if kimlik.min_sdk and kimlik.min_sdk > emu_api:
        return False, f"minSdk {kimlik.min_sdk} > emulator API {emu_api}"
    if kimlik.abiler:
        desteklenen = X86_ABILER | (ARM_ABILER if arm_ceviri else set())
        if not set(kimlik.abiler) & desteklenen:
            return False, f"desteklenmeyen ABI: {','.join(kimlik.abiler)}"
    return True, ""


def sha256_hex(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _sertifika_parmak_izi(apk: APK) -> str:
    """Imza sertifikasinin SHA-256'si. Ayni gelistiricinin uygulamalarini ayni gruba koymak icin."""
    for yontem in ("get_certificates_der_v3", "get_certificates_der_v2"):
        try:
            der_listesi = getattr(apk, yontem)()
            if der_listesi:
                return hashlib.sha256(der_listesi[0]).hexdigest()
        except Exception:
            log.debug("%s okunamadı", yontem, exc_info=True)
            continue
    try:
        sertler = apk.get_certificates()
        if sertler:
            return hashlib.sha256(sertler[0].dump()).hexdigest()
    except Exception:
        log.debug("sertifika okunamadı", exc_info=True)
    return ""

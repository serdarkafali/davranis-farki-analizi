"""Emülatör tarafında gerçekçi ağ (ADR-0010): sahte ağın sertifikasını tanıtma ve "internet var" doğrulaması.

İki ortamda (A ve B) BİREBİR AYNI uygulanır; ağ, ortamlar arasında fark üretmesin diye B katmanı değildir.
Ayar: `.env` içinde `AG_GERCEKCI=1` (yeni kampanyalar için). Kapalıyken v2 davranışı aynen korunur.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from .adb import Adb, AdbHatasi

log = logging.getLogger(__name__)

SISTEM_CA = "/system/etc/security/cacerts"
GECICI = "/data/local/tmp/dfa_ca"


def ca_dosyasi(sahte_ag_kayit: Path) -> Path | None:
    """Sahte ağ konteynerinin ürettiği Android biçimli CA dosyası (`<subject_hash_old>.0`)."""
    adaylar = sorted((sahte_ag_kayit / "ca").glob("*.0"))
    return adaylar[0] if adaylar else None


def ca_betigi(ad: str) -> str:
    """Sistem sertifika klasörünün üzerine, eski sertifikalar + bizim CA'mızı içeren bir tmpfs bağlar.

    Android 11'de /system salt okunurdur; tmpfs bağlamak dosya sistemini değiştirmez ve emülatör anlık
    görüntüye döndüğünde kendiliğinden kaybolur. Zaten bağlıysa (dosya varsa) hiçbir şey yapmaz.
    """
    return (
        f"if [ -f {SISTEM_CA}/{ad} ]; then echo VAR; exit 0; fi; "
        f"rm -rf {GECICI}/certs && mkdir -p {GECICI}/certs && "
        f"cp {SISTEM_CA}/* {GECICI}/certs/ && cp {GECICI}/{ad} {GECICI}/certs/ && "
        f"mount -t tmpfs tmpfs {SISTEM_CA} && cp {GECICI}/certs/* {SISTEM_CA}/ && "
        f"chown root:root {SISTEM_CA}/* && chmod 644 {SISTEM_CA}/* && "
        f"chcon u:object_r:system_file:s0 {SISTEM_CA}/* && "
        f"[ -f {SISTEM_CA}/{ad} ] && echo KURULDU"
    )


def ca_kur(adb: Adb, ca: Path | None) -> str:
    """CA'yı cihazın sistem deposuna ekler. Not döndürür: `ca=ok` | `ca=yok` | `ca=hata:<...>`."""
    if ca is None:
        return "ca=yok"
    try:
        adb.kabuk(f"mkdir -p {GECICI}")
        adb.push(ca, f"{GECICI}/{ca.name}")
        cikti = adb.kabuk(ca_betigi(ca.name), zaman_asimi=30)
    except AdbHatasi as e:
        return f"ca=hata:{e}"[:120]
    return "ca=ok" if ("KURULDU" in cikti or "VAR" in cikti) else f"ca=hata:{cikti.strip()[-80:]}"


def _dogrulandi(adb: Adb) -> bool:
    cikti = adb.kabuk("dumpsys connectivity | grep -c 'VALIDATED'", zaman_asimi=20)
    try:
        return int(cikti.strip().splitlines()[-1]) > 0
    except (ValueError, IndexError):
        return False


def internet_dogrula(adb: Adb, bekle_sn: float = 25.0) -> str:
    """Android'in ağı "internet var" (VALIDATED) saymasını sağlar.

    Anlık görüntü, eski sahte ağın yanlış cevabıyla "internetsiz" durumda donmuş olabilir. HTTP kontrolü
    (generate_204) kullanılsın diye HTTPS kontrolü kapatılır ve ağ arayüzleri kısa süre kapatılıp açılarak
    yeniden doğrulama tetiklenir. Not döndürür: `internet=dogrulandi` | `internet=zaten` | `internet=yok`.
    """
    try:
        adb.kabuk("settings put global captive_portal_use_https 0")
        adb.kabuk("settings put global captive_portal_mode 1")
        if _dogrulandi(adb):
            return "internet=zaten"
        adb.kabuk(
            "svc wifi disable; svc data disable; sleep 1; svc wifi enable; svc data enable", zaman_asimi=30
        )
        bitis = time.time() + bekle_sn
        while time.time() < bitis:
            time.sleep(2)
            if _dogrulandi(adb):
                return "internet=dogrulandi"
    except AdbHatasi as e:
        return f"internet=hata:{e}"[:120]
    return "internet=yok"

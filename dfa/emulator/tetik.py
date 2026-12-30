"""Zararlı akışı tetikleme (ADR-0010): uygulamaya özel erişimleri, gerçek bir kurbanın vereceği gibi vermek.

Neden? Bankacılık trojanlarının çoğu (Cerberus, Alien, Hydra, Ermac, Hook...) Erişilebilirlik (Accessibility)
izni almadan asıl işine başlamaz ve Monkey bu izin ekranlarını geçemez. Kurulumdaki `-g` yalnızca çalışma
zamanı izinlerini verir; aşağıdakiler ise ayrı "özel erişimler"dir.

Uygulama BAŞLADIKTAN sonra verilir (Frida ve strace bağlandıktan sonra): önceden verilseydi sistem servisi
bağlamak için uygulamayı benden önce başlatırdı ve izlenmeyen bir süreç oluşurdu. A ve B'de birebir aynıdır.
Ayar: `.env` içinde `TETIKLE=1`. Sıra: `tetikle_once` (kurulumdan sonra, başlatmadan önce), `tetikle_sonra` (başladıktan sonra).
"""

from __future__ import annotations

import logging

from .adb import Adb, AdbHatasi

log = logging.getLogger(__name__)

ERISILEBILIRLIK = "android.accessibilityservice.AccessibilityService"
BILDIRIM = "android.service.notification.NotificationListenerService"
YONETICI = "android.app.action.DEVICE_ADMIN_ENABLED"
APPOPS = (
    "SYSTEM_ALERT_WINDOW",
    "GET_USAGE_STATS",
    "REQUEST_INSTALL_PACKAGES",
    "WRITE_SETTINGS",
    "MANAGE_EXTERNAL_STORAGE",
)


def bilesenler(cikti: str, paket: str) -> list[str]:
    """`cmd package query-* --components` çıktısından bu pakete ait bileşenleri (paket/sınıf) seçer."""
    sonuc = []
    for satir in cikti.splitlines():
        s = satir.strip()
        if s.startswith(paket + "/") and s not in sonuc:
            sonuc.append(s)
    return sonuc


def _sorgu(adb: Adb, tur: str, eylem: str, paket: str) -> list[str]:
    return bilesenler(adb.kabuk(f"cmd package query-{tur} --components -a {eylem}", zaman_asimi=20), paket)


def tetik_notu(sayac: dict[str, int], hata: str = "") -> list[str]:
    notlar = ["tetik=" + ",".join(f"{k}:{v}" for k, v in sayac.items())]
    return [*notlar, f"tetik_hata={hata}"[:150]] if hata else notlar


def tetikle_once(adb: Adb, paket: str) -> dict[str, int]:
    """Uygulama BAŞLAMADAN önce verilenler: appops, pil istisnası, SMS rolü.

    Bunlar çalışan bir uygulamaya verilirse Android izni uygulamak için süreci öldürür (ör. MANAGE_EXTERNAL_STORAGE
    depolama bağlamasını değiştirir). Pilot koşuda her uygulama ~8,6 sn sonra bu yüzden ölüyordu.
    """
    sayac = {"appops": 0, "sms_rol": 0}
    for op in APPOPS:
        adb.kabuk(f"appops set {paket} {op} allow")
        sayac["appops"] += 1
    adb.kabuk(f"dumpsys deviceidle whitelist +{paket}")
    # Varsayılan SMS uygulaması olmaya uygunsa (SMS_DELIVER alıcısı varsa) rolü al; değilse sistem reddeder.
    adb.kabuk(f"cmd role add-role-holder android.app.role.SMS {paket}", zaman_asimi=20)
    if paket in adb.kabuk("cmd role get-role-holders android.app.role.SMS", zaman_asimi=20):
        sayac["sms_rol"] = 1
    return sayac


def tetikle_sonra(adb: Adb, paket: str) -> dict[str, int]:
    """Uygulama BAŞLADIKTAN sonra verilenler: Erişilebilirlik, bildirim dinleyici, cihaz yöneticisi.

    Önceden verilseydi sistem servisi bağlamak için uygulamayı benden (Frida'dan) önce başlatırdı.
    """
    sayac = {"erisilebilirlik": 0, "bildirim": 0, "yonetici": 0}
    servisler = _sorgu(adb, "services", ERISILEBILIRLIK, paket)
    if servisler:
        adb.kabuk(f"settings put secure enabled_accessibility_services {':'.join(servisler)}")
        adb.kabuk("settings put secure accessibility_enabled 1")
        sayac["erisilebilirlik"] = len(servisler)
    for b in _sorgu(adb, "services", BILDIRIM, paket):
        adb.kabuk(f"cmd notification allow_listener {b}")
        sayac["bildirim"] += 1
    for b in _sorgu(adb, "receivers", YONETICI, paket):
        if "Success" in adb.kabuk(f"dpm set-active-admin --user 0 {b}", zaman_asimi=20):
            sayac["yonetici"] += 1
    return sayac


def guvenli(fn, adb: Adb, paket: str) -> tuple[dict[str, int], str]:
    """Tetikleme adımı koşuyu düşürmez: hata olursa boş sayaç ve hata metni döner."""
    try:
        return fn(adb, paket), ""
    except AdbHatasi as e:
        return {}, str(e)

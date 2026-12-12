"""Ortam B için v1'in eksik bıraktığı sahte kullanıcı verisi: SMS ve takvim (katman `kullanici`),
ve yaygın uygulamalar (katman `uygulama`).

v1'in `temiz_B` snapshot'ı (`yonetici._kullanici_izleri`) zaten 25 kişilik rehber, 30 arama kaydı ve
12 galeri fotoğrafı içerir; bunlar bu katmanın DIŞINDADIR ve her B koşusunda zaten vardır. Aynı
snapshot'a eklenen SMS komutu ise çalışmamıştır (`kullanici_onceki` notunda `sms:0` görülür: Android
SMS sağlayıcısı `content insert`'ü reddeder). Bu katman yalnızca eksikleri tamamlar:

  * 36 SMS (sağlayıcı reddederse emülatör konsolundan gelen SMS ile yedeklenir),
  * 8 takvim olayı.

Veri deterministiktir (sabit tohum): her koşuda B'deki "kişi" aynıdır. Numaralar gerçek kişilere ait
değildir (555 serisi). Komutlar tek bir betikte toplanıp cihazda bir kez çalıştırılır; her adım sonucu
sayılarak doğrulanır ve `notlar` listesine yazılır. Başarısız adım koşuyu çökertmez.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .sensors import EmulatorConsole

if TYPE_CHECKING:
    from .adb import Adb

log = logging.getLogger(__name__)

PERSONA_SEED = 2026
PERSONA_VERSION = "p1.1"
REMOTE_SCRIPT = "/data/local/tmp/dfa_persona.sh"
REMOTE_PHOTO_DIR = "/sdcard/DCIM/Camera"

_SMS_GELEN = (
    "Dogrulama kodunuz: {kod}. Kimseyle paylasmayiniz.",
    "Yarin saat 15:00'te gorusuyoruz, musait misin?",
    "Kargonuz dagitima cikmistir. Takip no: {kod}",
    "Aksam yemege geliyor musun?",
    "Fatura borcunuz {kod} TL'dir. Son odeme tarihi yaklasmaktadir.",
    "Tamamdir, haberlesiriz.",
)
_SMS_GIDEN = (
    "Tamam, geliyorum.",
    "Simdi musait degilim, sonra arayayim.",
    "Tesekkurler!",
    "Olur, gorusuruz.",
)
_OLAYLAR = ("Diş randevusu", "Toplantı", "Ahmet'in doğum günü", "Spor salonu", "Aile yemeği", "Sınav")


@dataclass(frozen=True)
class SmsRecord:
    number: str
    body: str
    incoming: bool
    seconds_ago: int


@dataclass(frozen=True)
class EventRecord:
    title: str
    seconds_from_now: int


@dataclass(frozen=True)
class Persona:
    sms: tuple[SmsRecord, ...]
    events: tuple[EventRecord, ...]


def generate_persona(seed: int = PERSONA_SEED) -> Persona:
    """Sabit tohumla her seferinde aynı SMS ve takvim içeriğini üretir."""
    rng = random.Random(seed)  # noqa: S311 - deterministik veri (güvenlik amaçlı değil)
    numaralar = [f"+90555{rng.randint(1000000, 9999999)}" for _ in range(24)]
    gun = 86400
    sms = []
    for _ in range(36):
        gelen = rng.random() < 0.65
        sablon = rng.choice(_SMS_GELEN if gelen else _SMS_GIDEN)
        sms.append(
            SmsRecord(
                number=rng.choice(numaralar),
                body=sablon.format(kod=rng.randint(100000, 999999)),
                incoming=gelen,
                seconds_ago=rng.randint(1 * gun, 40 * gun),
            )
        )
    events = tuple(EventRecord(rng.choice(_OLAYLAR), rng.randint(-10 * gun, 20 * gun)) for _ in range(8))
    return Persona(tuple(sms), events)


def _kacis(metin: str) -> str:
    """`content insert --bind` değerini kabuğa güvenle geçirmek için tek tırnaklar kaçırılır."""
    return metin.replace("'", "'\\''")


_SA = "?caller_is_syncadapter=true&account_name=Kisisel&account_type=LOCAL"
_SON_ID = "content query --uri {uri} --projection _id --sort '_id DESC' | head -n 1 | sed 's/.*_id=//'"


def build_shell_script(p: Persona, simdi_ms: int) -> str:
    """Önce bu katmanın eklediği eski veriyi (SMS, takvim) siler, sonra yenisini tek seferde ekler.

    Silme neden var? Betik tekrar çalıştırılabilir olmalı (yarım kalan bir önceki koşu veriyi ikiye
    katlamasın). Rehber, arama kaydı ve fotoğraflara DOKUNULMAZ: onlar v1 snapshot'ının parçasıdır.
    Takvim kimliği varsayılmaz, cihazdan okunur.
    """
    ins = "content insert --uri"
    s: list[str] = ["#!/system/bin/sh"]
    s += [
        "content delete --uri content://sms",
        f"content delete --uri 'content://com.android.calendar/events{_SA}'",
        f"content delete --uri 'content://com.android.calendar/calendars{_SA}'",
    ]
    for m in p.sms:
        tarih = simdi_ms - m.seconds_ago * 1000
        s.append(
            f"{ins} content://sms --bind address:s:'{m.number}' --bind body:s:'{_kacis(m.body)}' "
            f"--bind date:l:{tarih} --bind type:i:{1 if m.incoming else 2} --bind read:i:1"
        )
    # Takvim: sağlayıcı yerel bir takvim hesabı ister (sync adapter yetkisiyle eklenir).
    s.append(
        f"{ins} 'content://com.android.calendar/calendars{_SA}' --bind account_name:s:Kisisel "
        "--bind account_type:s:LOCAL --bind name:s:Kisisel --bind calendar_displayName:s:Kisisel "
        "--bind calendar_access_level:i:700 --bind visible:i:1 --bind sync_events:i:1 "
        "--bind calendar_timezone:s:Europe/Istanbul --bind ownerAccount:s:Kisisel"
    )
    s.append("cal=$(" + _SON_ID.format(uri="content://com.android.calendar/calendars") + ")")
    s.append('[ -z "$cal" ] && cal=1')
    for e in p.events:
        bas = simdi_ms + e.seconds_from_now * 1000
        s.append(
            f"{ins} content://com.android.calendar/events --bind calendar_id:i:$cal "
            f"--bind title:s:'{_kacis(e.title)}' --bind dtstart:l:{bas} --bind dtend:l:{bas + 3600_000} "
            "--bind eventTimezone:s:Europe/Istanbul"
        )
    return "\n".join(s) + "\n"


def _say(adb: Adb, uri: str) -> int:
    """Sağlayıcıdaki satır sayısı. Yalnızca `Row:` ile başlayan satırlar sayılır: boş sağlayıcı
    "No result found." yazar ve bu satır sayılırsa 0 yerine 1 çıkardı."""
    cikti = adb.kabuk(f"content query --uri {uri} --projection _id | grep -c '^Row:'").strip()
    return int(cikti) if cikti.isdigit() else -1


def _say_foto(adb: Adb) -> int:
    cikti = adb.kabuk(f"ls {REMOTE_PHOTO_DIR} 2>/dev/null | wc -l").strip()
    return int(cikti) if cikti.isdigit() else -1


def _durumu_say(adb: Adb) -> dict[str, int]:
    return {
        "kisi": _say(adb, "content://com.android.contacts/raw_contacts"),
        "arama": _say(adb, "content://call_log/calls"),
        "sms": _say(adb, "content://sms"),
        "olay": _say(adb, "content://com.android.calendar/events"),
        "foto": _say_foto(adb),
    }


def _sms_konsoldan(port: int, p: Persona, en_cok: int = 24) -> int:
    """`content insert` SMS sağlayıcısında reddedilirse yedek yol: emülatör konsolundan gelen SMS.

    Konsol yalnızca *gelen* ve *şu anki saatli* mesaj üretir; giden SMS ve geçmiş tarih yoktur.
    Yine de "hiç SMS yok" durumundan iyidir ve sonuç notlarda `sms_kaynak=konsol` ile işaretlenir.
    """
    gonderilen = 0
    konsol = EmulatorConsole(port)
    try:
        for m in [x for x in p.sms if x.incoming][:en_cok]:
            konsol.send(f"sms send {m.number} {m.body}")
            gonderilen += 1
    except OSError as e:
        log.warning("konsoldan SMS gönderilemedi: %s", e)
    finally:
        konsol.close()
    return gonderilen


def _sms_bekle(adb: Adb, beklenen: int, en_cok_sn: int = 20) -> int:
    """Konsoldan gelen SMS'ler sağlayıcıya birkaç saniye içinde yazılır; sayı oturana kadar bekler."""
    son = _say(adb, "content://sms")
    for _ in range(en_cok_sn):
        if son >= beklenen:
            break
        time.sleep(1)
        son = _say(adb, "content://sms")
    return son


def apply_user_data(adb: Adb, tmp_dir: Path, port: int | None = None, p: Persona | None = None) -> list[str]:
    """SMS ve takvimi cihaza yükler; sayımları notlar olarak döndürür.

    `kullanici_onceki=`: yüklemeden ÖNCEKİ sayımlar. v1 snapshot'ında kisi:25, arama:30, foto:12 beklenir
    (v1'in kendi sahte verisi); sms:0 ve olay:0 olmalıdır. Başka bir şey görülürse snapshot beklenenden
    farklıdır ve koşu buna göre yorumlanmalıdır.
    """
    p = p or generate_persona()
    simdi_ms = int(time.time() * 1000)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    onceki = _durumu_say(adb)
    notlar = [
        f"persona={PERSONA_VERSION}",
        "kullanici_onceki=" + ",".join(f"{k}:{v}" for k, v in onceki.items()),
    ]
    betik = tmp_dir / "persona.sh"
    betik.write_text(build_shell_script(p, simdi_ms), encoding="utf-8", newline="\n")
    adb.push(betik, REMOTE_SCRIPT)
    adb.kabuk(f"sh {REMOTE_SCRIPT}", zaman_asimi=240)
    sms_beklenen = len(p.sms)
    if _say(adb, "content://sms") < sms_beklenen and port is not None:
        gonderilen = _sms_konsoldan(port, p)
        notlar.append(f"sms_kaynak=konsol:{gonderilen}")
        sms_beklenen = gonderilen
        _sms_bekle(adb, sms_beklenen)
    simdi = _durumu_say(adb)
    notlar.append(f"kullanici_sms={simdi['sms']}/{sms_beklenen}")
    notlar.append(f"kullanici_olay={simdi['olay']}/{len(p.events)}")
    return notlar


def install_persona_apps(adb: Adb, klasor: Path, en_cok: int = 8) -> list[str]:
    """`klasor` içindeki APK'ları kurar (yaygın uygulamalar). Klasör boşsa bunu notlara yazar."""
    apkler = sorted(klasor.glob("*.apk"))[:en_cok] if klasor.is_dir() else []
    if not apkler:
        return ["persona_uygulama=0/0"]
    ok = 0
    for a in apkler:
        basarili, mesaj = adb.kur(a)
        ok += int(basarili)
        if not basarili:
            log.warning("persona uygulaması kurulamadı: %s: %s", a.name, mesaj)
    return [f"persona_uygulama={ok}/{len(apkler)}"]

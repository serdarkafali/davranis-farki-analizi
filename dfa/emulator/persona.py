"""Ortam B için sahte kullanıcı verisi: rehber, arama kaydı, SMS, takvim, fotoğraf (katman `kullanici`)
ve yaygın uygulamalar (katman `uygulama`).

Neden? Zararlılar telefonun "kullanılıyor mu" olduğunu bakarak anlar: boş rehber, hiç SMS yok,
galeri boş ve yaygın uygulamalar kurulu değil ise analiz ortamı olduğundan şüphelenir.

Veri deterministiktir (sabit tohum): her koşuda B'deki "kişi" aynıdır. Böylece B'de görülen farklar
rastgelelikten değil, ortamdan gelir (ablasyon temiz kalır). Telefon numaraları gerçek kişilere ait
değildir; operatör aralığında olmayan 555 serisidir.

Uygulama tarafı (`adb`): komutlar tek bir betikte toplanıp cihazda bir kez çalıştırılır, çünkü her
komut için ayrı adb çağrısı koşu başına dakikalar tutardı. Her adım sonucunu sayarak doğrular ve
`notlar` listesine yazar; başarısız adım koşuyu çökertmez.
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
PERSONA_VERSION = "p1.0"
REMOTE_SCRIPT = "/data/local/tmp/dfa_persona.sh"
REMOTE_PHOTO_DIR = "/sdcard/DCIM/Camera"

_ADLAR = (
    "Ahmet Yılmaz",
    "Ayşe Demir",
    "Mehmet Kaya",
    "Fatma Şahin",
    "Mustafa Çelik",
    "Zeynep Arslan",
    "Emre Doğan",
    "Elif Yıldız",
    "Burak Aydın",
    "Selin Öztürk",
    "Can Kılıç",
    "Derya Aksoy",
    "Oğuz Polat",
    "Merve Koç",
    "Kerem Taş",
    "Gizem Erdem",
    "Barış Güneş",
    "Ece Acar",
    "Onur Bulut",
    "Büşra Çakır",
    "Tolga Özdemir",
    "Hande Kurt",
    "Murat Karaca",
    "Seda Yalçın",
)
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
class Contact:
    name: str
    number: str


@dataclass(frozen=True)
class CallRecord:
    number: str
    call_type: int  # 1=gelen, 2=giden, 3=cevapsız
    seconds_ago: int
    duration_s: int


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
    contacts: tuple[Contact, ...]
    calls: tuple[CallRecord, ...]
    sms: tuple[SmsRecord, ...]
    events: tuple[EventRecord, ...]
    photo_count: int


def generate_persona(seed: int = PERSONA_SEED) -> Persona:
    """Sabit tohumla her seferinde aynı "kullanıcıyı" üretir."""
    rng = random.Random(seed)  # noqa: S311 - deterministik veri (güvenlik amaçlı değil)
    contacts = tuple(Contact(ad, f"+90555{rng.randint(1000000, 9999999)}") for ad in _ADLAR)
    gun = 86400
    calls = tuple(
        CallRecord(
            number=rng.choice(contacts).number,
            call_type=rng.choice((1, 1, 2, 2, 3)),
            seconds_ago=rng.randint(1 * gun, 28 * gun),
            duration_s=rng.randint(8, 540),
        )
        for _ in range(30)
    )
    sms: list[SmsRecord] = []
    for _ in range(36):
        gelen = rng.random() < 0.65
        sablon = rng.choice(_SMS_GELEN if gelen else _SMS_GIDEN)
        sms.append(
            SmsRecord(
                number=rng.choice(contacts).number,
                body=sablon.format(kod=rng.randint(100000, 999999)),
                incoming=gelen,
                seconds_ago=rng.randint(1 * gun, 40 * gun),
            )
        )
    events = tuple(EventRecord(rng.choice(_OLAYLAR), rng.randint(-10 * gun, 20 * gun)) for _ in range(8))
    return Persona(contacts, calls, tuple(sms), events, photo_count=12)


def _kacis(metin: str) -> str:
    """`content insert --bind` değerini kabuğa güvenle geçirmek için tek tırnaklar kaçırılır."""
    return metin.replace("'", "'\\''")


_SA = "?caller_is_syncadapter=true&account_name=Kisisel&account_type=LOCAL"
_SON_ID = "content query --uri {uri} --projection _id --sort '_id DESC' | head -n 1 | sed 's/.*_id=//'"


def build_shell_script(p: Persona, simdi_ms: int) -> str:
    """Önce eski sahte veriyi siler, sonra rehber + arama kaydı + SMS + takvimi tek seferde ekler.

    Silme neden var? Koşu temiz snapshot'tan başlamalı; ama bir gün snapshot yüklenmezse (ya da
    bir önceki betik yarım kaldıysa) veri ikiye katlanırdı. Betik bu yüzden "tekrar çalıştırılabilir"dir.
    Rehberde kimlikler 1..N diye varsayılmaz: her kişi eklenince son kimlik cihazdan okunur, çünkü
    silinen kayıtların kimlikleri yeniden kullanılmaz.
    """
    ins = "content insert --uri"
    s: list[str] = ["#!/system/bin/sh"]
    s += [
        f"content delete --uri 'content://com.android.contacts/raw_contacts{_SA}'",
        "content delete --uri content://call_log/calls",
        "content delete --uri content://sms",
        f"content delete --uri 'content://com.android.calendar/events{_SA}'",
        f"content delete --uri 'content://com.android.calendar/calendars{_SA}'",
        "content delete --uri content://media/external/images/media",
        f"rm -f {REMOTE_PHOTO_DIR}/*",
    ]
    for k in p.contacts:
        s.append(
            f"{ins} content://com.android.contacts/raw_contacts --bind account_type:n: --bind account_name:n:"
        )
        s.append("rid=$(" + _SON_ID.format(uri="content://com.android.contacts/raw_contacts") + ")")
        s.append(
            f"{ins} content://com.android.contacts/data --bind raw_contact_id:i:$rid "
            f"--bind mimetype:s:vnd.android.cursor.item/name --bind data1:s:'{_kacis(k.name)}'"
        )
        s.append(
            f"{ins} content://com.android.contacts/data --bind raw_contact_id:i:$rid "
            f"--bind mimetype:s:vnd.android.cursor.item/phone_v2 --bind data1:s:'{k.number}' --bind data2:i:2"
        )
    for c in p.calls:
        tarih = simdi_ms - c.seconds_ago * 1000
        s.append(
            f"{ins} content://call_log/calls --bind number:s:'{c.number}' --bind type:i:{c.call_type} "
            f"--bind date:l:{tarih} --bind duration:i:{0 if c.call_type == 3 else c.duration_s} --bind new:i:0"
        )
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


def make_photos(hedef: Path, adet: int, seed: int = PERSONA_SEED) -> list[Path]:
    """Gerçek fotoğrafa benzeyen (renk geçişi + bulanık lekeler + gürültü) JPEG'ler üretir.

    Her fotoğraf kendi tohumundan üretilir (`seed`, sıra numarası): dosya adları ve baytlar, önbellekte
    dosya var olsun olmasın aynıdır. (İlk sürümde tek ortak üreteç kullanılıyordu; önbellekteki dosya
    atlanınca üreteç ilerlemiyor, sonraki adlar kayıyordu.)
    """
    from PIL import Image, ImageDraw, ImageFilter  # geç içe aktarma: yalnızca bu katmanda gerekir

    hedef.mkdir(parents=True, exist_ok=True)
    yollar: list[Path] = []
    for i in range(adet):
        rng = random.Random(f"{seed}:{i}")  # noqa: S311 - deterministik veri (güvenlik amaçlı değil)
        ad = hedef / (
            f"IMG_2024{rng.randint(1, 12):02d}{rng.randint(1, 28):02d}_"
            f"{rng.randint(8, 21):02d}{rng.randint(0, 59):02d}{i:02d}.jpg"  # sıra no: ad çakışmaz
        )
        yollar.append(ad)
        if ad.exists():
            continue
        w, h = 1600, 1200
        ust = tuple(rng.randint(40, 230) for _ in range(3))
        alt = tuple(rng.randint(20, 200) for _ in range(3))
        im = Image.new("RGB", (w, h))
        d = ImageDraw.Draw(im)
        for y in range(h):
            t = y / h
            d.line(
                [(0, y), (w, y)], fill=tuple(int(u * (1 - t) + a * t) for u, a in zip(ust, alt, strict=True))
            )
        for _ in range(rng.randint(6, 14)):
            x, y, r = rng.randint(0, w), rng.randint(0, h), rng.randint(60, 280)
            d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(rng.randint(10, 250) for _ in range(3)))
        im = im.filter(ImageFilter.GaussianBlur(radius=rng.randint(6, 22)))
        # Gürültü kendi rastgele üreteciyle yapılır (Pillow'un effect_noise'u tohumlanamaz -> baytlar değişirdi)
        gurultu = Image.frombytes("L", (w, h), rng.randbytes(w * h)).convert("RGB")
        im = Image.blend(im, gurultu, 0.07)
        im.save(ad, "JPEG", quality=88)
    return yollar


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


def apply_user_data(adb: Adb, tmp_dir: Path, port: int | None = None, p: Persona | None = None) -> list[str]:
    """Rehberi, arama kaydını, SMS'i, takvimi ve fotoğrafları cihaza yükler; sayımları döndürür.

    Notlar: `kullanici_onceki=` yüklemeden ÖNCEKİ sayımlar (temiz snapshot'ta hepsi 0 olmalı; değilse
    snapshot geri yüklenmemiş demektir), sonra her alan için `bulunan/beklenen`.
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
    fotolar = make_photos(tmp_dir / "photos", p.photo_count)
    adb.kabuk(f"mkdir -p {REMOTE_PHOTO_DIR}")
    for f in fotolar:
        adb.push(f, f"{REMOTE_PHOTO_DIR}/{f.name}")
        adb.kabuk(
            f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{REMOTE_PHOTO_DIR}/{f.name}"
        )
    simdi = _durumu_say(adb)
    if simdi["sms"] < len(p.sms) and port is not None:
        notlar.append(f"sms_kaynak=konsol:{_sms_konsoldan(port, p)}")
        time.sleep(1)
        simdi = _durumu_say(adb)
    beklenen = {
        "kisi": len(p.contacts),
        "arama": len(p.calls),
        "sms": len(p.sms),
        "olay": len(p.events),
        "foto": len(fotolar),
    }
    notlar += [f"kullanici_{ad}={simdi[ad]}/{beklenen[ad]}" for ad in beklenen]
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

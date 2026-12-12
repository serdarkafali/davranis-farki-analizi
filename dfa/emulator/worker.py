"""Emülatör çifti worker'ı: kuyruktan APK alır, A ve B'de eş zamanlı analiz eder, sonucu yazar.

Bir bilgisayarda CIFT_SAYISI kadar worker süreci açılır (`python -m dfa calistir`).
Worker'lar aynı PostgreSQL'e bağlıysa işleri otomatik paylaşır (FOR UPDATE SKIP LOCKED).
"""

from __future__ import annotations

import io
import logging
import signal
import threading
import time
from pathlib import Path

import httpx
import pyzipper

from ..config import ayarlar
from ..db.modeller import Apk, Kosu
from ..db.oturum import is_al, is_bitir, oturum
from .kosucu import KosuSonucu, kosu_yap, pcap_yolu
from .yonetici import Emulator, baslat, cift_portlari

log = logging.getLogger(__name__)
YENIDEN_BASLAT_HER = 40  # emülatörler bu kadar APK'da bir yeniden başlatılır (bellek sızıntısına karşı)
_dur = threading.Event()


def _db_dene(fn, *args, deneme: int = 40, **kw):
    """Veritabanı geçici olarak gidince (Docker yeniden başlıyor vb.) çökme; 15 sn arayla bekle ve tekrar dene."""
    from sqlalchemy.exc import InterfaceError, OperationalError

    for i in range(deneme):
        try:
            return fn(*args, **kw)
        except (OperationalError, InterfaceError) as e:
            if i == deneme - 1:
                raise
            log.warning(
                "Veritabanına ulaşılamadı, 15 sn sonra tekrar denenecek (%d/%d): %s",
                i + 1,
                deneme,
                str(e).splitlines()[0][:120],
            )
            time.sleep(15)


def apk_hazirla(apk: Apk, gecici: Path) -> Path:
    """APK'yı analiz için düz .apk dosyası olarak hazırlar (şifreli ZIP ise açar)."""
    ay = ayarlar()
    hedef = gecici / f"{apk.sha256}.apk"
    if ay.apk_kaynak_url:
        r = httpx.get(f"{ay.apk_kaynak_url}/apk/{apk.sha256}", timeout=300)
        r.raise_for_status()
        veri = r.content
    else:
        veri = (ay.data_dir / apk.dosya).read_bytes()
    if apk.dosya.endswith(".zip"):
        with pyzipper.AESZipFile(io.BytesIO(veri)) as z:
            z.setpassword(b"infected")
            veri = z.read(z.namelist()[0])
    hedef.write_bytes(veri)
    return hedef


def _kaydet(apk: Apk, s: KosuSonucu, emu: Emulator, sure: int, tekrar: int) -> None:
    with oturum() as ses:
        eski = (
            ses.query(Kosu)
            .filter_by(sha256=apk.sha256, ortam=s.ortam, tekrar=tekrar, sure_hedef=sure)
            .first()
        )
        if eski:
            ses.delete(eski)
            ses.flush()
        ses.add(
            Kosu(
                sha256=apk.sha256,
                ortam=s.ortam,
                tekrar=tekrar,
                sure_hedef=sure,
                worker=ayarlar().worker_adi,
                emulator=emu.seri,
                monkey_seed=s.seed,
                baslangic=s.baslangic,
                bitis=s.bitis,
                durum=s.durum,
                hata=(s.hata + (" | " + "; ".join(s.notlar) if s.notlar else ""))[:2000],
                ham_dizin=s.ham_dizin,
                pid_olu_sn=s.pid_olu_sn,
                cpu_ort=s.cpu_ort,
                ram_maks_mb=s.ram_maks_mb,
            )
        )


def cift_analiz(
    a: Emulator, b: Emulator, apk: Apk, apk_yolu: Path, sure: int | None = None, tekrar: int = 0
) -> tuple[KosuSonucu, KosuSonucu]:
    bariyer = threading.Barrier(2)
    sonuclar: dict[str, KosuSonucu] = {}

    def calis(emu: Emulator):
        sonuclar[emu.ortam] = kosu_yap(emu, apk.sha256, apk.paket, apk_yolu, bariyer, sure, tekrar)

    t = [threading.Thread(target=calis, args=(e,)) for e in (a, b)]
    for x in t:
        x.start()
    for x in t:
        x.join()
    sure = sure or ayarlar().analiz_suresi
    _db_dene(_kaydet, apk, sonuclar["A"], a, sure, tekrar)
    _db_dene(_kaydet, apk, sonuclar["B"], b, sure, tekrar)
    return sonuclar["A"], sonuclar["B"]


def _emulatorleri_ac(cift_no: int) -> tuple[Emulator, Emulator]:
    pa, pb = cift_portlari(cift_no)
    a = baslat(pa, "A", pcap=pcap_yolu(pa))
    b = baslat(pb, "B", pcap=pcap_yolu(pb))
    return a, b


def _kapat(*emulatorler: Emulator) -> None:
    for e in emulatorler:
        try:
            e.adb.kapat()
            if e.surec:
                e.surec.wait(timeout=60)
        except Exception:
            if e.surec:
                e.surec.kill()


def worker_dongusu(cift_no: int) -> None:
    logging.basicConfig(
        level=logging.INFO, format=f"[çift {cift_no}] %(asctime)s %(message)s", datefmt="%H:%M:%S"
    )
    signal.signal(signal.SIGINT, lambda *_: _dur.set())
    ay = ayarlar()
    gecici = ay.data_dir / "tmp" / f"cift{cift_no}"
    gecici.mkdir(parents=True, exist_ok=True)
    worker_adi = f"{ay.worker_adi}#{cift_no}"
    a, b = _emulatorleri_ac(cift_no)
    islenen = 0
    try:
        while not _dur.is_set():
            apk = _db_dene(is_al, worker_adi)
            if apk is None:
                log.info("Kuyrukta iş kalmadı.")
                break
            t0 = time.time()
            try:
                yol = apk_hazirla(apk, gecici)
                sa, sb = cift_analiz(a, b, apk, yol)
                basarili = sa.durum != "basarisiz" and sb.durum != "basarisiz"
                _db_dene(is_bitir, apk.sha256, basarili)
                log.info(
                    "%s %-8s %-14s A=%s B=%s (%.0f sn)",
                    apk.sha256[:10],
                    apk.etiket,
                    apk.aile[:14],
                    sa.durum,
                    sb.durum,
                    time.time() - t0,
                )
            except Exception as e:
                log.exception("APK %s işlenemedi: %s", apk.sha256[:10], e)
                _db_dene(is_bitir, apk.sha256, False)
            finally:
                for f in gecici.glob("*.apk"):
                    f.unlink(missing_ok=True)
            islenen += 1
            if islenen % YENIDEN_BASLAT_HER == 0 or not _canli_mi(a) or not _canli_mi(b):
                log.info("Emülatörler yeniden başlatılıyor...")
                _kapat(a, b)
                a, b = _emulatorleri_ac(cift_no)
    finally:
        _kapat(a, b)


def _canli_mi(e: Emulator) -> bool:
    try:
        return e.adb.kabuk("echo ok", zaman_asimi=15).strip() == "ok"
    except Exception:
        return False

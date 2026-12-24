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
from ..db.oturum import biten_tekrarlar, is_al, is_bitir, oturum
from .kosucu import KosuSonucu, kosu_yap, pcap_yolu
from .yonetici import Emulator, baslat, cift_portlari

log = logging.getLogger(__name__)
TAKILMA_PAYI_SN = 600  # analiz süresine eklenen pay; bu sürede bitmeyen ortam "takıldı" sayılır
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
    a: Emulator,
    b: Emulator,
    apk: Apk,
    apk_yolu: Path,
    sure: int | None = None,
    tekrar: int = 0,
    kaydet: bool = True,
) -> tuple[KosuSonucu, KosuSonucu]:
    bariyer = threading.Barrier(2)
    sonuclar: dict[str, KosuSonucu] = {}

    def calis(emu: Emulator):
        sonuclar[emu.ortam] = kosu_yap(emu, apk.sha256, apk.paket, apk_yolu, bariyer, sure, tekrar)

    sure = sure or ayarlar().analiz_suresi
    t = {e.ortam: threading.Thread(target=calis, args=(e,), daemon=True) for e in (a, b)}
    for x in t.values():
        x.start()
    son = time.time() + sure + TAKILMA_PAYI_SN
    for x in t.values():
        x.join(timeout=max(0.0, son - time.time()))
    takilan = [o for o, x in t.items() if x.is_alive()]
    if takilan:
        # Bir ortam (genelde Frida ya da adb çağrısı) sonsuza dek bekliyor. Eskiden bu, çifti saatlerce
        # durduruyordu. Emülatörleri öldürmek takılan çağrıyı hatayla bitirir; worker döngüsü emülatörlerin
        # öldüğünü görüp çifti yeniden başlatır.
        log.warning(
            "%s: %s ortamı %d sn içinde bitmedi; emülatörler yeniden başlatılacak",
            apk.sha256[:10],
            "+".join(takilan),
            sure + TAKILMA_PAYI_SN,
        )
        for e in (a, b):
            if e.surec:
                e.surec.kill()
        for o in takilan:
            t[o].join(timeout=30)
            if t[o].is_alive() or o not in sonuclar:
                sonuclar[o] = KosuSonucu(ortam=o, hata=f"takildi: {sure + TAKILMA_PAYI_SN} sn icinde bitmedi")
    for o in ("A", "B"):
        sonuclar.setdefault(o, KosuSonucu(ortam=o, hata="sonuc yok"))
    if kaydet:
        _db_dene(_kaydet, apk, sonuclar["A"], a, sure, tekrar)
        _db_dene(_kaydet, apk, sonuclar["B"], b, sure, tekrar)
    return sonuclar["A"], sonuclar["B"]


def _guvenlik_bekle(deneme: int = 40) -> None:
    """Emülatör açılmadan önce yalıtımı doğrular. Docker geçici olarak kapalıysa bekler; düzelmezse durur."""
    from .guvenlik import on_kontrol

    for i in range(deneme):
        try:
            return on_kontrol()
        except SystemExit as e:
            if i == deneme - 1:
                raise
            log.warning("%s\n15 sn sonra yeniden denenecek (%d/%d)", e, i + 1, deneme)
            if _dur.wait(15):
                raise


def _emulatorleri_ac(cift_no: int) -> tuple[Emulator, Emulator]:
    _guvenlik_bekle()
    pa, pb = cift_portlari(cift_no)
    a = baslat(pa, "A", pcap=pcap_yolu(pa))
    try:
        b = baslat(pb, "B", pcap=pcap_yolu(pb))
    except BaseException:
        _kapat(a)  # B açılmazsa A sahipsiz kalmasın
        raise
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
                # TEKRAR_SAYISI > 1: aynı APK aynı çiftte art arda koşulur (aynı gün, aynı emülatörler).
                # Önceki bir çalıştırmada biten tekrarlar atlanır; durdur-devam et iş kaybettirmez.
                biten = (
                    _db_dene(biten_tekrarlar, apk.sha256, ay.analiz_suresi) if ay.tekrar_sayisi > 1 else set()
                )
                basarili = True
                for t in range(ay.tekrar_sayisi):
                    if t in biten or _dur.is_set():
                        continue
                    sa, sb = cift_analiz(a, b, apk, yol, tekrar=t)
                    basarili &= sa.durum != "basarisiz" and sb.durum != "basarisiz"
                    log.info(
                        "%s %-8s %-14s t=%d A=%s B=%s (%.0f sn)",
                        apk.sha256[:10],
                        apk.etiket,
                        apk.aile[:14],
                        t,
                        sa.durum,
                        sb.durum,
                        time.time() - t0,
                    )
                    if not _canli_mi(a) or not _canli_mi(b):  # gözcü emülatörleri öldürdüyse
                        _kapat(a, b)
                        a, b = _emulatorleri_ac(cift_no)
                if (
                    _dur.is_set()
                ):  # durduruldu: tekrarlar eksik olabilir; 'isleniyor' kalır, açılışta geri sarılır
                    break
                _db_dene(is_bitir, apk.sha256, basarili)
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

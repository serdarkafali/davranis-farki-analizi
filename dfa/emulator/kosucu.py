"""Bir APK'nın bir ortamdaki tek analizi (A veya B).

Adımlar (iki ortamda da birebir aynı sırayla):
  1) temiz_<ortam> snapshot'ı yüklenir (6. madde)
  2) APK kurulur (-g ile izinler verilir)
  3) Uygulama Frida ile ASKIDA başlatılır (spawn) ve ajan yüklenir
  4) strace uygulamanın PID'ine bağlanır (-f: bütün iş parçacıkları ve alt süreçler)
  5) İki ortam bir bariyerde buluşur ve AYNI ANDA devam ettirilir (adil karşılaştırma)
  6) Monkey, APK'nın SHA-256'sından türetilen AYNI seed ile `sure` saniye çalışır (2. madde)
  7) Kayıtlar toplanır: frida.jsonl.gz, strace.txt.gz, meta.json (+ pcap zaman aralığı)
Sonuç durumu: basarili | eksik (uygulama erken öldü / kayıt eksik) | basarisiz (kurulamadı / başlatılamadı)
"""

from __future__ import annotations

import contextlib
import gzip
import json
import logging
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import frida

from ..config import ayarlar
from .adb import AdbHatasi
from .ag import ca_dosyasi, ca_kur, internet_dogrula
from .guvenlik import kilit_dogrula, kilitle
from .layers import AGENT_LAYERS, APPS, CPU, SENSOR, USER_DATA
from .persona import apply_user_data, install_persona_apps
from .realism import apply_cpu_mask, fingerprint_notes, start_sensors
from .sensors import SensorDriver
from .tetik import guvenli, tetik_notu, tetikle_once, tetikle_sonra
from .yonetici import UZAK_DIZIN, Emulator, frida_baslat, strace_yolu

log = logging.getLogger(__name__)

# strace'te çok sık ve bilgisiz çağrılar: hem dosyayı şişirir hem de farkı gürültüyle doldurur
STRACE_HARIC = (
    "!futex,clock_gettime,gettimeofday,nanosleep,clock_nanosleep,sched_yield,epoll_pwait,getpid,gettid,getuid"
)
_paket_onbellek: dict[str, str] = {}
STRACE_KAPALI = False  # sadece hata ayıklama: `emu-test --strace-yok` bunu True yapar
# Web arayüzü koşuyu buradan izler: (ortam, aşama adı, o ana kadarki Frida olayları). Koşuyu etkilemez.
izleyici: Callable[[str, str, list[dict]], None] | None = None


def _bildir(ortam: str, asama: str, olaylar: list[dict]) -> None:
    if izleyici is not None:
        with contextlib.suppress(Exception):  # gösterim hatası analizi asla bozmasın
            izleyici(ortam, asama, olaylar)


def _saati_esitle(adb) -> None:
    """Snapshot yüklenince misafir saati snapshot anında kalır. Frida olay zamanları ile host
    zamanlarını (pcap, kesitler) aynı eksende tutmak için cihaz saatini host UTC saatine eşitler."""
    t = time.gmtime()
    adb.kabuk(f"date -u {t.tm_mon:02d}{t.tm_mday:02d}{t.tm_hour:02d}{t.tm_min:02d}{t.tm_year}.{t.tm_sec:02d}")


def _strace_bagla(adb, st: str, uzak_st: str, pid: int, sonuc: KosuSonucu):
    """strace'i cihazda ARKA PLANDA (nohup) başlatır ve gerçekten çalıştığını doğrular.
    Bağlanamazsa birkaç kez yeniden dener. Çıktı ve hata cihazda dfa_strace.err dosyasına yazılır."""
    uzak_err = f"{UZAK_DIZIN}/dfa_strace.err"
    hata = ""
    for deneme in range(6):
        adb.kabuk(
            f"nohup {st} -f -tt -s 64 -e trace={STRACE_HARIC} -o {uzak_st} -p {pid} >{uzak_err} 2>&1 &",
            zaman_asimi=15,
        )
        time.sleep(1.0)
        calisan = adb.kabuk("pidof strace").strip()
        if calisan:
            sonuc.notlar.append(f"strace_pid={calisan} deneme={deneme + 1}")
            return None
        hata = adb.kabuk(f"cat {uzak_err} 2>/dev/null").strip()[:200]
        time.sleep(0.5)
    sonuc.notlar.append(f"strace bağlanamadı: {hata or '(hata çıktısı yok)'}")
    return None


def monkey_seed(sha256: str) -> int:
    return int(sha256[:8], 16) % (2**31 - 1)


def ajan_kaynagi(ortam: str) -> str:
    if ortam not in _paket_onbellek:
        yol = ayarlar().ajan_dir / f"ortam_{ortam.lower()}.bundle.js"
        _paket_onbellek[ortam] = yol.read_text(encoding="utf-8")
    return _paket_onbellek[ortam]


@dataclass
class KosuSonucu:
    ortam: str
    durum: str = "basarisiz"
    hata: str = ""
    baslangic: float = 0.0
    bitis: float = 0.0
    pid_olu_sn: float = -1
    cpu_ort: float = 0.0
    ram_maks_mb: float = 0.0
    ham_dizin: str = ""
    seed: int = 0
    olay_sayisi: int = 0
    strace_satir: int = 0
    notlar: list[str] = field(default_factory=list)


def _surec_izleyici(emu: Emulator, dur: threading.Event, sonuc: KosuSonucu) -> None:
    """Host tarafında emülatör sürecinin CPU ve RAM kullanımı (hocanın 'kaynak kullanımı' önerisi)."""
    try:
        import psutil

        if not emu.surec:
            return
        ana = psutil.Process(emu.surec.pid)
        surecler = [ana, *ana.children(recursive=True)]
        cpu, ram = [], []
        for p in surecler:
            p.cpu_percent(None)
        while not dur.wait(5):
            c = r = 0.0
            for p in surecler:
                try:
                    c += p.cpu_percent(None)
                    r += p.memory_info().rss / 1e6
                except psutil.Error:
                    pass
            cpu.append(c)
            ram.append(r)
        if cpu:
            sonuc.cpu_ort = sum(cpu) / len(cpu)
            sonuc.ram_maks_mb = max(ram)
    except Exception as e:  # ölçüm analizi asla bozmamalı
        sonuc.notlar.append(f"kaynak ölçümü yok: {e}")


# Snapshot yüklenince misafirdeki bağlantılar geri sarılır; Frida'nın önbellekteki eski bağlantısı
# ilk çağrıda "Broken pipe / connection is closed" verir. Bu hatalar geçicidir: yeni bağlantıyla yeniden denenir.
_GECICI = (
    frida.TransportError,
    frida.ProtocolError,
    frida.ServerNotRunningError,
    frida.InvalidOperationError,
)


def _frida_isit(emu: Emulator, adb, deneme: int = 4):
    """Bariyerden ÖNCE Frida bağlantısını tazeler ve doğrular (spawn anında sürpriz çıkmasın)."""
    son: Exception | None = None
    for i in range(deneme):
        try:
            cihaz = frida.get_device(emu.seri, timeout=15)
            cihaz.enumerate_processes()  # gerçek bir çağrı: bağlantı ölü ise burada patlar
            return cihaz
        except _GECICI as e:
            son = e
            time.sleep(2 + i)
            if i >= 1:  # ikinci hatadan sonra frida-server'ı da yeniden başlat
                adb.kabuk("pkill -9 frida-server", zaman_asimi=15)
                time.sleep(1)
            frida_baslat(adb)
    if son is None:
        raise ValueError("deneme en az 1 olmalı")
    raise son


def _ana_activity(adb, paket: str) -> str:
    """Launcher simgesi olmayan (simgesini gizleyen) uygulamalar için ilk activity'yi bulur."""
    cikti = adb.kabuk(f"dumpsys package {paket}", zaman_asimi=20)
    bolum = (
        cikti.split("Activity Resolver Table:", 1)[-1].split("Resolver Table:", 1)[0]
        if "Activity Resolver Table:" in cikti
        else ""
    )
    for satir in bolum.splitlines():
        for parca in satir.split():
            if parca.startswith(paket + "/"):
                ad = parca.split("/", 1)[1]
                return paket + ad if ad.startswith(".") else ad
    return ""


def _spawn(emu: Emulator, adb, cihaz, paket: str, sonuc: KosuSonucu):
    for i in range(3):
        try:
            return cihaz.spawn([paket]), cihaz
        except _GECICI:
            if i == 2:
                raise
            sonuc.notlar.append(f"spawn yeniden denendi ({i + 1})")
            cihaz = _frida_isit(emu, adb, deneme=2)
        except (frida.InvalidArgumentError, frida.NotSupportedError) as e:
            if "front-door" not in str(e):
                raise
            act = _ana_activity(adb, paket)
            if not act:
                raise RuntimeError(f"başlatılamadı: launcher ve activity yok ({e})") from e
            sonuc.notlar.append(f"launcher yok; activity ile başlatıldı: {act}")
            return cihaz.spawn([paket], activity=act), cihaz
    raise RuntimeError("spawn başarısız")


def kosu_yap(
    emu: Emulator,
    sha256: str,
    paket: str,
    apk_yolu: Path,
    bariyer: threading.Barrier | None,
    sure: int | None = None,
    tekrar: int = 0,
) -> KosuSonucu:
    ay = ayarlar()
    sure = sure or ay.analiz_suresi
    ortam = emu.ortam
    adb = emu.adb
    sonuc = KosuSonucu(ortam=ortam, seed=monkey_seed(sha256))
    hedef = (
        ay.kosu_dir
        / sha256
        / (f"{ortam}" if tekrar == 0 and sure == ay.analiz_suresi else f"{ortam}_t{tekrar}_s{sure}")
    )
    if hedef.exists():
        shutil.rmtree(hedef)
    hedef.mkdir(parents=True)
    sonuc.ham_dizin = str(hedef)
    olaylar: list[dict] = []
    hazir = threading.Event()
    oturum = None
    strace_p = monkey_p = None
    dur = threading.Event()
    cpu_ok = False
    sensor_surucu: SensorDriver | None = None
    katman = ay.b_katmanlar if ortam == "B" else frozenset()  # v2: yalnızca B'de açılır
    cihaz_notlari: list[str] = []
    ortak_notlar: list[str] = []  # A ve B'de aynı uygulanan adımların notları (ağ, tetikleme)
    ajan_katmanlari: list[list[str] | None] = []

    def bariyer_bekle():
        if bariyer is not None:
            try:
                bariyer.wait(timeout=120)
            except threading.BrokenBarrierError:
                sonuc.notlar.append("eş ortam hazır değildi; tek başına devam edildi")

    try:
        # 1) temiz başlangıç
        _bildir(ortam, "temizlik", olaylar)
        adb.snapshot_yukle(f"temiz_{ortam}")
        adb.acilis_bekle(90)
        adb.root()
        # Güvenlik: hiçbir uygulama kurulmadan önce ağ kilidi. Kurulamazsa hata fırlatır, APK hiç kurulmaz.
        ortak_notlar.append(kilitle(adb))
        _saati_esitle(adb)  # snapshot misafir saatini dondurur; host saatine eşitle
        frida_baslat(adb)
        if ay.ag_gercekci:  # iki ortamda da aynı: CA tanıtılır, "internet var" doğrulanır
            ortak_notlar += ["ag=v3", ca_kur(adb, ca_dosyasi(ay.sahte_ag_kayit_dir)), internet_dogrula(adb)]
        if CPU in katman:
            cpu_ok = apply_cpu_mask(adb)  # x86 cpuinfo yerine Exynos görünümü
        if USER_DATA in katman:
            try:
                cihaz_notlari += apply_user_data(adb, ay.data_dir / "tmp" / "persona", emu.port)
            except Exception as e:  # sahte veri yüklenemezse koşu çökmesin; notlara yazılır
                cihaz_notlari.append(f"kullanici_hata={type(e).__name__}: {e}"[:200])
        if APPS in katman:
            cihaz_notlari += install_persona_apps(adb, ay.persona_uygulama_dir)

        # 2) kurulum
        _bildir(ortam, "kurulum", olaylar)
        kilit_dogrula(adb)  # ağ arayüzleri kapatılıp açıldı; kilit hâlâ yerinde mi?
        ok, mesaj = adb.kur(apk_yolu)
        if not ok:
            raise RuntimeError(f"kurulum: {mesaj}")
        tetik_sayac: dict[str, int] = {}
        tetik_hata = ""
        if ay.tetikle:  # uygulamayı öldürecek izinler başlamadan ÖNCE (bkz. tetik.tetikle_once)
            tetik_sayac, tetik_hata = guvenli(tetikle_once, adb, paket)
        cihaz = _frida_isit(emu, adb)
        st = strace_yolu(adb)
        uzak_st = f"{UZAK_DIZIN}/dfa_strace.txt"
        adb.kabuk(f"rm -f {uzak_st}")
        ajan = ajan_kaynagi(ortam)

        # 3) eş zamanlı başlangıç: bariyer SPAWN'DAN ÖNCE. Android, askıdaki bir uygulamayı ~10 sn
        #    içinde ayağa kalkmazsa öldürür; bu yüzden askıda geçen süre olabildiğince kısa tutulur.
        _bildir(ortam, "baslatma", olaylar)
        bariyer_bekle()
        t_askiya = time.time()
        pid, cihaz = _spawn(emu, adb, cihaz, paket, sonuc)
        # 4) Önce Frida enjekte edilir (ptrace'i kullanıp bırakır), SONRA strace bağlanır.
        #    Bir sürece aynı anda tek ptrace bağlanabildiği için sıra önemlidir.
        oturum = cihaz.attach(pid)

        def mesaj_al(m, _veri):
            if m.get("type") == "send":
                y = m["payload"]
                if y.get("t") == "olay":
                    olaylar.extend(y["olaylar"])
                elif y.get("t") == "hazir":
                    ajan_katmanlari.append(y.get("katmanlar"))
                    hazir.set()
            elif m.get("type") == "error":
                olaylar.append({"k": "hata", "a": "ajan", "d": str(m.get("description"))[:200], "z": 0})

        script = oturum.create_script(ajan)
        script.on("message", mesaj_al)
        script.load()
        if ortam == "B":  # B ajanı hangi katmanları kuracağını bu mesajdan öğrenir
            script.post({"type": "ayar", "katmanlar": sorted(katman & AGENT_LAYERS)})
        if not hazir.wait(6):
            sonuc.notlar.append("ajan 'hazir' mesajı 6 sn'de gelmedi")
        cihaz.resume(pid)
        sonuc.baslangic = time.time()
        _bildir(ortam, "izleme", olaylar)
        if SENSOR in katman:  # konum rotası, ivmeölçer titreşimi, azalan pil
            sensor_surucu = start_sensors(adb, emu.port, sha256, sure)
        # strace, uygulama devam ettirildikten HEMEN SONRA bağlanır. Askıdaki (Frida spawn) sürece
        # ptrace ile bağlanmak uygulamayı kilitliyor ve Android onu ~10 sn sonra öldürüyordu.
        # -f: sürecin mevcut ve yeni bütün iş parçacıkları. Kaybedilen: ilk ~0.5 sn (iki ortamda eşit).
        if STRACE_KAPALI:
            sonuc.notlar.append("strace kapalı (--strace-yok)")
        elif not st:
            sonuc.notlar.append("strace yolu boş (dfa_strace_yolu okunamadı)")
        else:
            _strace_bagla(adb, st, uzak_st, pid, sonuc)
        sonuc.notlar.append(f"askida_sn={sonuc.baslangic - t_askiya:.1f}")
        if ay.tetikle:  # uygulama başladıktan sonra: Erişilebilirlik, bildirim, yönetici
            sonra, hata = guvenli(tetikle_sonra, adb, paket)
            ortak_notlar += tetik_notu(sonra | tetik_sayac, tetik_hata or hata)
        threading.Thread(target=_surec_izleyici, args=(emu, dur, sonuc), daemon=True).start()

        # 5) Monkey (aynı seed)
        olay_sayisi = int(sure * 1000 / ay.monkey_throttle_ms * 1.5)
        time.sleep(2)  # uygulamanın ilk ekranı çizilsin
        monkey_p = adb.arka_plan(
            f"monkey -p {paket} -s {sonuc.seed} --throttle {ay.monkey_throttle_ms} "
            f"--pct-syskeys 0 --pct-appswitch 5 --ignore-crashes --ignore-timeouts "
            f"--ignore-security-exceptions --ignore-native-crashes -v {olay_sayisi}"
        )
        while time.time() - sonuc.baslangic < sure:
            time.sleep(min(5, max(0.5, sure - (time.time() - sonuc.baslangic))))
            if sonuc.pid_olu_sn < 0:
                simdiki = adb.pid(paket)
                if simdiki != pid:
                    # öldü (0) ya da Monkey yeniden açtı (yeni PID; izlenmiyor). İki ortamda aynı kural.
                    sonuc.pid_olu_sn = round(time.time() - sonuc.baslangic, 1)
                    if simdiki:
                        sonuc.notlar.append("uygulama yeniden başladı (yeni PID izlenmedi)")
        sonuc.bitis = time.time()
    except Exception as e:
        sonuc.hata = f"{type(e).__name__}: {e}"[:500]
        sonuc.bitis = sonuc.bitis or time.time()
        if bariyer is not None and not sonuc.baslangic:
            bariyer.abort()  # eşi sonsuza dek beklemesin
    finally:
        dur.set()
        if sensor_surucu is not None:
            sensor_surucu.stop()
            sensor_surucu.join(timeout=5)
        if ortam == "B" and katman:
            beklenen = sorted(katman & AGENT_LAYERS)
            bildirilen = ajan_katmanlari[0] if ajan_katmanlari else None
            sonuc.notlar.extend(
                fingerprint_notes(katman, cpu_ok, sensor_surucu, sha256, beklenen, bildirilen) + cihaz_notlari
            )
        elif ortam == "B":
            sonuc.notlar.append("katmanlar=yok")  # kontrol koşusu: v1 düzeyinde B
        sonuc.notlar.extend(ortak_notlar)
        for k in ("pkill -f com.android.commands.monkey", "pkill -INT strace"):
            with contextlib.suppress(AdbHatasi):
                adb.kabuk(k, zaman_asimi=15)
        for p in (monkey_p, strace_p):
            if p:
                try:
                    p.wait(timeout=10)
                except Exception:
                    p.kill()
        if oturum is not None:
            try:
                time.sleep(1)  # ajan tamponu boşalsın
                oturum.detach()
            except Exception:
                log.debug("Frida oturumu kapatılamadı", exc_info=True)
        _bildir(ortam, "kayit", olaylar)
        _kayitlari_topla(emu, hedef, olaylar, sonuc, sure, tekrar)
        try:
            adb.kaldir(paket)
        except Exception:
            log.debug("APK kaldırılamadı: %s", paket, exc_info=True)

    if sonuc.hata and not sonuc.baslangic:
        sonuc.durum = "basarisiz"
    elif sonuc.hata or sonuc.strace_satir == 0 or (0 <= sonuc.pid_olu_sn < 30):
        sonuc.durum = "eksik"
    else:
        sonuc.durum = "basarili"
    return sonuc


def _kayitlari_topla(
    emu: Emulator, hedef: Path, olaylar: list[dict], sonuc: KosuSonucu, sure: int, tekrar: int
) -> None:
    with gzip.open(hedef / "frida.jsonl.gz", "wt", encoding="utf-8") as f:
        for o in olaylar:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    sonuc.olay_sayisi = len(olaylar)
    yerel = hedef / "strace.txt"
    # Teşhis: strace hata çıktısı ve dosya durumu (strace kaydı yoksa nedenini görmek için)
    try:
        err = emu.adb.kabuk(f"cat {UZAK_DIZIN}/dfa_strace.err 2>/dev/null").strip()
        # "Process N attached" satırları bilgi amaçlı; sadece gerçek hataları not et
        gercek = [s for s in err.splitlines() if s.strip() and "attached" not in s and "detached" not in s]
        if gercek:
            sonuc.notlar.append("strace_err: " + " | ".join(gercek)[:300])
        if not emu.adb.kabuk(f"ls {UZAK_DIZIN}/dfa_strace.txt 2>/dev/null").strip():
            sonuc.notlar.append(
                "strace dosyası yok: " + emu.adb.kabuk(f"ls -la {UZAK_DIZIN} | head -20")[:400]
            )
    except Exception:
        log.debug("strace tanı bilgisi okunamadı", exc_info=True)
    if emu.adb.pull(f"{UZAK_DIZIN}/dfa_strace.txt", yerel):
        with yerel.open("rb") as gir, gzip.open(hedef / "strace.txt.gz", "wb") as cik:
            shutil.copyfileobj(gir, cik)
        with gzip.open(hedef / "strace.txt.gz", "rt", encoding="utf-8", errors="replace") as f:
            sonuc.strace_satir = sum(1 for _ in f)
        yerel.unlink()
    meta = {
        "ortam": sonuc.ortam,
        "seri": emu.seri,
        "pcap": str(emu.pcap or ""),
        "baslangic": sonuc.baslangic,
        "bitis": sonuc.bitis,
        "seed": sonuc.seed,
        "sure": sure,
        "tekrar": tekrar,
        "pid_olu_sn": sonuc.pid_olu_sn,
        "notlar": sonuc.notlar,
        "hata": sonuc.hata,
    }
    (hedef / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def pcap_yolu(port: int) -> Path:
    """Her emülatör açılışı için ayrı pcap (yeniden başlatmada eski kayıt ezilmesin)."""
    ay = ayarlar()
    return ay.pcap_dir / f"{ay.worker_adi}_{port}_{int(time.time())}.pcap"

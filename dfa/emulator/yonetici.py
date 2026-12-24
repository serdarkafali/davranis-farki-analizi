"""Emülatör oluşturma, başlatma ve "temiz başlangıç" snapshot'larını hazırlama.

Hocanın 1. maddesi: iki ortam arasında araştırılan özellikler dışında HER ŞEY aynı olmalı.
Bu yüzden her emülatörün kendi AVD'si vardır ama hepsi AYNI sistem imajından, AYNI config.ini
(RAM/CPU) ve AYNI hazırlık script'iyle kurulur. Fark sadece yüklenen snapshot'tadır:
  temiz_A : standart emülatör (kişisel veri yok, pil %100 şarjda, ...)
  temiz_B : aynı imaj + gerçek kullanıcı izleri (rehber, SMS, arama kaydı, fotoğraf, pil %73 şarjsız)
           + çalışma anında Frida ile cihaz kimliği sahteleme (ajanlar/ortam_b)

Hocanın 6. maddesi: her APK'dan önce ilgili snapshot yeniden yüklenir (temiz başlangıç).
Hocanın 7. maddesi: kontrollü ağ -> emülatör DNS'i sahte DNS'e yönlenir, iptables ile sadece
host'taki sahte servislere çıkış serbesttir (doğrudan IP'ye bağlanma denemeleri Frida'da kaydedilir).
"""

from __future__ import annotations

import contextlib
import logging
import random
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from ..config import ayarlar
from .adb import Adb, AdbHatasi

log = logging.getLogger(__name__)

UZAK_DIZIN = "/data/local/tmp"
STRACE_KAYIT = f"{UZAK_DIZIN}/dfa_strace_yolu"


@dataclass
class Emulator:
    port: int
    ortam: str
    surec: subprocess.Popen | None = None
    pcap: Path | None = None

    @property
    def seri(self) -> str:
        return f"emulator-{self.port}"

    @property
    def adb(self) -> Adb:
        return Adb(self.seri)


def avd_adi(port: int) -> str:
    """Her emülatör örneğinin kendi AVD'si var (Windows WHPX aynı AVD'nin eşzamanlı salt-okunur
    kopyalarında çöktüğü için). Hepsi aynı imajdan, aynı script ile hazırlanır -> birebir aynı ortam."""
    return f"{ayarlar().avd_adi}_{port}"


def cift_portlari(cift_no: int) -> tuple[int, int]:
    taban = 5554 + 4 * cift_no
    return taban, taban + 2


# ------------------------------------------------------------------------------------------
def avd_olustur(ad: str, zorla: bool = False) -> None:
    ay = ayarlar()
    avd_ini = ayarlar().avd_home / f"{ad}.ini"
    if avd_ini.exists() and not zorla:
        log.info("AVD zaten var: %s", ad)
    else:
        if not Path(ay.avdmanager).exists():
            raise SystemExit(
                f"avdmanager bulunamadı: {ay.avdmanager}\n"
                "Android Studio > SDK Manager > SDK Tools > 'Android SDK Command-line Tools (latest)' kurun."
            )
        log.info("AVD oluşturuluyor: %s (%s)", ad, ay.sistem_imaji)
        subprocess.run(
            [ay.avdmanager, "create", "avd", "-n", ad, "-k", ay.sistem_imaji, "-d", "pixel_4", "--force"],
            input="no\n",
            text=True,
            check=True,
        )
    config = ayarlar().avd_home / f"{ad}.avd" / "config.ini"
    satirlar = dict(s.split("=", 1) for s in config.read_text(encoding="utf-8").splitlines() if "=" in s)
    satirlar.update(
        {
            "hw.ramSize": str(ay.emu_ram_mb),
            "hw.cpu.ncore": str(ay.emu_cekirdek),
            "disk.dataPartition.size": "6G",
            "hw.keyboard": "yes",
            "hw.audioInput": "no",
            "hw.camera.back": "none",
            "hw.camera.front": "none",
            "fastboot.forceColdBoot": "no",
            "hw.gpu.enabled": "yes",
            "hw.gpu.mode": "swiftshader_indirect",
            "vm.heapSize": "256",
        }
    )
    config.write_text("\n".join(f"{k}={v}" for k, v in satirlar.items()) + "\n", encoding="utf-8")


def eski_ornegi_temizle(ad: str, avd_home: Path) -> None:
    """Önceki koşudan kalan emülatörü ve kilit dosyalarını temizler; yalnızca `ad` adlı AVD'ye dokunur.

    Bilgisayar ya da pencere koşu sırasında kapatılınca emülatör `*.lock` dosyalarını silemez; sonraki açılış
    "Running multiple emulators with the same AVD" hatası verir. Aynı AVD'yi kullanan süreç yaşıyorsa kapatılır.
    """
    import psutil

    kalan = []
    for s in psutil.process_iter(["cmdline"]):
        komut = s.info["cmdline"] or []
        if ad in komut or f"@{ad}" in komut:
            log.warning("Önceki koşudan kalan emülatör kapatılıyor: %s (pid %d)", ad, s.pid)
            with contextlib.suppress(psutil.Error):
                s.kill()
                kalan.append(s)
    psutil.wait_procs(kalan, timeout=20)
    for kilit in (avd_home / f"{ad}.avd").glob("*.lock"):
        try:
            shutil.rmtree(kilit) if kilit.is_dir() else kilit.unlink()
        except OSError as e:
            raise AdbHatasi(f"{kilit.name} silinemedi, {ad} hâlâ açık olabilir: {e}") from e


def baslat(port: int, ortam: str | None, salt_okunur: bool = True, pcap: Path | None = None) -> Emulator:
    ay = ayarlar()
    args = [
        ay.emulator,
        "-avd",
        avd_adi(port),
        "-port",
        str(port),
        "-no-audio",
        "-no-boot-anim",
        "-gpu",
        "swiftshader_indirect",
        "-memory",
        str(ay.emu_ram_mb),
        "-cores",
        str(ay.emu_cekirdek),
        "-dns-server",
        ay.dns_sunucu,
        "-netdelay",
        "none",
        "-netspeed",
        "full",
    ]
    if not ay.pencereli:
        args.append("-no-window")
    if salt_okunur:
        # Kendi AVD'si olduğu için -read-only gerekmez; snapshot'ın üzerine asla yazılmaz
        args += ["-no-snapshot-save"]
    if ortam:
        args += ["-snapshot", f"temiz_{ortam}"]
    else:
        args += ["-no-snapshot-load"]
    if pcap:
        pcap.parent.mkdir(parents=True, exist_ok=True)
        args += ["-tcpdump", str(pcap)]
    eski_ornegi_temizle(avd_adi(port), ay.avd_home)
    log.info("Emülatör başlatılıyor: port=%d ortam=%s", port, ortam or "-")
    log_dir = ay.data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_yolu = log_dir / f"emulator_{port}.log"
    log_dosyasi = log_yolu.open("w", encoding="utf-8", errors="replace")
    surec = subprocess.Popen(
        args,
        stdout=log_dosyasi,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    emu = Emulator(port, ortam or "", surec, pcap)
    # Emülatör hemen kapanırsa 240 sn beklemek yerine logdaki hatayı göster
    for _ in range(30):
        time.sleep(1)
        if surec.poll() is not None:
            break
        if "boot completed" in log_yolu.read_text(encoding="utf-8", errors="replace").lower():
            break
    if surec.poll() is not None:
        son = log_yolu.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-15:]
        raise AdbHatasi(f"Emülatör {port} açılırken kapandı. Log ({log_yolu}):\n" + "\n".join(son))
    try:
        emu.adb.acilis_bekle()
    except AdbHatasi as e:
        son = log_yolu.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-15:]
        raise AdbHatasi(f"{e}. Emülatör logu ({log_yolu}) son satırlar:\n" + "\n".join(son)) from e
    emu.adb.root()
    return emu


def frida_baslat(adb: Adb) -> None:
    if adb.kabuk("pidof frida-server").strip():
        return
    adb.kabuk(f"{UZAK_DIZIN}/frida-server -D >/dev/null 2>&1 &", zaman_asimi=15)
    for _ in range(10):
        time.sleep(1)
        if adb.kabuk("pidof frida-server").strip():
            return
    raise AdbHatasi("frida-server başlamadı")


def strace_yolu(adb: Adb) -> str:
    return adb.kabuk(f"cat {STRACE_KAYIT} 2>/dev/null").strip()


# ------------------------------------------------------------------------------------------
def _ortak_kurulum(adb: Adb) -> None:
    ay = ayarlar()
    if not ay.frida_server.exists():
        raise SystemExit(f"frida-server bulunamadı: {ay.frida_server} (.env FRIDA_SERVER)")
    adb.push(ay.frida_server, f"{UZAK_DIZIN}/frida-server")
    adb.kabuk(f"chmod 755 {UZAK_DIZIN}/frida-server")

    # strace: önce cihazdaki (userdebug imajlarda hazır gelir), yoksa .env STRACE_YOLU
    yol = ""
    for aday in ("/system/bin/strace", "/system/xbin/strace", "/vendor/bin/strace"):
        if adb.kabuk(f"[ -x {aday} ] && echo var").strip() == "var":
            yol = aday
            break
    if not yol and ay.strace_yolu:
        adb.push(Path(ay.strace_yolu), f"{UZAK_DIZIN}/strace")
        adb.kabuk(f"chmod 755 {UZAK_DIZIN}/strace")
        yol = f"{UZAK_DIZIN}/strace"
    if not yol:
        raise SystemExit(
            "Cihazda strace yok ve .env STRACE_YOLU boş. x86_64 statik strace dosyasının yolunu yazın."
        )
    adb.kabuk(f"echo {yol} > {STRACE_KAYIT}")
    log.info("strace: %s (%s)", yol, adb.kabuk(f"{yol} -V | head -1"))

    komutlar = [
        "settings put global window_animation_scale 0",
        "settings put global transition_animation_scale 0",
        "settings put global animator_duration_scale 0",
        "settings put global package_verifier_enable 0",
        "settings put global verifier_verify_adb_installs 0",
        "settings put system screen_off_timeout 2147483647",
        "settings put secure lock_screen_lock_after_timeout 2147483647",
        "settings put global stay_on_while_plugged_in 7",
        "svc power stayon true",
        "settings put system accelerometer_rotation 0",
        "settings put secure show_ime_with_hard_keyboard 0",
        "locksettings set-disabled true",
        "settings put global auto_time 1",
    ]
    for k in komutlar:
        adb.kabuk(k)
    # Kontrollü ağ: sadece host (10.0.2.2: sahte HTTP/HTTPS) ve emülatör DNS'i (10.0.2.3) serbest
    ag = [
        "iptables -F OUTPUT",
        "iptables -A OUTPUT -o lo -j ACCEPT",
        "iptables -A OUTPUT -d 10.0.2.2 -j ACCEPT",
        "iptables -A OUTPUT -d 10.0.2.3 -j ACCEPT",
        "iptables -A OUTPUT -d 10.0.2.15 -j ACCEPT",
        "iptables -A OUTPUT -j REJECT",
        "ip6tables -F OUTPUT",
        "ip6tables -A OUTPUT -o lo -j ACCEPT",
        "ip6tables -A OUTPUT -j REJECT",
    ]
    for k in ag:
        adb.kabuk(k)
    frida_baslat(adb)


ISIMLER = [
    "Ahmet Yılmaz",
    "Ayşe Kaya",
    "Mehmet Demir",
    "Fatma Şahin",
    "Mustafa Çelik",
    "Emine Yıldız",
    "Ali Öztürk",
    "Zeynep Aydın",
    "Hüseyin Arslan",
    "Elif Doğan",
    "Murat Kılıç",
    "Hatice Aslan",
    "İbrahim Çetin",
    "Merve Kara",
    "Hasan Koç",
    "Esra Kurt",
    "Yusuf Özdemir",
    "Büşra Şimşek",
    "Ömer Polat",
    "Seda Erdoğan",
    "Annem",
    "Babam",
    "İş - Kerem Bey",
    "Kuaför Selin",
    "Kardeşim",
]
SMS_METINLERI = [
    "Akşam geliyor musun?",
    "Toplantı 14:00'e alındı",
    "Doğum günün kutlu olsun!",
    "Kargonuz yola çıktı, takip no: 3847562",
    "Tamam, görüşürüz",
    "Faturanız 249,90 TL",
    "Eve gelirken ekmek al",
    "Maç kaçta başlıyor?",
    "Ödevi gönderdim",
    "Yarın arar mısın?",
]


def _kullanici_izleri(adb: Adb) -> None:
    """Ortam B: gerçek bir kullanıcının telefonunda olacak izler. Sabit tohum -> her seferinde aynı içerik."""
    rnd = random.Random(440)  # noqa: S311  (sahte kullanıcı verisi, tekrarlanabilir olmalı)
    adb.kabuk("setprop persist.sys.timezone Europe/Istanbul")
    for i, ad in enumerate(ISIMLER):
        tel = (
            f"+90 5{rnd.randint(30, 59)} {rnd.randint(100, 999)} {rnd.randint(10, 99)} {rnd.randint(10, 99)}"
        )
        adb.kabuk(
            "content insert --uri content://com.android.contacts/raw_contacts "
            "--bind account_type:n: --bind account_name:n:"
        )
        rid = i + 1
        adb.kabuk(
            f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{rid} "
            f"--bind mimetype:s:vnd.android.cursor.item/name --bind data1:s:'{ad}'"
        )
        adb.kabuk(
            f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{rid} "
            f"--bind mimetype:s:vnd.android.cursor.item/phone_v2 --bind data1:s:'{tel}' --bind data2:i:2"
        )
    simdi = int(time.time() * 1000)
    for _ in range(30):
        tel = f"+905{rnd.randint(30, 59)}{rnd.randint(1000000, 9999999)}"
        tarih = simdi - rnd.randint(1, 60) * 86400000
        adb.kabuk(
            f"content insert --uri content://sms --bind address:s:{tel} "
            f"--bind body:s:'{rnd.choice(SMS_METINLERI)}' --bind type:i:{rnd.choice([1, 2])} "
            f"--bind date:l:{tarih} --bind read:i:1"
        )
        adb.kabuk(
            f"content insert --uri content://call_log/calls --bind number:s:{tel} "
            f"--bind type:i:{rnd.choice([1, 2, 3])} --bind duration:i:{rnd.randint(5, 900)} "
            f"--bind date:l:{tarih}"
        )
    _fotograflar(adb, rnd)
    for k in (
        "dumpsys battery set level 73",
        "dumpsys battery set ac 0",
        "dumpsys battery set usb 0",
        "dumpsys battery unplug",
        "settings put global bluetooth_on 1",
    ):
        adb.kabuk(k)


def _fotograflar(adb: Adb, rnd: random.Random, adet: int = 12) -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        log.warning("Pillow yok, fotoğraf eklenmedi")
        return
    gecici = ayarlar().onbellek_dir / "foto"
    gecici.mkdir(parents=True, exist_ok=True)
    adb.kabuk("mkdir -p /sdcard/DCIM/Camera")
    for _ in range(adet):
        img = Image.new("RGB", (1200, 900), tuple(rnd.randint(30, 220) for _ in range(3)))
        d = ImageDraw.Draw(img)
        for _ in range(25):
            x, y = rnd.randint(0, 1100), rnd.randint(0, 800)
            d.ellipse(
                [x, y, x + rnd.randint(20, 200), y + rnd.randint(20, 200)],
                fill=tuple(rnd.randint(0, 255) for _ in range(3)),
            )
        yol = (
            gecici
            / f"IMG_2025{rnd.randint(1, 12):02d}{rnd.randint(1, 28):02d}_{rnd.randint(100000, 235959)}.jpg"
        )
        img.save(yol, quality=85)
        adb.push(yol, f"/sdcard/DCIM/Camera/{yol.name}")
    adb.kabuk("content call --method scan_volume --uri content://media --arg external_primary")


def snapshotlari_hazirla(cift_sayisi: int = 1) -> None:
    """Her emülatör örneği için AVD oluşturur ve temiz_A / temiz_B snapshot'larını kaydeder.
    Çift başına 2 AVD (A portu ve B portu). Her AVD birebir aynı adımlarla hazırlanır."""
    portlar = [p for i in range(cift_sayisi) for p in cift_portlari(i)]
    for port in portlar:
        ad = avd_adi(port)
        snap = ayarlar().avd_home / f"{ad}.avd" / "snapshots" / "temiz_B"
        if snap.exists():
            log.info("%s hazır, atlanıyor", ad)
            continue
        avd_olustur(ad)
        emu = baslat(port, None, salt_okunur=False)
        adb = emu.adb
        try:
            _ortak_kurulum(adb)
            time.sleep(5)
            adb.snapshot_kaydet("temiz_A")
            log.info("%s: temiz_A kaydedildi", ad)
            _kullanici_izleri(adb)
            time.sleep(5)
            adb.snapshot_kaydet("temiz_B")
            log.info("%s: temiz_B kaydedildi", ad)
        finally:
            adb.kapat()
            if emu.surec:
                try:
                    emu.surec.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    emu.surec.kill()

"""adb için ince bir sarmalayıcı. Her emülatör kendi seri numarasıyla (emulator-5554 gibi) yönetilir."""

from __future__ import annotations

import contextlib
import logging
import subprocess
import time
from pathlib import Path

from ..config import ayarlar

log = logging.getLogger(__name__)


class AdbHatasi(RuntimeError):
    pass


class Adb:
    def __init__(self, seri: str) -> None:
        self.seri = seri
        self._adb = ayarlar().adb

    # ---- temel -------------------------------------------------------------------------
    def calistir(self, *args: str, zaman_asimi: float = 60, kontrol: bool = True) -> str:
        komut = [self._adb, "-s", self.seri, *args]
        # subprocess.run(timeout=...) Windows'ta zaman aşımından sonra da sonsuza dek bekleyebiliyor
        # (boru başka bir süreçte açık kalırsa). Bu yüzden öldürdükten sonra en fazla 5 sn beklenir.
        p = subprocess.Popen(
            komut,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            out, err = p.communicate(timeout=zaman_asimi)
        except subprocess.TimeoutExpired as e:
            p.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.communicate(timeout=5)
            raise AdbHatasi(f"zaman aşımı: {' '.join(args)[:120]}") from e
        if kontrol and p.returncode != 0:
            raise AdbHatasi(f"{' '.join(args)[:120]} -> {p.returncode}: {(err or out).strip()[:300]}")
        return (out or "").strip()

    def kabuk(self, komut: str, zaman_asimi: float = 60, kontrol: bool = False) -> str:
        return self.calistir("shell", komut, zaman_asimi=zaman_asimi, kontrol=kontrol)

    def arka_plan(self, komut: str) -> subprocess.Popen:
        """Cihazda uzun süren bir komutu (strace, monkey) başlatır; Popen nesnesini döndürür."""
        return subprocess.Popen(
            [self._adb, "-s", self.seri, "shell", komut], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    # ---- yaşam döngüsü -----------------------------------------------------------------
    def acilis_bekle(self, zaman_asimi: float = 240) -> None:
        bitis = time.time() + zaman_asimi
        self.calistir("wait-for-device", zaman_asimi=zaman_asimi)
        while time.time() < bitis:
            if self.kabuk("getprop sys.boot_completed", zaman_asimi=15).strip() == "1":
                return
            time.sleep(2)
        raise AdbHatasi(f"{self.seri} açılmadı")

    def root(self) -> None:
        if self.kabuk("id -u").strip() == "0":
            return
        self.calistir("root", kontrol=False)
        time.sleep(2)
        self.calistir("wait-for-device", zaman_asimi=60)
        if self.kabuk("id -u").strip() != "0":
            raise AdbHatasi("adb root başarısız (Google Play imajı mı seçildi?)")

    def snapshot_yukle(self, ad: str) -> None:
        cikti = self.calistir("emu", "avd", "snapshot", "load", ad, zaman_asimi=120, kontrol=False)
        if "KO" in cikti:
            raise AdbHatasi(f"snapshot yüklenemedi: {cikti}")

    def snapshot_kaydet(self, ad: str) -> None:
        cikti = self.calistir("emu", "avd", "snapshot", "save", ad, zaman_asimi=300, kontrol=False)
        if "KO" in cikti:
            raise AdbHatasi(f"snapshot kaydedilemedi: {cikti}")

    def kapat(self) -> None:
        self.calistir("emu", "kill", kontrol=False, zaman_asimi=30)

    # ---- dosya / paket -----------------------------------------------------------------
    def push(self, yerel: Path, uzak: str) -> None:
        self.calistir("push", str(yerel), uzak, zaman_asimi=300)

    def pull(self, uzak: str, yerel: Path) -> bool:
        try:
            self.calistir("pull", uzak, str(yerel), zaman_asimi=300)
            return yerel.exists()
        except AdbHatasi:
            return False

    def kur(self, apk: Path) -> tuple[bool, str]:
        # -g: bütün izinler kurulumda verilir (iki ortamda eşit; izin diyaloğu Monkey'i kilitlemesin)
        # -t: test APK'larına izin, -r: varsa üzerine yaz
        try:
            cikti = self.calistir("install", "-r", "-t", "-g", str(apk), zaman_asimi=240, kontrol=False)
        except AdbHatasi as e:
            return False, str(e)
        return ("Success" in cikti), cikti[-300:]

    def kaldir(self, paket: str) -> None:
        self.calistir("uninstall", paket, kontrol=False, zaman_asimi=60)

    def pid(self, paket: str) -> int:
        cikti = self.kabuk(f"pidof {paket}", zaman_asimi=10).split()
        return int(cikti[0]) if cikti and cikti[0].isdigit() else 0

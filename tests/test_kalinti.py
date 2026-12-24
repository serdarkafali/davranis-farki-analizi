"""Yarım kalan koşudan sonra yeniden başlatma ve hata çıktısında gizli bilgi."""

import dataclasses
import subprocess
import sys

import psutil

from dfa.config import ayarlar
from dfa.emulator.yonetici import eski_ornegi_temizle


def _uyuyan(ad):
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "-avd", ad])


def test_yalnizca_ayni_avd_kapatilir_ve_kilitler_silinir(tmp_path):
    for ad in ("t_5554", "t_5556"):
        (tmp_path / f"{ad}.avd" / "hardware-qemu.ini.lock").mkdir(parents=True)
        (tmp_path / f"{ad}.avd" / "multiinstance.lock").touch()
        (tmp_path / f"{ad}.avd" / "config.ini").touch()
    eski, baska = _uyuyan("t_5556"), _uyuyan("t_5554")
    try:
        eski_ornegi_temizle("t_5556", tmp_path)
        assert not psutil.pid_exists(eski.pid)  # süreç gerçekten kapandı
        assert baska.poll() is None
        assert [p.name for p in (tmp_path / "t_5556.avd").iterdir()] == ["config.ini"]
        assert len(list((tmp_path / "t_5554.avd").glob("*.lock"))) == 2
    finally:
        eski.kill()
        baska.kill()


def test_anahtarlar_yazdirilmaz():
    ay = dataclasses.replace(ayarlar(), mb_auth_key="GIZLI1", vt_api_key="GIZLI2", database_url="GIZLI3")
    assert "GIZLI" not in repr(ay)

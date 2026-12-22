"""Gerçekçi ağ (sahte ağ kuralları, CA kurulumu, internet doğrulama) ve tetikleme adımları."""

import importlib.util
import struct
import zlib
from pathlib import Path

from dfa.emulator import ag, tetik

_spec = importlib.util.spec_from_file_location(
    "kurallar", Path(__file__).parents[1] / "docker" / "sahte_ag" / "kurallar.py"
)
kurallar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kurallar)


class TestKurallar:
    def test_internet_kontrolu_204(self):
        assert kurallar.cevap_sec("GET", "/generate_204")[0] == 204
        assert kurallar.cevap_sec("GET", "/gen_204?x=1") == (204, "text/plain", b"")

    def test_dosya_turune_gore_cevap(self):
        assert kurallar.cevap_sec("GET", "/a/logo.png")[1] == "image/png"
        assert kurallar.cevap_sec("GET", "/")[1].startswith("text/html")
        assert kurallar.cevap_sec("POST", "/api/v1/gate")[1] == "application/json"
        assert kurallar.cevap_sec("GET", "/x/payload.apk")[0] == 404
        assert kurallar.cevap_sec("GET", "/lib.dex")[0] == 404

    def test_png_gecerli(self):
        png = kurallar.PNG_1x1
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        uzunluk = struct.unpack(">I", png[8:12])[0]
        assert (
            zlib.crc32(png[12 : 16 + uzunluk]) & 0xFFFFFFFF
            == struct.unpack(">I", png[16 + uzunluk : 20 + uzunluk])[0]
        )

    def test_rastgele_adlar(self):
        for ad in ("xkqzvbtrplmw.com", "a8f3k2m9x7q1.net", "qwrtzpsdfghjkl.org"):
            assert kurallar.rastgele_gibi(ad), ad
        for ad in (
            "www.google.com",
            "connectivitycheck.gstatic.com",
            "api.telegram.org",
            "play.googleapis.com",
            "bankofamerica-secure.com",
            "firebaseinstallations.googleapis.com",
            "graph.facebook.com",
            "www.bbc.co.uk",
            "akakce.com.tr",
            "dl.dropboxusercontent.com",
            "android.clients.google.com",
        ):
            assert not kurallar.rastgele_gibi(ad), ad

    def test_gecikme_sabit_ve_aralikta(self):
        assert kurallar.gecikme_ms("a.com") == kurallar.gecikme_ms("A.COM")
        assert all(30 <= kurallar.gecikme_ms(f"h{i}.com") <= 150 for i in range(200))


class _Adb:
    def __init__(self, cevaplar=None):
        self.komutlar: list[str] = []
        self.itilen: list[tuple] = []
        self.cevaplar = cevaplar or {}

    def kabuk(self, k, zaman_asimi=60, kontrol=False):
        self.komutlar.append(k)
        for anahtar, deger in self.cevaplar.items():
            if anahtar in k:
                return deger() if callable(deger) else deger
        return ""

    def push(self, yerel, uzak):
        self.itilen.append((yerel, uzak))


class TestAg:
    def test_ca_dosyasi_ve_kurulum(self, tmp_path):
        assert ag.ca_dosyasi(tmp_path) is None
        assert ag.ca_kur(_Adb(), None) == "ca=yok"
        (tmp_path / "ca").mkdir()
        (tmp_path / "ca" / "9b1f6701.0").write_text("pem")
        ca = ag.ca_dosyasi(tmp_path)
        adb = _Adb({"mount -t tmpfs": "KURULDU"})
        assert ag.ca_kur(adb, ca) == "ca=ok"
        assert adb.itilen[0][1].endswith("/9b1f6701.0")

    def test_betik_zaten_kuruluysa_dokunmaz(self):
        b = ag.ca_betigi("x.0")
        assert b.startswith("if [ -f /system/etc/security/cacerts/x.0 ]; then echo VAR; exit 0; fi")
        assert "chcon u:object_r:system_file:s0" in b

    def test_internet_dogrula(self, monkeypatch):
        monkeypatch.setattr(ag.time, "sleep", lambda s: None)
        assert ag.internet_dogrula(_Adb({"grep -c": "2"})) == "internet=zaten"
        durum = iter(["0", "0", "1"])
        adb = _Adb({"grep -c": lambda: next(durum)})
        assert ag.internet_dogrula(adb) == "internet=dogrulandi"
        assert any("svc wifi disable" in k for k in adb.komutlar)
        assert any("captive_portal_use_https 0" in k for k in adb.komutlar)


class TestTetik:
    def test_bilesenler_yalniz_bu_paket(self):
        cikti = "com.a/.S1\n  com.b/.X\ncom.a/com.a.svc.S2\ncom.a/.S1\n"
        assert tetik.bilesenler(cikti, "com.a") == ["com.a/.S1", "com.a/com.a.svc.S2"]
        assert tetik.bilesenler(cikti, "com.ab") == []

    def test_tetikleme_sirasi_ve_notu(self):
        adb = _Adb(
            {
                "query-services --components -a android.accessibilityservice": "com.m/.Acc\n",
                "query-receivers": "com.m/.Admin\n",
                "dpm set-active-admin": "Success: Active admin set",
                "get-role-holders": "com.android.messaging",
            }
        )
        once = tetik.tetikle_once(adb, "com.m")
        assert not any(
            "accessibility" in k or "dpm" in k for k in adb.komutlar
        )  # servisler başlamadan verilmez
        assert any("MANAGE_EXTERNAL_STORAGE" in k for k in adb.komutlar)
        sonra = tetik.tetikle_sonra(adb, "com.m")
        (not_,) = tetik.tetik_notu(sonra | once)
        assert not_ == "tetik=erisilebilirlik:1,bildirim:0,yonetici:1,appops:5,sms_rol:0"
        assert "settings put secure enabled_accessibility_services com.m/.Acc" in adb.komutlar

    def test_guvenli_hata_yutar(self):
        def patla(adb, paket):
            raise tetik.AdbHatasi("cihaz yok")

        assert tetik.guvenli(patla, _Adb(), "x") == ({}, "cihaz yok")

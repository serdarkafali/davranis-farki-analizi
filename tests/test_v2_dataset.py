"""v2 veri hattı: seçim kuralları, APKPure ayrıştırma, VirusTotal istemcisi, manifest yükseltme."""

import io
import json
import zipfile
from types import SimpleNamespace

import httpx
import pytest

from dfa.dataset import apkpure
from dfa.dataset.apk_meta import ApkKimligi
from dfa.dataset.manifest import Manifest, ManifestSatiri
from dfa.dataset.secim import SecimOzeti, sec
from dfa.dataset.virustotal import VtIstemci, VtKotaAsildi, durum_belirle


def _s(sha, etiket="zararli", paket="", aile="Ermac", kaynak="malwarebazaar", vt="", uyumlu=1):
    return ManifestSatiri(
        sha256=sha,
        etiket=etiket,
        aile=aile,
        kaynak=kaynak,
        dosya=f"{sha}.apk",
        boyut=1,
        paket=paket or f"pkg.{sha}",
        uyumlu=uyumlu,
        vt_durum=vt,
    )


class TestSecim:
    def test_paket_basina_bir_ve_deterministik(self):
        satirlar = [_s("a1", paket="x.y"), _s("a2", paket="x.y"), _s("a3", paket="x.y"), _s("b1")]
        s1, oz = sec(satirlar, dengele=False)
        s2, _ = sec(list(reversed(satirlar)), dengele=False)
        assert [x.sha256 for x in s1] == [x.sha256 for x in s2]
        assert sum(1 for x in s1 if x.paket == "x.y") == 1
        assert oz.paket_tekrari_elenen == 2

    def test_dengeleme_esit_sinif(self):
        z = [_s(f"z{i}") for i in range(10)]
        i = [_s(f"i{k}", "iyi", aile="benign", kaynak="fdroid") for k in range(4)]
        secilen, oz = sec(z + i, dengele=True)
        assert oz.secilen == {"zararli": 4, "iyi": 4}
        assert len(secilen) == 8

    def test_uyumsuz_alinmaz(self):
        secilen, _ = sec([_s("a", uyumlu=0), _s("b", "iyi", kaynak="fdroid")], dengele=False)
        assert [x.sha256 for x in secilen] == ["b"]

    def test_aile_tavani(self):
        z = [_s(f"e{i}", aile="Ermac") for i in range(6)] + [_s("h1", aile="Hydra")]
        secilen, oz = sec(z, aile_tavani=2, dengele=False)
        aileler = [x.aile for x in secilen]
        assert aileler.count("Ermac") == 2 and aileler.count("Hydra") == 1
        assert oz.aile_tavani_elenen == 4

    def test_vt_kurallari(self):
        satirlar = [
            _s("t", "iyi", kaynak="apkpure", vt="temiz"),
            _s("k", "iyi", kaynak="apkpure", vt="zararli"),
            _s("b", "iyi", kaynak="apkpure", vt="bilinmiyor"),
            _s("y", "iyi", kaynak="apkpure", vt=""),
            _s("f", "iyi", kaynak="fdroid", vt=""),
        ]
        secilen, _ = sec(satirlar, dengele=False)
        assert {x.sha256 for x in secilen} == {"t", "f"}
        kabul, _ = sec(satirlar, dengele=False, vt_bilinmiyor_kabul=True)
        assert {x.sha256 for x in kabul} == {"t", "b", "f"}

    def test_iyi_kaynaklar_esit_dagilir(self):
        iyi = [_s(f"f{i}", "iyi", kaynak="fdroid") for i in range(20)] + [
            _s(f"a{i}", "iyi", kaynak="apkpure", vt="temiz") for i in range(20)
        ]
        z = [_s(f"z{i}") for i in range(10)]
        _, oz = sec(iyi + z, dengele=True)
        assert oz.iyi_kaynaklar == {"fdroid": 5, "apkpure": 5}

    def test_bir_kaynak_biterse_digeri_doldurur(self):
        iyi = [_s(f"f{i}", "iyi", kaynak="fdroid") for i in range(20)] + [
            _s("a0", "iyi", kaynak="apkpure", vt="temiz")
        ]
        z = [_s(f"z{i}") for i in range(10)]
        _, oz = sec(iyi + z, dengele=True)
        assert oz.iyi_kaynaklar == {"fdroid": 9, "apkpure": 1}

    def test_sonuc_tipi(self):
        _, oz = sec([])
        assert isinstance(oz, SecimOzeti) and oz.secilen == {}


def _zip(adlar: list[str]) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for a in adlar:
            z.writestr(a, "x")
    return b.getvalue()


class TestApkpure:
    def test_paket_turu(self):
        assert apkpure.paket_turu(_zip(["AndroidManifest.xml", "classes.dex"])) == "apk"
        assert apkpure.paket_turu(_zip(["manifest.json", "base.apk", "config.arm64.apk"])) == "xapk"
        assert apkpure.paket_turu(b"<html>403</html>") == "gecersiz"
        assert apkpure.paket_turu(_zip(["readme.txt"])) == "gecersiz"

    def test_aday_dosyasi_okunur(self):
        adaylar = apkpure.adaylari_oku()
        assert len(adaylar) > 300
        assert len({a.paket for a in adaylar}) == len(adaylar)
        assert all("." in a.paket for a in adaylar)

    def test_adaylar_ozel_dosyadan(self, tmp_path):
        d = tmp_path / "a.txt"
        d.write_text("# yorum\n# [weather]\ncom.a.b\ncom.a.b\n# [tools]\ncom.c.d\n", encoding="utf-8")
        assert [(a.paket, a.kategori) for a in apkpure.adaylari_oku(d)] == [
            ("com.a.b", "weather"),
            ("com.c.d", "tools"),
        ]

    def _ay(self, tmp_path):
        return SimpleNamespace(
            data_dir=tmp_path,
            ham_iyi_dir=tmp_path / "raw" / "benign",
            emu_api_level=30,
            emu_arm_translation=True,
        )

    def _kimlik(self, _b):
        return ApkKimligi("com.a.b", 24, 33, [], "cc", 5, True)

    def test_xapk_reddedilir_ve_dosya_yazilmaz(self, tmp_path):
        m = Manifest(tmp_path / "m.csv")
        sonuc, neden = apkpure.apk_isle(
            self._ay(tmp_path), m, _zip(["manifest.json", "a.apk"]), "apkpure", "tools", None, self._kimlik
        )
        assert sonuc == "xapk" and "XAPK" in neden
        assert m.satirlar() == []

    def test_gecerli_apk_vt_temizse_eklenir(self, tmp_path):
        class Vt:
            def sorgula(self, sha):
                return SimpleNamespace(durum="temiz", kotu=0)

        m = Manifest(tmp_path / "m.csv")
        veri = _zip(["AndroidManifest.xml"])
        sonuc, _ = apkpure.apk_isle(self._ay(tmp_path), m, veri, "apkpure", "tools", Vt(), self._kimlik)
        assert sonuc == "uyumlu"
        (satir,) = m.satirlar()
        assert satir.etiket == "iyi" and satir.vt_durum == "temiz" and satir.kategori == "tools"
        assert (tmp_path / "raw" / "benign" / f"{satir.sha256}.apk").exists()
        # aynı dosya ikinci kez eklenmez
        assert (
            apkpure.apk_isle(self._ay(tmp_path), m, veri, "apkpure", "tools", Vt(), self._kimlik)[0]
            == "zaten_var"
        )

    def test_vt_zararli_elenir(self, tmp_path):
        class Vt:
            def sorgula(self, sha):
                return SimpleNamespace(durum="zararli", kotu=7)

        m = Manifest(tmp_path / "m.csv")
        sonuc, neden = apkpure.apk_isle(
            self._ay(tmp_path), m, _zip(["AndroidManifest.xml"]), "apkpure", "x", Vt(), self._kimlik
        )
        assert sonuc == "vt_zararli" and "7" in neden
        assert m.satirlar() == []
        assert not (tmp_path / "raw").exists()


def _vt(yanitlar: list[httpx.Response], tmp_path=None):
    it = iter(yanitlar)
    istemci = httpx.Client(transport=httpx.MockTransport(lambda r: next(it)))
    gecen: list[float] = []
    return VtIstemci(
        "k",
        onbellek=(tmp_path / "vt.jsonl") if tmp_path else None,
        http=istemci,
        aralik_sn=10,
        uyku=gecen.append,
        saat=lambda: 0.0,
    ), gecen


def _ok(kotu):
    return httpx.Response(
        200, json={"data": {"attributes": {"last_analysis_stats": {"malicious": kotu, "harmless": 60}}}}
    )


class TestVirusTotal:
    def test_durum_esigi(self):
        assert (
            durum_belirle(0) == "temiz" and durum_belirle(1) == "zararli" and durum_belirle(2, 2) == "temiz"
        )

    def test_temiz_zararli_bilinmiyor(self):
        vt, _ = _vt([_ok(0), _ok(3), httpx.Response(404)])
        assert vt.sorgula("A" * 64).durum == "temiz"
        r = vt.sorgula("b" * 64)
        assert r.durum == "zararli" and r.kotu == 3
        assert vt.sorgula("c" * 64).durum == "bilinmiyor"

    def test_onbellek_ve_yeniden_baslatma(self, tmp_path):
        vt, _ = _vt([_ok(0)], tmp_path)
        vt.sorgula("a" * 64)
        yeni, _ = _vt([], tmp_path)  # hiç yanıt yok: ağa gidilirse StopIteration olur
        assert yeni.onbellekte_mi("a" * 64) and yeni.sorgula("a" * 64).durum == "temiz"
        assert json.loads((tmp_path / "vt.jsonl").read_text().splitlines()[0])["sha256"] == "a" * 64

    def test_istekler_arasi_bekleme(self):
        vt, gecen = _vt([_ok(0)])
        vt._son_istek = 0.0  # az önce istek yapılmış gibi
        vt.sorgula("a" * 64)
        assert gecen == [10]

    def test_gunluk_kota_ve_gecersiz_anahtar(self):
        vt, _ = _vt([httpx.Response(429, text="QuotaExceededError")])
        with pytest.raises(VtKotaAsildi):
            vt.sorgula("a" * 64)
        vt2, _ = _vt([httpx.Response(401, text="no")])
        with pytest.raises(VtKotaAsildi, match="VT_API_KEY"):
            vt2.sorgula("b" * 64)


class TestManifestYukseltme:
    def test_eski_basliktan_yukseltir_ve_yedekler(self, tmp_path):
        yol = tmp_path / "manifest.csv"
        yol.write_text(
            "sha256,etiket,aile,kaynak,dosya,boyut,paket,min_sdk,target_sdk,abiler,sertifika_sha256,izin_sayisi,"
            "internet_izni,uyumlu,uyumsuzluk_nedeni,ilk_gorulme,kategori\n"
            "aa,iyi,benign,fdroid,x.apk,5,a.b,21,30,,cc,3,1,1,,2026-01-01,Tools\n",
            encoding="utf-8",
        )
        m = Manifest(yol)
        (s,) = m.satirlar()
        assert s.vt_durum == "" and s.vt_kotu == 0 and s.paket == "a.b"
        assert "vt_durum" in yol.read_text().splitlines()[0]
        assert yol.with_suffix(".csv.v1yedek").exists()
        assert len(Manifest(yol).satirlar()) == 1

    def test_guncelle(self, tmp_path):
        m = Manifest(tmp_path / "m.csv")
        m.ekle(_s("aa", "iyi", kaynak="fdroid"))
        m.guncelle("AA", vt_durum="temiz", vt_kotu=0)
        assert Manifest(tmp_path / "m.csv").satirlar()[0].vt_durum == "temiz"


class TestGeriSarma:
    def test_sorgu_worker_onekiyle_sinirlanir(self, monkeypatch):
        gorulen = {}

        class Ses:
            def execute(self, sorgu, prm):
                gorulen["sql"], gorulen["prm"] = str(sorgu), prm
                return SimpleNamespace(rowcount=3)

        import contextlib

        from dfa.db import oturum as o

        monkeypatch.setattr(o, "oturum", lambda: contextlib.nullcontext(Ses()))
        assert o.yarim_kalanlari_geri_sar("PC1") == 3
        assert "worker LIKE" in gorulen["sql"] and gorulen["prm"] == {"w": "PC1#%"}
        assert "deneme-1" in gorulen["sql"]
        o.yarim_kalanlari_geri_sar()
        assert "worker LIKE" not in gorulen["sql"]


def test_sonuc_klasoru_kampanyaya_gore_ayrilir(monkeypatch, tmp_path):
    import dfa.config as c

    monkeypatch.setattr(c, "PROJE_KOKU", tmp_path)
    v1 = SimpleNamespace(kampanya="")
    v2 = SimpleNamespace(kampanya="v2")
    assert c.Ayarlar.sonuc_dir.fget(v1) == tmp_path / "sonuclar"
    assert c.Ayarlar.sonuc_dir.fget(v2) == tmp_path / "sonuclar" / "v2"


def test_alt_kume_secimi_ana_kumenin_alt_kumesidir():
    z = [_s(f"z{i}") for i in range(40)]
    i = [_s(f"f{k}", "iyi", kaynak="fdroid") for k in range(60)] + [
        _s(f"a{k}", "iyi", kaynak="apkpure", vt="temiz") for k in range(8)
    ]
    ana, _ = sec(z + i, dengele=True)
    alt, oz = sec(ana, dengele=True, en_fazla_her_sinif=10)
    assert {x.sha256 for x in alt} <= {x.sha256 for x in ana}
    assert oz.secilen == {"zararli": 10, "iyi": 10}

"""Bir ortam takılırsa çift sonsuza dek beklememeli (gözcü / watchdog)."""

import threading
from types import SimpleNamespace

from dfa.emulator import worker


class _Surec:
    def __init__(self, olay):
        self.olay, self.oldu = olay, False

    def kill(self):
        self.oldu = True
        self.olay.set()  # emülatör ölünce takılan çağrı hatayla döner


def test_takilan_ortam_basarisiz_sayilir_ve_emulatorler_oldurulur(monkeypatch):
    olay = threading.Event()
    a = SimpleNamespace(ortam="A", surec=_Surec(olay))
    b = SimpleNamespace(ortam="B", surec=_Surec(olay))

    def sahte_kosu(emu, *args, **kw):
        if emu.ortam == "A":
            olay.wait()  # emülatör öldürülene dek takılı
            raise RuntimeError("baglanti koptu")
        return worker.KosuSonucu(ortam="B", durum="basarili")

    kayit = []
    monkeypatch.setattr(worker, "kosu_yap", sahte_kosu)
    monkeypatch.setattr(worker, "TAKILMA_PAYI_SN", 0.2)
    monkeypatch.setattr(worker, "_db_dene", lambda fn, *a, **k: kayit.append(a[1].ortam))
    apk = SimpleNamespace(sha256="ab" * 32, paket="x.y")
    sa, sb = worker.cift_analiz(a, b, apk, None, sure=0.1)
    assert sa.durum == "basarisiz" and "takildi" in sa.hata
    assert sb.durum == "basarili"
    assert a.surec.oldu and b.surec.oldu
    assert kayit == ["A", "B"]


def test_normal_kosuda_emulator_oldurulmez(monkeypatch):
    a = SimpleNamespace(ortam="A", surec=_Surec(threading.Event()))
    b = SimpleNamespace(ortam="B", surec=_Surec(threading.Event()))
    monkeypatch.setattr(
        worker, "kosu_yap", lambda emu, *x, **k: worker.KosuSonucu(ortam=emu.ortam, durum="basarili")
    )
    monkeypatch.setattr(worker, "_db_dene", lambda *a, **k: None)
    sa, sb = worker.cift_analiz(a, b, SimpleNamespace(sha256="cd" * 32, paket="p"), None, sure=1)
    assert sa.durum == sb.durum == "basarili"
    assert not a.surec.oldu and not b.surec.oldu

"""Web arayüzü: yükleme, güvenlik başlıkları ve canlı akış (emülatör adımı taklit edilir)."""

import http.client
import io
import json
import threading
import time
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest
import pyzipper

from dfa.arayuz import sunucu
from dfa.config import PROJE_KOKU

APK = (PROJE_KOKU / "pozitif_kontrol" / "apk" / "kontrol_acik.apk").read_bytes()


@pytest.fixture(scope="module")
def web():
    app = sunucu.App()
    s = ThreadingHTTPServer(("127.0.0.1", 0), object)  # type: ignore[arg-type]
    port = s.server_address[1]
    s.RequestHandlerClass = sunucu.make_handler(app, port)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    for _ in range(300):
        if app.predictor or app.model_error:
            break
        time.sleep(0.1)
    assert not app.model_error

    def call(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        c.request(method, path, body, {"X-DFA": "1"} | {k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse()
        data = r.read()
        return r.status, json.loads(data) if "json" in r.getheader("Content-Type") else data

    yield SimpleNamespace(app=app, call=call)
    s.shutdown()
    app.close()


def test_page_and_samples(web):
    assert web.call("GET", "/")[0] == 200
    assert len(web.call("GET", "/api/ornekler")[1]) == 987


def test_foreign_site_cannot_send_requests(web):
    assert web.call("GET", "/api/ornekler", Host="kotu.example")[0] == 403
    assert web.call("POST", "/api/yukle", APK, X_DFA="0")[0] == 403


def test_recorded_result(web):
    sha = web.app.predictor.shas[0]
    code, r = web.call("POST", f"/api/kayitli?sha={sha}")
    assert code == 200 and r["A"]["excluded"] >= 1 and r["truth"] and r["B"]


def test_bad_files_are_rejected(web):
    assert web.call("POST", "/api/yukle", b"merhaba")[0] == 400
    assert web.call("POST", "/api/canli?sha=../../x")[0] == 400


def test_malwarebazaar_zip_is_opened():
    buf = io.BytesIO()
    with pyzipper.AESZipFile(buf, "w", encryption=pyzipper.WZ_AES) as z:
        z.setpassword(b"infected")
        z.writestr("ornek.apk", APK)
    assert sunucu.unpack(buf.getvalue()) == APK


def _live(web, monkeypatch, durum, died=-1.0):
    from dfa.emulator import guvenlik, kosucu, worker
    from dfa.ozellik import cikarim

    p = web.app.predictor
    source = p.shas[0]
    folder = web.app.upload(APK, "a.apk")
    monkeypatch.setattr(web.app, "readiness", lambda: [])
    monkeypatch.setattr(guvenlik, "on_kontrol", lambda: None)
    monkeypatch.setattr(worker, "_emulatorleri_ac", lambda n: ("a", "b"))
    closed = []
    monkeypatch.setattr(worker, "_kapat", lambda *e: closed.append(e))
    monkeypatch.setattr(cikarim, "kosu_ozellik", lambda d: p.runs[d[-1]][source])

    def fake(a, b, apk, path, kaydet):
        assert path.exists() and not kaydet
        out = []
        for env in "AB":
            d = path.parent / "kosu" / env
            d.mkdir(parents=True, exist_ok=True)
            kosucu._bildir(env, "izleme", [{"k": "api", "a": "SMS.gonder"}])
            out.append(kosucu.KosuSonucu(ortam=env, durum=durum, ham_dizin=str(d), pid_olu_sn=died))
        return tuple(out)

    monkeypatch.setattr(worker, "cift_analiz", fake)
    assert web.call("POST", f"/api/canli?sha={folder['sha256']}")[0] == 200
    for _ in range(100):
        job = web.call("GET", "/api/is")[1]
        if job["state"] != "calisiyor":
            break
        time.sleep(0.05)
    assert closed == [("a", "b")] and kosucu.izleyici is None
    assert not web.app.uploads[folder["sha256"]]["path"].exists()  # yüklenen APK silindi
    return job


def test_live_run_gives_verdict(web, monkeypatch):
    job = _live(web, monkeypatch, "basarili")
    assert job["state"] == "bitti"
    assert job["result"]["truth"] is None and job["result"]["A"]["excluded"] == 0
    assert job["live"]["A"]["recent"] == ["SMS.gonder"]


def test_short_run_gives_no_verdict(web, monkeypatch):
    job = _live(web, monkeypatch, "eksik", died=12.0)
    assert job["state"] == "hata" and "12. saniyede" in job["error"]


def test_live_needs_isolation(web, monkeypatch):
    k = web.app.upload(APK, "a.apk")
    monkeypatch.setattr(web.app, "readiness", lambda: [{"name": "Güvenlik duvarı", "ok": False, "hint": ""}])
    code, r = web.call("POST", f"/api/canli?sha={k['sha256']}")
    assert code == 400 and "Güvenlik duvarı" in r["error"]

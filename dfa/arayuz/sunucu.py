"""Yerel web arayüzü: APK yüklenir, iki emülatörde koşar, model karar verir (`python -m dfa arayuz`).

Güvenlik:
  * Yalnızca 127.0.0.1'de dinler. Bu sunucu APK çalıştırdığı için başka bir web sitesinin tarayıcı üzerinden istek
    göndermesi engellenir: `Host` başlığı yerel olmalı ve POST isteklerinde özel başlık bulunmalıdır.
  * Canlı koşu, toplu analizle aynı kilitten geçer (ADR-0013): yalıtım doğrulanamazsa emülatör açılmaz.
  * Yüklenen dosya yalnızca `data/tmp/arayuz` içinde durur ve koşu bitince silinir.
"""

from __future__ import annotations

import io
import json
import logging
import re
import threading
import time
import zipfile
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from ..config import ayarlar

log = logging.getLogger(__name__)
PAGE = Path(__file__).with_name("sayfa.html")
MAX_BYTES = 300 * 1024 * 1024
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+")
SHA = re.compile(r"[0-9a-f]{64}")


class UserError(Exception):
    """Kullanıcıya olduğu gibi gösterilecek hata."""


def unpack(data: bytes) -> bytes:
    """Düz APK'yı olduğu gibi, MalwareBazaar ZIP'ini (parola: infected) açarak döndürür."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            files = [i for i in z.infolist() if not i.is_dir()]
            names = {i.filename for i in files}
    except zipfile.BadZipFile as e:
        raise UserError("Bu dosya bir APK değil.") from e
    if "AndroidManifest.xml" in names:
        return data
    if len(files) != 1:
        raise UserError(
            "Dosyanın içinde AndroidManifest.xml yok. XAPK ve APKS paketleri desteklenmiyor, düz .apk yükleyin."
        )
    if files[0].file_size > MAX_BYTES:
        raise UserError("ZIP'in içindeki dosya çok büyük.")
    import pyzipper

    try:
        with pyzipper.AESZipFile(io.BytesIO(data)) as z:
            z.setpassword(b"infected")
            inner: bytes = z.read(files[0].filename)
    except Exception as e:
        raise UserError("ZIP açılamadı. Yalnızca parolası 'infected' olan tek APK'lı ZIP desteklenir.") from e
    if not inner.startswith(b"PK"):
        raise UserError("ZIP'in içindeki dosya bir APK değil.")
    return inner


class App:
    """Arayüzün durumu: model, yüklenen dosyalar ve çalışan (en fazla bir) canlı koşu."""

    def __init__(self) -> None:
        self.predictor: Any = None
        self.model_error = ""
        self.uploads: dict[str, dict] = {}
        self.job: dict[str, Any] = {"state": "bos"}
        self.lock = threading.Lock()
        self.emulators: tuple = ()
        self._events: dict[str, list[dict]] = {}
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        try:
            from ..model.predict import Predictor

            p = Predictor()
            p.predict("A", {}, "0" * 64)  # ilk eğitim: sonraki tahminler beklemesin
            self.predictor = p
        except Exception as e:
            log.exception("Model yüklenemedi")
            self.model_error = f"{type(e).__name__}: {e}"

    def model(self) -> Any:
        if self.predictor is None:
            raise UserError(self.model_error or "Model hazırlanıyor, birkaç saniye sonra yeniden deneyin.")
        return self.predictor

    # ------------------------------------------------------------------ hazırlık
    def readiness(self) -> list[dict]:
        """Canlı koşu için gerekenler. Biri eksikse yalnızca kayıtlı örnekler kullanılabilir."""
        from ..emulator.ag import ca_dosyasi
        from ..emulator.guvenlik import bilgisayari_denetle
        from ..emulator.yonetici import avd_adi, cift_portlari

        ay = ayarlar()
        items = [
            (
                "Android emülatörü kurulu",
                Path(ay.emulator).exists() and Path(ay.adb).exists(),
                "KURULUM.md, bölüm 0",
            )
        ]
        snaps = [
            ay.avd_home / f"{avd_adi(port)}.avd" / "snapshots" / f"temiz_{env}"
            for port, env in zip(cift_portlari(0), "AB", strict=True)
        ]
        items.append(
            ("Emülatörler hazırlanmış", all(s.exists() for s in snaps), "python -m dfa emu-hazirla --cift 1")
        )
        try:
            ca = bool(ca_dosyasi(ay.sahte_ag_kayit_dir))
        except Exception:
            ca = False
        items.append(("Sahte ağın sertifikası var", ca, "docker compose --profile ag up -d --build"))
        items += [(d.ad, d.gecti, d.aciklama) for d in bilgisayari_denetle() if d.zorunlu]
        items.append(("Toplu analiz çalışmıyor", not batch_running(), "önce `calistir` penceresini durdurun"))
        return [{"name": n, "ok": bool(ok), "hint": h} for n, ok, h in items]

    # ------------------------------------------------------------------ yükleme
    def upload(self, data: bytes, filename: str) -> dict:
        from ..dataset.apk_meta import kimlik_cikar, sha256_hex, uyumluluk

        apk = unpack(data)
        try:
            k = kimlik_cikar(apk)
        except Exception as e:
            raise UserError(f"APK okunamadı: {type(e).__name__}") from e
        if not PACKAGE.fullmatch(
            k.paket
        ):  # paket adı emülatör kabuğuna yazılır; yalnızca geçerli ad kabul edilir
            raise UserError("APK'nın paket adı geçersiz.")
        ay = ayarlar()
        ok, why = uyumluluk(k, ay.emu_api_level, ay.emu_arm_translation)
        sha = sha256_hex(apk)
        folder = ay.data_dir / "tmp" / "arayuz"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{sha}.apk"
        path.write_bytes(apk)
        info = {
            "sha256": sha,
            "file": filename[:120],
            "package": k.paket,
            "min_sdk": k.min_sdk,
            "target_sdk": k.target_sdk,
            "abis": k.abiler,
            "size": len(apk),
            "compatible": ok,
            "reason": why,
            "recorded": self.predictor is not None and sha in self.predictor.shas,
        }
        self.uploads[sha] = {"info": info, "path": path, "cert": k.sertifika_sha256}
        return info

    # ------------------------------------------------------------------ sonuç
    def samples(self) -> list[dict]:
        p = self.model()
        return [
            {"sha256": s, "package": p.info[s].paket, "label": p.info[s].etiket, "family": p.info[s].aile}
            for s in p.shas
        ]

    def recorded(self, sha: str) -> dict:
        p = self.model()
        if sha not in p.runs["A"] or sha not in p.runs["B"]:
            raise UserError("Bu APK'nın kayıtlı koşusu yok.")
        s = p.info[sha]
        r = self.result(sha, s.paket, s.sertifika_sha256, p.runs["A"][sha], p.runs["B"][sha])
        return r | {"mode": "kayitli"}

    def result(self, sha: str, package: str, cert: str, a: dict, b: dict | None) -> dict:
        from ..model.predict import THRESHOLD, compare

        p = self.model()
        s = p.info.get(sha)
        return {
            "sha256": sha,
            "package": package,
            "threshold": THRESHOLD,
            "A": p.predict("A", a, sha, package, cert),
            "B": p.predict("B", b, sha, package, cert) if b else None,
            "comparison": compare(a, b or {}),
            "truth": {"label": s.etiket, "family": s.aile, "source": s.kaynak} if s else None,
        }

    # ------------------------------------------------------------------ canlı koşu
    def start(self, sha: str) -> None:
        self.model()
        up = self.uploads.get(sha)
        if up is None or not up["path"].exists():
            raise UserError("Önce APK'yı yükleyin.")
        if not up["info"]["compatible"]:
            raise UserError(f"Bu APK emülatörümüzde çalışmaz: {up['info']['reason']}")
        missing = [i["name"] for i in self.readiness() if not i["ok"]]
        if missing:
            raise UserError("Canlı analiz başlatılmadı. Eksik: " + "; ".join(missing))
        with self.lock:
            if self.job["state"] == "calisiyor":
                raise UserError("Şu anda başka bir APK analiz ediliyor.")
            self._events = {}
            self.job = {
                "state": "calisiyor",
                "sha256": sha,
                "package": up["info"]["package"],
                "started": time.time(),
                "duration": ayarlar().analiz_suresi,
                "stage": {"A": "acilis", "B": "acilis"},
                "since": {},
            }
        threading.Thread(target=self._run, args=(sha, up), daemon=True).start()

    def _watch(self, env: str, stage: str, events: list[dict]) -> None:
        self._events[env] = events
        self.job["stage"][env] = stage
        self.job["since"][env] = time.time()

    def _run(self, sha: str, up: dict) -> None:
        from ..db.modeller import Apk
        from ..emulator import kosucu
        from ..emulator.guvenlik import on_kontrol
        from ..emulator.worker import _emulatorleri_ac, _kapat, cift_analiz
        from ..ozellik.cikarim import kosu_ozellik

        info = up["info"]
        try:
            on_kontrol()
            self.emulators = _emulatorleri_ac(0)
            kosucu.izleyici = self._watch
            apk = Apk(sha256=sha, paket=info["package"], etiket="", aile="")
            try:
                a, b = cift_analiz(*self.emulators, apk, up["path"], kaydet=False)
            finally:
                kosucu.izleyici = None
                _kapat(*self.emulators)  # pcap ancak emülatör kapanınca tamamlanır
                self.emulators = ()
            self.job["stage"] = {"A": "model", "B": "model"}
            runs = {
                s.ortam: {"status": s.durum, "error": s.hata, "died": s.pid_olu_sn, "events": s.olay_sayisi}
                for s in (a, b)
            }
            if a.durum != "basarili":
                raise UserError(run_problem(a.durum, a.hata, a.pid_olu_sn))
            oa = kosu_ozellik(a.ham_dizin)
            ob = kosu_ozellik(b.ham_dizin) if b.durum == "basarili" else None
            r = self.result(sha, info["package"], up["cert"], oa, ob) | {"mode": "canli", "runs": runs}
            r["seconds"] = round(time.time() - self.job["started"])
            (Path(a.ham_dizin).parent / "sonuc.json").write_text(
                json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            self.job = self.job | {"state": "bitti", "result": r}
        except (Exception, SystemExit) as e:  # on_kontrol SystemExit fırlatır
            if not isinstance(e, UserError):
                log.exception("Canlı analiz tamamlanamadı")
            self.job = self.job | {"state": "hata", "error": str(e)[:800]}
        finally:
            up["path"].unlink(missing_ok=True)

    def status(self) -> dict:
        job = dict(self.job)
        job["now"] = time.time()
        job["live"] = {env: live_view(list(ev)) for env, ev in self._events.items()}
        return job

    def close(self) -> None:
        if self.emulators:
            from ..emulator.worker import _kapat

            _kapat(*self.emulators)
        for up in self.uploads.values():
            up["path"].unlink(missing_ok=True)


def run_problem(status: str, error: str, died: float) -> str:
    if status == "basarisiz":
        return (
            f"Uygulama emülatöre kurulamadı ya da başlatılamadı, bu yüzden karar verilemez. Ayrıntı: {error}"
        )
    if 0 <= died < 30:
        return f"Uygulama {died:.0f}. saniyede kapandı. 30 saniyeden kısa kayıtla karar vermiyoruz (rapor, bölüm 5.2)."
    return f"Kayıt eksik kaldığı için karar verilemez. {error}".strip()


def live_view(events: list[dict]) -> dict:
    """Koşu sürerken gösterilen özet: olay sayısı ve son hassas davranışlar."""
    seen: Counter = Counter()
    for o in events:
        if o.get("k") in ("api", "kontrol", "ag"):
            seen[f"{o['k']}:{o.get('a', '')}"] += 1
    recent: list[str] = []
    for o in reversed(events[-400:]):
        name = str(o.get("a", ""))
        if o.get("k") in ("api", "kontrol", "ag") and name not in recent:
            recent.append(name)
        if len(recent) == 6:
            break
    return {"events": len(events), "kinds": len(seen), "recent": recent}


def batch_running() -> bool:
    """Toplu analiz (`dfa calistir`) aynı emülatörleri kullanır; açıkken canlı koşu başlatılmaz."""
    import psutil

    for p in psutil.process_iter(["cmdline"]):
        cmd = p.info["cmdline"] or []
        if "calistir" in cmd and any("dfa" in c for c in cmd):
            return True
    return False


def make_handler(app: App, port: int) -> type[BaseHTTPRequestHandler]:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "DFA"

        def log_message(self, format: str, *args: Any) -> None:
            log.debug(format, *args)

        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: Any, code: int = 200) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _guard(self, fn: Any) -> None:
            if self.headers.get("Host", "") not in hosts:
                self.close_connection = True
                return self._json({"error": "geçersiz adres"}, 403)
            try:
                fn()
            except UserError as e:
                self._json({"error": str(e)}, 400)
            except Exception as e:
                log.exception("istek işlenemedi")
                self._json({"error": f"Beklenmeyen hata: {type(e).__name__}"}, 500)

        def do_GET(self) -> None:
            self._guard(self._get)

        def do_POST(self) -> None:
            self._guard(self._post)

        def _get(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/hazir":
                ready = app.predictor is not None
                self._json({"model": ready, "model_error": app.model_error, "live": app.readiness()})
            elif path == "/api/ornekler":
                self._json(app.samples())
            elif path == "/api/is":
                self._json(app.status())
            else:
                self._json({"error": "bulunamadı"}, 404)

        def _post(self) -> None:
            if self.headers.get("X-DFA") != "1":
                self.close_connection = True
                return self._json({"error": "izin yok"}, 403)
            url = urlparse(self.path)
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_BYTES:
                self.close_connection = True
                raise UserError("Dosya çok büyük (en fazla 300 MB).")
            body = self.rfile.read(size)
            q = parse_qs(url.query)
            sha = q.get("sha", [""])[0]
            if url.path == "/api/yukle":
                return self._json(app.upload(body, q.get("ad", ["dosya.apk"])[0]))
            if not SHA.fullmatch(sha):
                raise UserError("Geçersiz SHA-256.")
            if url.path == "/api/kayitli":
                self._json(app.recorded(sha))
            elif url.path == "/api/canli":
                app.start(sha)
                self._json({"ok": True})
            else:
                self._json({"error": "bulunamadı"}, 404)

    return Handler


def serve(port: int = 8600, open_browser: bool = True) -> None:
    app = App()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, port))
    server.daemon_threads = True
    if open_browser:
        import webbrowser

        threading.Timer(1.0, webbrowser.open, args=(f"http://localhost:{port}",)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Kapatılıyor (açık emülatör varsa o da kapanır)...")
    finally:
        server.server_close()
        app.close()

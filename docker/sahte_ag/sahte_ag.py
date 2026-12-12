"""Kontrollü sahte ağ (hocanın 7. maddesi).

- DNS (53/udp): Her alan adına 10.0.2.2 cevabı verir. 10.0.2.2, emülatörün içinden bakınca
  host bilgisayardır; yani uygulama hangi sunucuya giderse gitsin bu servise gelir.
- HTTP (80) ve HTTPS (443): Her isteğe aynı küçük "200 OK" cevabını verir.

Neden? Canlı internette zararlının sunucusu bir koşuda cevap verip diğerinde vermeyebilir; bu da
A ile B arasında ORTAMDAN DEĞİL internetten kaynaklanan sahte farklar üretir. Burada iki ortam
da birebir aynı cevabı alır, ağ deterministik olur ve zararlı gerçek internete çıkamaz.
Bütün istekler /kayit/ag.jsonl dosyasına yazılır.
"""

import datetime
import json
import os
import socketserver
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dnslib import QTYPE, RR, A, DNSRecord

HEDEF_IP = os.getenv("HEDEF_IP", "10.0.2.2")
KAYIT = "/kayit/ag.jsonl"
os.makedirs("/kayit", exist_ok=True)
_kilit = threading.Lock()


def yaz(olay: dict) -> None:
    olay["z"] = time.time()
    with _kilit, open(KAYIT, "a", encoding="utf-8") as f:
        f.write(json.dumps(olay, ensure_ascii=False) + "\n")


class DNS(socketserver.BaseRequestHandler):
    def handle(self):
        veri, sok = self.request
        try:
            istek = DNSRecord.parse(veri)
        except Exception:
            return
        cevap = istek.reply()
        ad = str(istek.q.qname).rstrip(".")
        if istek.q.qtype in (QTYPE.A, QTYPE.ANY):
            cevap.add_answer(RR(istek.q.qname, QTYPE.A, rdata=A(HEDEF_IP), ttl=30))
        yaz({"tur": "dns", "ad": ad, "qtype": QTYPE[istek.q.qtype]})
        sok.sendto(cevap.pack(), self.client_address)


class HTTP(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _cevap(self):
        uzunluk = int(self.headers.get("Content-Length") or 0)
        govde = self.rfile.read(min(uzunluk, 1_000_000)) if uzunluk else b""
        yaz(
            {
                "tur": "https" if isinstance(self.connection, ssl.SSLSocket) else "http",
                "yontem": self.command,
                "host": self.headers.get("Host", ""),
                "yol": self.path[:300],
                "ua": self.headers.get("User-Agent", "")[:150],
                "govde_bayt": len(govde),
            }
        )
        icerik = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(icerik)))
        self.end_headers()
        self.wfile.write(icerik)

    do_GET = do_POST = do_PUT = do_HEAD = do_DELETE = do_PATCH = do_OPTIONS = _cevap

    def log_message(self, *a):
        pass


# Konteynerin içinde tek süreç çalışır; paylaşılan /tmp riski yoktur.
SERT_YOLU = "/tmp/s.crt"
ANAHTAR_YOLU = "/tmp/s.key"


def sertifika() -> tuple[str, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    anahtar = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ad = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "dfa-sahte-ag")])
    simdi = datetime.datetime.utcnow()
    sert = (
        x509.CertificateBuilder()
        .subject_name(ad)
        .issuer_name(ad)
        .public_key(anahtar.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(simdi - datetime.timedelta(days=1))
        .not_valid_after(simdi + datetime.timedelta(days=365))
        .sign(anahtar, hashes.SHA256())
    )
    with open(SERT_YOLU, "wb") as f:
        f.write(sert.public_bytes(serialization.Encoding.PEM))
    with open(ANAHTAR_YOLU, "wb") as f:
        f.write(
            anahtar.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
    return SERT_YOLU, ANAHTAR_YOLU


def main():
    threading.Thread(
        target=socketserver.ThreadingUDPServer(("0.0.0.0", 53), DNS).serve_forever, daemon=True
    ).start()
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 80), HTTP).serve_forever, daemon=True).start()
    https = ThreadingHTTPServer(("0.0.0.0", 443), HTTP)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(*sertifika())
    https.socket = ctx.wrap_socket(https.socket, server_side=True)
    print(f"Sahte ağ hazır: DNS->{HEDEF_IP}, HTTP:80, HTTPS:443", flush=True)
    https.serve_forever()


if __name__ == "__main__":
    main()

"""Kontrollü sahte ağ (hocanın 7. maddesi), v2: gerçek internete benzetilmiş.

- DNS (53/udp): Gerçek görünen her ada 10.0.2.2 (emülatörden bakınca host) cevabı verir. Rastgele
  üretilmiş gibi görünen adlara NXDOMAIN ("böyle bir ad yok") der; "her ad var" bir sandbox izidir.
- HTTP (80) / HTTPS (443): İstenen dosya türüne uygun küçük ama geçerli cevaplar; Android'in internet
  kontrolüne (generate_204) doğru cevap (204). Sunucuya göre sabit 30-150 ms gecikme.
- HTTPS: Kalıcı bir yerel sertifika otoritesi (CA) her sunucu adı için anında sertifika üretir. CA,
  emülatörün sistem sertifikalarına eklenir (dfa tarafında) ve bağlantılar sertifika hatası vermez.
  Sertifika sabitleyen (pinning) uygulamalar yine bağlanamaz; bu gerçek internetin dışında kalan sınırdır.

Kurallar deterministiktir: A ve B ortamı birebir aynı ağı görür (bkz. kurallar.py).
Zararlı gerçek internete çıkamaz. Bütün istekler /kayit/ag.jsonl dosyasına yazılır.
"""

import datetime
import hashlib
import json
import os
import socketserver
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from dnslib import QTYPE, RCODE, RR, A, DNSRecord
from kurallar import cevap_sec, gecikme_ms, rastgele_gibi

HEDEF_IP = os.getenv("HEDEF_IP", "10.0.2.2")
PORTLAR = (
    int(os.getenv("DNS_PORT", "53")),
    int(os.getenv("HTTP_PORT", "80")),
    int(os.getenv("HTTPS_PORT", "443")),
)
KAYIT_DIZIN = Path(os.getenv("KAYIT_DIZIN", "/kayit"))
KAYIT = str(KAYIT_DIZIN / "ag.jsonl")
CA_DIZIN = KAYIT_DIZIN / "ca"
SERT_DIZIN = Path(
    os.getenv("SERT_DIZIN", "/tmp/sertifikalar")
)  # sunucu sertifikaları: geçici, her açılışta yeniden üretilir
os.makedirs(KAYIT_DIZIN, exist_ok=True)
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
        nx = rastgele_gibi(ad)
        if nx:
            cevap.header.rcode = RCODE.NXDOMAIN
        elif istek.q.qtype in (QTYPE.A, QTYPE.ANY):
            cevap.add_answer(RR(istek.q.qname, QTYPE.A, rdata=A(HEDEF_IP), ttl=300))
        yaz({"tur": "dns", "ad": ad, "qtype": QTYPE[istek.q.qtype], "nxdomain": nx})
        sok.sendto(cevap.pack(), self.client_address)


class HTTP(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "nginx"
    sys_version = ""
    timeout = 60  # HTTP konuşmayan (ham TCP) istemciler iş parçacığını sonsuza dek tutmasın

    def _cevap(self):
        uzunluk = int(self.headers.get("Content-Length") or 0)
        govde = self.rfile.read(min(uzunluk, 1_000_000)) if uzunluk else b""
        host = self.headers.get("Host", "").split(":")[0]
        durum, tur, icerik = cevap_sec(self.command, self.path)
        yaz(
            {
                "tur": "https" if isinstance(self.connection, ssl.SSLSocket) else "http",
                "yontem": self.command,
                "host": host,
                "yol": self.path[:300],
                "ua": self.headers.get("User-Agent", "")[:150],
                "govde_bayt": len(govde),
                "durum": durum,
            }
        )
        time.sleep(gecikme_ms(host) / 1000)
        self.send_response(durum)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(icerik)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(icerik)

    do_GET = do_POST = do_PUT = do_HEAD = do_DELETE = do_PATCH = do_OPTIONS = _cevap

    def log_message(self, *a):
        pass


def _ca_yukle_ya_da_olustur() -> tuple[x509.Certificate, rsa.RSAPrivateKey]:
    """Kalıcı CA: ilk açılışta üretilir, sonra hep aynısı kullanılır (emülatöre bir kez tanıtılsın diye)."""
    CA_DIZIN.mkdir(parents=True, exist_ok=True)
    sert_yolu, anahtar_yolu = CA_DIZIN / "ca.crt", CA_DIZIN / "ca.key"
    if sert_yolu.exists() and anahtar_yolu.exists():
        sert = x509.load_pem_x509_certificate(sert_yolu.read_bytes())
        anahtar = serialization.load_pem_private_key(anahtar_yolu.read_bytes(), password=None)
        return sert, anahtar  # type: ignore[return-value]
    anahtar = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ad = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "DFA Root CA"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DFA"),
        ]
    )
    simdi = datetime.datetime.now(datetime.UTC)
    sert = (
        x509.CertificateBuilder()
        .subject_name(ad)
        .issuer_name(ad)
        .public_key(anahtar.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(simdi - datetime.timedelta(days=2))
        .not_valid_after(simdi + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(True, False, False, False, False, True, True, False, False), critical=True
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(anahtar.public_key()), critical=False)
        .sign(anahtar, hashes.SHA256())
    )
    anahtar_yolu.write_bytes(
        anahtar.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    os.chmod(anahtar_yolu, 0o600)
    pem = sert.public_bytes(serialization.Encoding.PEM)
    sert_yolu.write_bytes(pem)
    # Android sistem deposu dosya adı: subject_hash_old (adın DER'inin MD5'inin ilk 4 baytı, little-endian) + ".0"
    h = int.from_bytes(hashlib.md5(sert.subject.public_bytes()).digest()[:4], "little")  # noqa: S324
    (CA_DIZIN / f"{h:08x}.0").write_bytes(pem)
    return sert, anahtar


class TLSSunucu(ThreadingHTTPServer):
    """TLS el sıkışması kabul eden ana iş parçacığında değil, isteğin kendi iş parçacığında yapılır.
    Böylece yavaş ya da bozuk bir istemci diğer bağlantıları bekletmez."""

    def __init__(self, adres, isleyici, ctx: ssl.SSLContext):
        super().__init__(adres, isleyici)
        self.ctx = ctx

    def get_request(self):
        sok, adres = self.socket.accept()
        return self.ctx.wrap_socket(sok, server_side=True, do_handshake_on_connect=False), adres


class Sertifikaci:
    """SNI'ya göre sunucu sertifikası üretir ve önbelleğe alır."""

    def __init__(self, ca: x509.Certificate, ca_anahtar: rsa.RSAPrivateKey):
        self.ca, self.ca_anahtar = ca, ca_anahtar
        self.anahtar = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._onbellek: dict[str, ssl.SSLContext] = {}
        self._kilit = threading.Lock()
        SERT_DIZIN.mkdir(parents=True, exist_ok=True)
        anahtar_pem = self.anahtar.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
        self.anahtar_yolu = SERT_DIZIN / "sunucu.key"
        self.anahtar_yolu.write_bytes(anahtar_pem)
        os.chmod(self.anahtar_yolu, 0o600)

    def baglam(self, ad: str) -> ssl.SSLContext:
        ad = (ad or "localhost").lower()
        with self._kilit:
            if ad in self._onbellek:
                return self._onbellek[ad]
            simdi = datetime.datetime.now(datetime.UTC)
            sert = (
                x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ad[:64])]))
                .issuer_name(self.ca.subject)
                .public_key(self.anahtar.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(simdi - datetime.timedelta(days=2))
                .not_valid_after(simdi + datetime.timedelta(days=90))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(ad)]), critical=False)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .sign(self.ca_anahtar, hashes.SHA256())
            )
            zincir = SERT_DIZIN / (hashlib.sha256(ad.encode()).hexdigest()[:16] + ".pem")
            zincir.write_bytes(
                sert.public_bytes(serialization.Encoding.PEM)
                + self.ca.public_bytes(serialization.Encoding.PEM)
            )
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(zincir), str(self.anahtar_yolu))
            self._onbellek[ad] = ctx
            return ctx


def main():
    threading.Thread(
        target=socketserver.ThreadingUDPServer(("0.0.0.0", PORTLAR[0]), DNS).serve_forever, daemon=True
    ).start()
    threading.Thread(
        target=ThreadingHTTPServer(("0.0.0.0", PORTLAR[1]), HTTP).serve_forever, daemon=True
    ).start()
    sertifikaci = Sertifikaci(*_ca_yukle_ya_da_olustur())
    ctx = sertifikaci.baglam("localhost")

    def sni(sok, ad, _ctx):
        sok.context = sertifikaci.baglam(ad or "localhost")

    ctx.sni_callback = sni
    https = TLSSunucu(("0.0.0.0", PORTLAR[2]), HTTP, ctx)
    print(f"Sahte ağ hazır (v2): DNS->{HEDEF_IP}, HTTP:80, HTTPS:443, CA: {CA_DIZIN}", flush=True)
    https.serve_forever()


if __name__ == "__main__":
    main()

"""Sahte ağın cevap kuralları (bağımlılıksız; test edilebilsin diye ayrı dosyada).

Amaç: gerçek internete çıkmadan ağı gerçek internete benzetmek. Kurallar DETERMİNİSTİKTİR: aynı istek
her zaman aynı cevabı ve aynı gecikmeyi alır. Böylece A ve B ortamı birebir aynı ağı görür ve ağ,
iki ortam arasında sahte fark üretmez.
"""

from __future__ import annotations

import hashlib
import math
import struct
import zlib
from collections import Counter

# Android'in "internet var mı?" kontrolleri. Doğru cevap boş gövdeli 204'tür; başka bir cevap gelirse
# cihaz ağı "internetsiz" sayar ve pek çok uygulama ağ işlemine hiç başlamaz.
BAGLANTI_KONTROL_YOLLARI = ("/generate_204", "/gen_204")

# Çok kullanılan ikinci seviye alan adı sonekleri (ör. example.co.uk): rastgelelik ölçümü doğru etikete yapılsın.
IKILI_SONEKLER = {
    "co.uk",
    "com.tr",
    "com.br",
    "co.jp",
    "com.au",
    "co.in",
    "com.cn",
    "net.cn",
    "org.uk",
    "gov.tr",
}
SESLILER = set("aeiou")


def _etiket(ad: str) -> str:
    """Alan adının "asıl" etiketi: www.ornek-site.com -> ornek-site; a.b.example.co.uk -> example."""
    parcalar = ad.lower().rstrip(".").split(".")
    if len(parcalar) >= 3 and ".".join(parcalar[-2:]) in IKILI_SONEKLER:
        return parcalar[-3]
    return parcalar[-2] if len(parcalar) >= 2 else parcalar[0]


def entropi(s: str) -> float:
    if not s:
        return 0.0
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in Counter(s).values())


def rastgele_gibi(ad: str) -> bool:
    """Alan adı rastgele üretilmiş (DGA) gibi mi görünüyor?

    Bazı zararlılar uydurma bir adres sorar; cevap gelirse "burası sandbox" der, çünkü gerçek internette
    o adres yoktur. Bu yüzden rastgele görünen adlara "böyle bir ad yok" (NXDOMAIN) denir. Kural bilerek
    tutucudur (gerçek adları yanlışlıkla engellememek için): asıl etiket en az 10 karakter ve
    sesli harf oranı < %20, ya da rakam oranı > %30, ya da entropi > 3,8 bit/karakter.
    """
    e = _etiket(ad)
    harfler = [c for c in e if c.isalpha()]
    if len(e) < 10:
        return False
    sesli_orani = sum(c in SESLILER for c in harfler) / max(1, len(harfler))
    rakam_orani = sum(c.isdigit() for c in e) / len(e)
    return sesli_orani < 0.2 or rakam_orani > 0.3 or entropi(e) > 3.8


def gecikme_ms(host: str) -> int:
    """Sunucuya göre sabit gecikme (30-150 ms). Anında gelen cevap da sandbox izidir; ama rastgele gecikme
    A ile B arasında gürültü üretirdi, bu yüzden gecikme host adından türetilir."""
    h = int(hashlib.sha256(host.lower().encode()).hexdigest()[:8], 16)
    return 30 + h % 121


def _png_1x1() -> bytes:
    """Geçerli, 1x1 piksel saydam PNG."""

    def parca(tur: bytes, veri: bytes) -> bytes:
        return (
            struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + parca(b"IHDR", ihdr)
        + parca(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\x00"))
        + parca(b"IEND", b"")
    )


GIF_1x1 = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
PNG_1x1 = _png_1x1()
HTML = b"<!doctype html><html><head><meta charset=utf-8><title>Welcome</title></head><body><p>OK</p></body></html>"


def cevap_sec(yontem: str, yol: str) -> tuple[int, str, bytes]:
    """(durum kodu, içerik türü, gövde). İstenen dosya türüne uygun, küçük ama geçerli bir cevap.

    Çalıştırılabilir indirmeler (.apk, .dex, .jar, .so, .zip, .bin) için 404 verilir: elimizde gerçek bir
    yük yok ve uydurma bir dosya göndermek zararlının davranışını gerçek dışı yönlere sokardı.
    """
    p = yol.split("?", 1)[0].lower()
    if p.endswith(BAGLANTI_KONTROL_YOLLARI):
        return 204, "text/plain", b""
    if p.endswith((".apk", ".dex", ".jar", ".so", ".zip", ".bin", ".exe")):
        return 404, "text/html", b"<html><body>Not Found</body></html>"
    if p.endswith(".png"):
        return 200, "image/png", PNG_1x1
    if p.endswith((".gif", ".jpg", ".jpeg", ".webp", ".ico")):
        return 200, "image/gif", GIF_1x1
    if p.endswith(".js"):
        return 200, "application/javascript", b"/* ok */"
    if p.endswith(".css"):
        return 200, "text/css", b"/* ok */"
    if p.endswith(".txt"):
        return 200, "text/plain", b"ok"
    if (
        yontem == "GET"
        and (p.endswith((".html", ".htm", ".php", "/")) or "." not in p.rsplit("/", 1)[-1])
        and "/api" not in p
    ):
        return 200, "text/html; charset=utf-8", HTML
    return 200, "application/json", b'{"status":"ok"}'

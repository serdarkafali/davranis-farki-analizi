"""Anlamsal olaylar (ADR-0013): bir koşuda uygulamanın GERÇEKTEN ne yaptığı, küme olarak.

Neden ayrı bir temsil? `cikarim.py` sistem çağrılarını sayar (kaç `read`, kaç `mprotect`). Bu sayılar aynı
ortamın iki tekrarı arasında bile çok oynar; A–B farkı bu gürültünün içinde kaybolur. Disarm (Lindorfer ve
ark., RAID 2011) bu yüzden yalnızca kalıcı eylemleri (yazılan dosya, başlatılan program, ağ hedefi) küme
olarak karşılaştırır ve rastgele adları genelleştirir. Burada da öyle:

  yaz:/data/data/<pkt>/files/yuk_a.bin   dosya oluşturma ya da yazma
  sil:... , tasi:... , klasor:...        kalıcı dosya işlemleri
  calistir:/system/bin/id                yeni program başlatma
  dns:ornek.com (sorgu ya da istek), baglan:1.2.3.4:443     ağ hedefleri (loopback ve sistem DNS'i hariç)
  api:SmsManager.sendTextMessage         izlenen hassas API

Ortam KONTROLÜ girişimleri (`kontrol_*`) bilerek alınmaz: kontrol A'da da B'de de yapılır; aradığımız,
kontrolden SONRA davranışın değişip değişmediğidir.
"""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

SURUM = 2  # kurallar değişirse artırılır; eski önbellek dosyaları yeniden hesaplanır
_CAGRI = re.compile(
    r"\b(openat|open|creat|unlinkat|unlink|renameat2?|rename|mkdirat|mkdir|rmdir|execve|connect)\((.*)$"
)
_METIN = re.compile(r'"((?:[^"\\]|\\.)*)"')
_INET4 = re.compile(r'sin_port=htons\((\d+)\).*?inet_addr\("([\d.]+)"\)')
_INET6 = re.compile(r'sin6_port=htons\((\d+)\).*?inet_pton\(AF_INET6, "([^"]+)"')
_YAZMA = ("O_WRONLY", "O_RDWR", "O_CREAT")
# Uygulamanın kararı olmayan yollar: çekirdek arayüzleri, ART derleme/profil çıktıları, sistem servisleri
_GURULTU = re.compile(
    r"^(/dev/|/proc/|/sys/|/data/misc/|/apex/|/system/|/vendor/|pipe:|socket:)"
    r"|/(code_cache|oat|app_webview|GPUCache)(/|$)|\.(prof|odex|vdex|oat|art)$|/primary\.prof"
)
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_HEX = re.compile(r"[0-9a-fA-F]{12,}")
_SAYI = re.compile(r"\d+")
_URL = re.compile(
    r"^\w+://(?:[^/@]*@)?([A-Za-z][^/:?#]*|\d[^/:?#]*[A-Za-z][^/:?#]*)"
)  # IP yazılı adresler hariç


def yol_genelle(yol: str, paket: str = "") -> str:
    """Rastgele ve koşuya özgü parçaları genelleştirir: aynı davranış iki koşuda aynı ada sahip olsun."""
    yol = re.sub(r"^/data/user(_de)?/\d+/", "/data/data/", yol)
    yol = re.sub(r"^/(storage/emulated/0|mnt/sdcard|sdcard)(/|$)", "/sdcard/", yol)
    if paket:
        yol = yol.replace(paket, "<pkt>")
    yol = _UUID.sub("<id>", yol)
    yol = _HEX.sub("<id>", yol)
    parcalar = []
    for p in yol.split("/"):
        govde = re.sub(r"[^0-9A-Za-z]", "", p)
        rakam = sum(c.isdigit() for c in govde)
        if len(govde) >= 16 and rakam >= 3 and "<" not in p:  # rastgele üretilmiş uzun ad
            p = "<id>"
        parcalar.append(_SAYI.sub("#", p))
    return "/".join(parcalar)


def strace_olaylari(satirlar, paket: str = "") -> set[str]:
    olay: set[str] = set()
    for satir in satirlar:
        m = _CAGRI.search(satir)
        if not m:
            continue
        ad, arg = m.groups()
        if ad == "connect":  # bağlantı denemesi de davranıştır (sonucu ne olursa olsun)
            ip = _INET4.search(arg) or _INET6.search(arg)
            if ip:
                port, adres = ip.groups()
                adres = adres.removeprefix("::ffff:")  # aynı IPv4 hedefinin IPv6 yazımı
                yerel = adres.startswith(("127.", "0.")) or adres in ("::1", "::", "10.0.2.2", "10.0.2.3")
                # 10.0.2.2: sahte ağ; hangi ada bağlanıldığı zaten dns: olarak tutuluyor. port 0: rota denemesi
                if not yerel and port not in ("0", "53"):
                    olay.add(f"baglan:{adres}:{port}")
            continue
        if "= -1 " in arg:  # başarısız dosya işlemi: kalıcı iz bırakmaz
            continue
        yollar = _METIN.findall(arg)
        if not yollar:
            continue
        if ad == "execve":
            olay.add("calistir:" + yol_genelle(yollar[0], paket))
            continue
        if ad in ("open", "openat") and not any(b in arg for b in _YAZMA):
            continue
        hedef = yollar[-1] if ad.startswith("rename") else yollar[0]
        if _GURULTU.search(hedef):
            continue
        tur = {"o": "yaz", "c": "yaz", "u": "sil", "m": "klasor"}.get(ad[0], "sil")
        if ad.startswith("rename"):
            tur = "tasi"
        olay.add(f"{tur}:{yol_genelle(hedef, paket)}")
    return olay


def frida_olaylari(satirlar) -> set[str]:
    olay: set[str] = set()
    for satir in satirlar:
        try:
            o = json.loads(satir)
        except json.JSONDecodeError:
            continue
        k, a, d = o.get("k"), o.get("a", ""), str(o.get("d", ""))
        if k == "api":
            olay.add(f"api:{a}")
        elif k == "ag" and a == "dns" and d:
            olay.add("dns:" + d.lower().rstrip("."))
        elif k == "ag" and a == "url":  # istek atılan sunucu da ulaşılmak istenen addır
            m = _URL.match(d)
            if m:
                olay.add("dns:" + m.group(1).lower().rstrip("."))
    return olay


def kosu_olaylari(dizin: Path, paket: str = "", onbellek: bool = True) -> set[str]:
    """Bir koşu klasörünün olay kümesi. Sonuç klasörde `anlamsal.json` olarak saklanır (strace okumak yavaştır)."""
    saklanan = dizin / "anlamsal.json"
    if onbellek and saklanan.exists():
        d = json.loads(saklanan.read_text(encoding="utf-8"))
        if d.get("surum") == SURUM:
            return set(d["olaylar"])
    olay: set[str] = set()
    st, fr = dizin / "strace.txt.gz", dizin / "frida.jsonl.gz"
    if st.exists():
        with gzip.open(st, "rt", encoding="utf-8", errors="replace") as f:
            olay |= strace_olaylari(f, paket)
    if fr.exists():
        with gzip.open(fr, "rt", encoding="utf-8", errors="replace") as f:
            olay |= frida_olaylari(f)
    if onbellek:
        saklanan.write_text(
            json.dumps({"surum": SURUM, "olaylar": sorted(olay)}, ensure_ascii=False), encoding="utf-8"
        )
    return olay


def kume_mesafesi(a: set[str], b: set[str]) -> float:
    """Jaccard mesafesi: 0 = aynı davranışlar, 1 = hiç ortak davranış yok."""
    birlesim = a | b
    return 0.0 if not birlesim else 1 - len(a & b) / len(birlesim)

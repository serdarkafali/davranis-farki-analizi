"""Ham kayıtlardan özellik çıkarımı (her koşu için ayrı; fark vektörü model aşamasında kurulur).

Üç kaynak, her biri ayrı grup (ablation için):
  sc_*   : strace -> sistem çağrısı sayıları, ardışık ikililer (bigram), hata kodları (ENOENT...)
  api_* / kontrol_* : Frida -> hassas API çağrıları ve ortam kontrolü girişimleri
  ag_*   : ağ -> Frida'nın UYGULAMA İÇİ ağ olayları (DNS, connect, URL, gönderilen bayt)
           + pcap (emülatör tarafı paket kaydı; arka plan gürültüsü model aşamasında ayıklanır)

Hocanın uyarısı (ağ vektörleri yanlış şeyleri alabilir) için önlem: ağ özelliklerinin ana kaynağı
Frida'nın uygulama süreci içindeki kancalarıdır -> trafik %100 o APK'ya aittir. pcap sadece
destekleyicidir ve sadece analiz zaman aralığıyla kesilir.

Zaman kesitleri: 60 sn ve tam süre (180/300) için ayrı sayımlar tutulur (süre deneyi için).
"""

from __future__ import annotations

import contextlib
import gzip
import json
import logging
import re
from collections import Counter
from pathlib import Path

log = logging.getLogger(__name__)

SATIR = re.compile(r"^(?:\[pid\s+)?(\d+)\]?\s+(\d\d):(\d\d):(\d\d)\.(\d+)\s+(.*)$")
CAGRI = re.compile(r"^([a-z0-9_]+)\(")
DEVAM = re.compile(r"^<\.\.\. ([a-z0-9_]+) resumed>")
HATA = re.compile(r"= -1 (E[A-Z]+)")
KESITLER = (60,)
BIGRAM_UST = 400


def strace_ozellik(yol: Path, sure: int) -> dict:
    sayim: Counter = Counter()
    hatalar: Counter = Counter()
    bigram: Counter = Counter()
    kesit: dict[int, Counter] = {k: Counter() for k in KESITLER if k < sure}
    son_cagri: dict[str, str] = {}
    t0 = None
    satir_sayisi = 0
    if not yol.exists():
        return {}
    with gzip.open(yol, "rt", encoding="utf-8", errors="replace") as f:
        for satir in f:
            m = SATIR.match(satir)
            if not m:
                continue
            pid, sa, dk, sn, mikro, govde = m.groups()
            t = int(sa) * 3600 + int(dk) * 60 + int(sn) + int(mikro[:6].ljust(6, "0")) / 1e6
            if t0 is None:
                t0 = t
            gecen = t - t0
            if gecen < 0:
                gecen += 86400  # gece yarısını geçerse
            if DEVAM.match(govde) or govde.startswith(("+++", "---")):
                continue
            c = CAGRI.match(govde)
            if not c:
                continue
            ad = c.group(1)
            satir_sayisi += 1
            sayim[ad] += 1
            for k, cnt in kesit.items():
                if gecen <= k:
                    cnt[ad] += 1
            h = HATA.search(govde)
            if h:
                hatalar[f"{ad}:{h.group(1)}"] += 1
            onceki = son_cagri.get(pid)
            if onceki:
                bigram[f"{onceki}>{ad}"] += 1
            son_cagri[pid] = ad
    return {
        "sc": dict(sayim),
        "sc_hata": dict(hatalar.most_common(150)),
        "sc_bi": dict(bigram.most_common(BIGRAM_UST)),
        "sc_toplam": satir_sayisi,
        "sc_kesit": {str(k): dict(v) for k, v in kesit.items()},
    }


def frida_ozellik(yol: Path, baslangic: float, sure: int) -> dict:
    api: Counter = Counter()
    kontrol: Counter = Counter()
    ag: dict = {"dns": set(), "conn": set(), "url_host": set()}
    ag_sayi: Counter = Counter()
    kesit: dict[int, Counter] = {k: Counter() for k in KESITLER if k < sure}
    if not yol.exists():
        return {}
    with gzip.open(yol, "rt", encoding="utf-8") as f:
        for satir in f:
            try:
                o = json.loads(satir)
            except json.JSONDecodeError:
                continue
            k, a, d = o.get("k"), o.get("a", ""), o.get("d", "")
            gecen = (o.get("z", 0) / 1000.0) - baslangic if baslangic else 0
            anahtar = None
            if k == "api":
                api[a] += 1
                anahtar = f"api_{a}"
            elif k == "kontrol":
                kontrol[a] += 1
                anahtar = f"kontrol_{a}"
            elif k == "ag":
                if a == "dns":
                    ag["dns"].add(d.lower())
                    ag_sayi["dns"] += 1
                elif a == "connect":
                    ag["conn"].add(d)
                    ag_sayi["connect"] += 1
                elif a == "url":
                    m = re.match(r"^\w+://([^/:]+)", d)
                    ag["url_host"].add(m.group(1).lower() if m else d)
                    ag_sayi["url"] += 1
                elif a == "gonderilen_bayt":
                    with contextlib.suppress(ValueError):
                        ag_sayi["bayt"] += int(d)
                    ag_sayi["gonderim"] += 1
                anahtar = f"ag_{a}"
            if anahtar:
                for kk, cnt in kesit.items():
                    if gecen <= kk:
                        cnt[anahtar] += 1
    return {
        "api": dict(api),
        "kontrol": dict(kontrol),
        "ag": {
            "dns_sayi": ag_sayi["dns"],
            "dns_tekil": len(ag["dns"]),
            "connect_sayi": ag_sayi["connect"],
            "connect_tekil": len(ag["conn"]),
            "url_sayi": ag_sayi["url"],
            "url_host_tekil": len(ag["url_host"]),
            "gonderim_sayi": ag_sayi["gonderim"],
            "gonderilen_bayt": ag_sayi["bayt"],
        },
        "ag_dns_listesi": sorted(ag["dns"])[:200],
        "frida_kesit": {str(k): dict(v) for k, v in kesit.items()},
    }


def pcap_ozellik(pcap: Path, baslangic: float, bitis: float) -> dict:
    """Emülatör pcap'inden analiz aralığına düşen paketler. Emülatörün iç IP'si 10.0.2.15'tir."""
    try:
        import dpkt
    except ImportError:
        return {}
    if not pcap.exists() or not baslangic:
        return {}
    paket = bayt = 0
    akislar: set = set()
    portlar: set = set()
    dns: set = set()
    try:
        with pcap.open("rb") as f:
            for ts, ham in dpkt.pcap.Reader(f):
                if ts < baslangic:
                    continue
                if ts > bitis:
                    break
                try:
                    eth = dpkt.ethernet.Ethernet(ham)
                    ip = eth.data
                    if not isinstance(ip, dpkt.ip.IP):
                        continue
                except Exception:  # noqa: S112  (bozuk paket: atla, sayma)
                    continue
                paket += 1
                bayt += len(ham)
                l4 = ip.data
                if isinstance(l4, (dpkt.tcp.TCP, dpkt.udp.UDP)):
                    akislar.add((ip.src, ip.dst, l4.sport, l4.dport, ip.p))
                    portlar.add(l4.dport)
                    if isinstance(l4, dpkt.udp.UDP) and l4.dport == 53:
                        try:
                            for q in dpkt.dns.DNS(l4.data).qd:
                                dns.add(q.name.lower())
                        except Exception:  # noqa: S110  (bozuk DNS paketi: yok say)
                            pass
    except (ValueError, dpkt.dpkt.NeedData):
        pass  # emülatör hâlâ yazıyorsa son paket yarım olabilir
    return {
        "pcap": {"paket": paket, "bayt": bayt, "akis": len(akislar), "hedef_port_tekil": len(portlar)},
        "pcap_dns_listesi": sorted(dns)[:200],
    }


def kosu_ozellik(ham_dizin: str) -> dict:
    d = Path(ham_dizin)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    sure = int(meta.get("sure", 180))
    ozl: dict = {"meta": {"pid_olu_sn": meta.get("pid_olu_sn", -1)}}
    ozl.update(strace_ozellik(d / "strace.txt.gz", sure))
    ozl.update(frida_ozellik(d / "frida.jsonl.gz", meta.get("baslangic", 0), sure))
    if meta.get("pcap"):
        ozl.update(pcap_ozellik(Path(meta["pcap"]), meta.get("baslangic", 0), meta.get("bitis", 0)))
    return ozl


def hepsini_cikar(yeniden: bool = False) -> int:
    """Özelliği henüz çıkarılmamış (ya da yeniden=True ise hepsi) koşular için özellik üretir."""
    from sqlalchemy import select

    from ..db.modeller import Kosu
    from ..db.oturum import oturum

    with oturum() as s:
        sorgu = select(Kosu).where(Kosu.durum != "basarisiz")
        if not yeniden:
            sorgu = sorgu.where(Kosu.ozellikler.is_(None))
        kosular = s.scalars(sorgu).all()
        n = 0
        for k in kosular:
            if not k.ham_dizin or not Path(k.ham_dizin).exists():
                continue  # bu koşu başka bilgisayarda; özelliği orada çıkarılır
            try:
                k.ozellikler = kosu_ozellik(k.ham_dizin)
                n += 1
            except Exception as e:
                log.warning("Özellik çıkarılamadı (%s %s): %s", k.sha256[:10], k.ortam, e)
            if n and n % 50 == 0:
                s.commit()
                log.info("%d koşu işlendi", n)
    return n

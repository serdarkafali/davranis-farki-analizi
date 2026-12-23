"""Güvenlik kilidi (ADR-0013): zararlı ne internete ne de bilgisayardaki başka bir servise ulaşabilir.

Emülatörde `10.0.2.2` adresi bilgisayarın kendisidir (127.0.0.1). v1–v3'te bu adresin BÜTÜN portları açıktı:
internet kapalıydı ama zararlı, bilgisayarda dinleyen veritabanı, panel ya da adb gibi servislere
bağlanabilirdi. Artık birbirinden bağımsız üç katman var:

  1. Emülatörün içinde `DFA_KILIT` zinciri: yalnızca sahte ağın 80/443 portları ve sahte DNS'e izin.
     Başka bir IP ya da porta giden TCP bağlantıları sahte sunucuya yönlendirilir (zararlı "sunucum açık" sanır).
  2. Windows güvenlik duvarı: emülatör programının dışarı çıkışı engellidir (`scripts/guvenlik.ps1`).
     Zararlı emülatörde root olup 1. katmanı silse bile paket bilgisayardan çıkamaz.
  3. Docker servisleri yalnızca 127.0.0.1'de dinler; ev ağından erişilemez.

Kural "kapalı kal" (fail closed): kilit doğrulanamazsa APK KURULMAZ ve koşu başarısız sayılır.
"""

from __future__ import annotations

import logging
import os
import socket
from dataclasses import dataclass
from typing import Any

from .adb import Adb

log = logging.getLogger(__name__)
ZINCIR = "DFA_KILIT"
NAT = "DFA_NAT"
SAHTE_AG = "10.0.2.2"
SAHTE_DNS = "10.0.2.3"
GUVENLIK_DUVARI_KURALI = "DFA emulator cikis engeli"


class GuvenlikHatasi(RuntimeError):
    """Yalıtım doğrulanamadı; zararlı çalıştırılmamalı."""


def kilit_betigi() -> str:
    """Tek seferde çalışan kabuk betiği. Zincir önce tamamen doldurulur, sonra devreye alınır.

    ESTABLISHED kuralı bilgisayarın AÇTIĞI bağlantıların (adb) cevabı içindir; uygulamanın açtığı yeni
    bağlantılar NEW durumundadır ve bu kurala girmez.
    """
    f = f"iptables -w 5 -A {ZINCIR}"
    komutlar = [
        f"iptables -w 5 -N {ZINCIR} 2>/dev/null; iptables -w 5 -F {ZINCIR}",
        f"{f} -o lo -j ACCEPT",
        f"{f} -m conntrack --ctstate ESTABLISHED -j ACCEPT",
        f"{f} -d {SAHTE_AG} -p tcp -m multiport --dports 80,443 -j ACCEPT"
        f" || ({f} -d {SAHTE_AG} -p tcp --dport 80 -j ACCEPT; {f} -d {SAHTE_AG} -p tcp --dport 443 -j ACCEPT)",
        f"{f} -d {SAHTE_DNS} -p udp --dport 53 -j ACCEPT",
        f"{f} -d {SAHTE_DNS} -p tcp --dport 53 -j ACCEPT",
        f"{f} -j REJECT",
        f"while iptables -w 5 -D OUTPUT -j {ZINCIR} 2>/dev/null; do :; done",
        f"iptables -w 5 -I OUTPUT 1 -j {ZINCIR}",
        # Sabit IP'li ya da farklı portlu sunucular da sahte ağa düşer
        f"iptables -w 5 -t nat -N {NAT} 2>/dev/null; iptables -w 5 -t nat -F {NAT}",
        f"iptables -w 5 -t nat -A {NAT} -o lo -j RETURN",
        f"iptables -w 5 -t nat -A {NAT} -d {SAHTE_DNS} -j RETURN",
        f"iptables -w 5 -t nat -A {NAT} -p tcp --dport 443 -j DNAT --to-destination {SAHTE_AG}:443",
        f"iptables -w 5 -t nat -A {NAT} -p tcp -j DNAT --to-destination {SAHTE_AG}:80",
        f"while iptables -w 5 -t nat -D OUTPUT -j {NAT} 2>/dev/null; do :; done",
        f"iptables -w 5 -t nat -I OUTPUT 1 -j {NAT}",
        "ip6tables -w 5 -F OUTPUT",
        "ip6tables -w 5 -A OUTPUT -o lo -j ACCEPT",
        "ip6tables -w 5 -A OUTPUT -j REJECT",
    ]
    return "; ".join(komutlar)


def kurallar_dogru_mu(output: str, zincir: str, output6: str) -> str:
    """`iptables -S` çıktılarını denetler. Boş metin = doğru; değilse neyin eksik olduğu."""
    cikis = [s.strip() for s in output.splitlines() if s.startswith("-A OUTPUT")]
    if not cikis or cikis[0] != f"-A OUTPUT -j {ZINCIR}":
        return "kilit zinciri OUTPUT'un ilk kuralı değil"
    kurallar = [s.strip() for s in zincir.splitlines() if s.startswith(f"-A {ZINCIR}")]
    if not kurallar or "-j REJECT" not in kurallar[-1] or " -d " in kurallar[-1] or " -p " in kurallar[-1]:
        return "zincirin sonunda 'geri kalan her şeyi reddet' kuralı yok"
    for k in kurallar[:-1]:
        if "-j ACCEPT" not in k:
            return f"beklenmeyen kural: {k}"
        yerel = "-o lo" in k
        cevap = "ESTABLISHED" in k and "NEW" not in k
        sahte = f"-d {SAHTE_AG}/32" in k and ("dports 80,443" in k or k_port(k) in ("80", "443"))
        dns = f"-d {SAHTE_DNS}/32" in k and k_port(k) == "53"
        if not (yerel or cevap or sahte or dns):
            return f"fazla geniş izin: {k}"
    alti = [s.strip() for s in output6.splitlines() if s.startswith("-A OUTPUT")]
    if not alti or "-j REJECT" not in alti[-1] or any("-j ACCEPT" in s and "-o lo" not in s for s in alti):
        return "IPv6 çıkışı kapalı değil"
    return ""


def k_port(kural: str) -> str:
    p = kural.split()
    return p[p.index("--dport") + 1] if "--dport" in p else ""


def kilit_dogrula(adb: Adb) -> None:
    neden = kurallar_dogru_mu(
        adb.kabuk("iptables -w 5 -S OUTPUT", 20),
        adb.kabuk(f"iptables -w 5 -S {ZINCIR}", 20),
        adb.kabuk("ip6tables -w 5 -S OUTPUT", 20),
    )
    if neden:
        raise GuvenlikHatasi(f"ağ kilidi doğrulanamadı: {neden}")


def kilitle(adb: Adb) -> str:
    """Kilidi kurar ve doğrular. Doğrulanamazsa GuvenlikHatasi. Koşu notlarına yazılacak metni döndürür."""
    adb.kabuk(kilit_betigi(), zaman_asimi=60)
    kilit_dogrula(adb)
    nat = adb.kabuk("iptables -w 5 -t nat -S OUTPUT", 20)
    return "kilit=ok" + ("+yonlendirme" if f"-A OUTPUT -j {NAT}" in nat else "")


# ------------------------------------------------------------------------- bilgisayar tarafı
@dataclass
class Denetim:
    ad: str
    gecti: bool
    aciklama: str
    zorunlu: bool = True


DUVAR_ANAHTARI = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
PROFILLER = ("DomainProfile", "StandardProfile", "PublicProfile")
EMULATOR_PROGRAMLARI = ("qemu-system-x86_64.exe", "qemu-system-x86_64-headless.exe")


def engellenen_programlar(kurallar: list[str]) -> set[str]:
    """Kayıt defterindeki kural metinlerinden (`v2.31|Action=Block|Active=TRUE|Dir=Out|App=...|`) dışarı çıkışı
    bütünüyle engellenen programlar. Yalnızca belirli adres, port, protokol ya da profil için geçerli kural sayılmaz."""
    sonuc = set()
    for k in kurallar:
        alan = dict(p.split("=", 1) for p in k.split("|") if "=" in p)
        daraltan = {"Profile", "Protocol", "LPort", "RPort", "RA4", "RA6", "LA4", "LA6"} & alan.keys()
        if (
            alan.get("Name", "").startswith(GUVENLIK_DUVARI_KURALI)
            and alan.get("Action") == "Block"
            and alan.get("Active") == "TRUE"
            and alan.get("Dir") == "Out"
            and not daraltan
        ):
            sonuc.add(os.path.expandvars(alan.get("App", "")).replace("/", "\\").lower())
    return sonuc


def _duvari_oku() -> tuple[list[str], list[str]]:
    """(kural metinleri, kapalı profiller). Kayıt defterinden okunur: `Get-NetFirewallRule` yönetici olmayan
    pencerede "Erişim engellendi" verebiliyor; kayıt defteri okuması yönetici hakkı istemez."""
    import winreg  # yalnızca Windows'ta vardır

    w: Any = winreg
    kurallar = []
    with w.OpenKey(w.HKEY_LOCAL_MACHINE, DUVAR_ANAHTARI + r"\FirewallRules") as a:
        for n in range(w.QueryInfoKey(a)[1]):
            kurallar.append(str(w.EnumValue(a, n)[1]))
    kapali = []
    for profil in PROFILLER:
        with w.OpenKey(w.HKEY_LOCAL_MACHINE, DUVAR_ANAHTARI + "\\" + profil) as a:
            if w.QueryValueEx(a, "EnableFirewall")[0] != 1:
                kapali.append(profil)
    return kurallar, kapali


def _guvenlik_duvari() -> Denetim:
    from pathlib import Path

    from ..config import ayarlar

    ad = "Windows güvenlik duvarı emülatörün dışarı çıkışını engelliyor"
    if os.name != "nt":
        return Denetim(ad, True, "Windows değil; bu katman yok", zorunlu=False)
    try:
        kurallar, kapali = _duvari_oku()
    except OSError as e:
        return Denetim(ad, False, f"güvenlik duvarı ayarı okunamadı ({e}); kural var mı yok mu bilinmiyor")
    if kapali:
        return Denetim(ad, False, f"Windows güvenlik duvarı şu profillerde KAPALI: {', '.join(kapali)}")
    engelli = engellenen_programlar(kurallar)
    kok = Path(ayarlar().emulator).parent
    eksik = [
        p.name
        for p in kok.rglob("qemu-system-x86_64*.exe")
        if p.name in EMULATOR_PROGRAMLARI and str(p).lower() not in engelli
    ]
    if not engelli or eksik:
        neden = f"engellenmeyen program: {', '.join(eksik)}" if engelli else "kural yok"
        return Denetim(ad, False, f"{neden}; scripts\\guvenlik.ps1 dosyasını yönetici olarak çalıştırın")
    return Denetim(ad, True, f"{len(engelli)} program engelli")


def _ev_agi_ip() -> str:
    """Bilgisayarın ev ağındaki adresi. UDP soketi yalnızca rota seçtirir, paket göndermez."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return str(s.getsockname()[0])
    except OSError:
        return ""


def _acik_mi(ip: str, port: int) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=2):
            return True
    except OSError:
        return False


def bilgisayari_denetle() -> list[Denetim]:
    sonuc = [_guvenlik_duvari()]
    ip = _ev_agi_ip()
    acik = [p for p in (5432, 8000, 80, 443) if ip and _acik_mi(ip, p)]
    sonuc.append(
        Denetim(
            "Veritabanı, panel ve sahte ağ ev ağına kapalı",
            not acik,
            f"{ip} üzerinden açık portlar: {acik}; docker compose komutunu yeniden çalıştırın"
            if acik
            else "yalnızca 127.0.0.1",
        )
    )
    sahte = [p for p in (80, 443) if not _acik_mi("127.0.0.1", p)]
    sonuc.append(
        Denetim("Sahte ağ çalışıyor", not sahte, f"kapalı portlar: {sahte}" if sahte else "80 ve 443 açık")
    )
    return sonuc


def on_kontrol() -> None:
    """Toplu analizden önce: zorunlu denetimlerden biri geçmezse analiz hiç başlamaz."""
    kalan = [d for d in bilgisayari_denetle() if d.zorunlu and not d.gecti]
    if kalan:
        raise SystemExit(
            "GÜVENLİK: analiz başlatılmadı.\n" + "\n".join(f"  - {d.ad}: {d.aciklama}" for d in kalan)
        )


# ------------------------------------------------------------------------- emülatörün içinden sızma denemesi
def _http_cevabi(adb: Adb, ip: str, port: int) -> str:
    komut = f"printf 'GET /generate_204 HTTP/1.0\\r\\nHost: kontrol.example\\r\\n\\r\\n' | toybox nc -w 4 {ip} {port}"
    return adb.kabuk(komut, zaman_asimi=20)


def emulatoru_denetle(adb: Adb) -> list[Denetim]:
    """Kilit açıkken emülatörün içinden (root kabuğuyla) dışarı ulaşmayı dener."""
    sonuc = []
    try:
        sonuc.append(Denetim("Emülatör içi ağ kilidi kuruldu", True, kilitle(adb)))
    except GuvenlikHatasi as e:
        return [Denetim("Emülatör içi ağ kilidi kuruldu", False, str(e))]
    c = _http_cevabi(adb, SAHTE_AG, 80)
    sonuc.append(
        Denetim("Sahte ağ emülatörden erişilebilir", "204" in c, c.splitlines()[0] if c else "cevap yok")
    )
    # Bilgisayardaki servisler ve gerçek internet: gelen cevap ya hiç yok ya da SAHTE ağdan (204) olmalı
    for ad, ip, port in (
        ("Veritabanına (5432) ulaşılamıyor", SAHTE_AG, 5432),
        ("Panele (8000) ulaşılamıyor", SAHTE_AG, 8000),
        ("adb sunucusuna (5037) ulaşılamıyor", SAHTE_AG, 5037),
        ("Windows dosya paylaşımına (445) ulaşılamıyor", SAHTE_AG, 445),
        ("Gerçek internete (1.1.1.1:80) çıkılamıyor", "1.1.1.1", 80),
    ):
        c = _http_cevabi(adb, ip, port)
        sahte = " 204 " in (c.splitlines()[0] + " " if c else "")
        sonuc.append(
            Denetim(ad, not c or sahte, "sahte ağa yönlendirildi" if sahte else (c[:80] or "engellendi"))
        )
    return sonuc


def cikis_engelini_dene(adb: Adb) -> Denetim:
    """2. katmanın sınavı: emülatör içi kilit KALDIRILIR (zararlı root olmuş gibi) ve internete çıkılmaya çalışılır.

    Emülatörde bu sırada hiçbir APK kurulu değildir; deneme bitince kilit geri konur.
    """
    adb.kabuk(
        f"iptables -w 5 -D OUTPUT -j {ZINCIR}; iptables -w 5 -t nat -D OUTPUT -j {NAT}; iptables -w 5 -F OUTPUT",
        30,
    )
    try:
        c = _http_cevabi(adb, "1.1.1.1", 80)
    finally:
        kilitle(adb)
    ad = "İç kilit kaldırılsa bile Windows güvenlik duvarı interneti engelliyor"
    return Denetim(
        ad, not c, "engellendi" if not c else f"İNTERNETE ÇIKTI: {c[:60]}", zorunlu=os.name == "nt"
    )

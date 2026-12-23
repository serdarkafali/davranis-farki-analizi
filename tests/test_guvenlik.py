"""Ağ kilidi denetimi: izin fazlaysa ya da kilit eksikse koşu başlamamalı."""

import pytest

from dfa.emulator import guvenlik as g

ZINCIR = """-N DFA_KILIT
-A DFA_KILIT -o lo -j ACCEPT
-A DFA_KILIT -m conntrack --ctstate ESTABLISHED -j ACCEPT
-A DFA_KILIT -d 10.0.2.2/32 -p tcp -m multiport --dports 80,443 -j ACCEPT
-A DFA_KILIT -d 10.0.2.3/32 -p udp -m udp --dport 53 -j ACCEPT
-A DFA_KILIT -d 10.0.2.3/32 -p tcp -m tcp --dport 53 -j ACCEPT
-A DFA_KILIT -j REJECT --reject-with icmp-port-unreachable"""
OUT = "-P OUTPUT ACCEPT\n-A OUTPUT -j DFA_KILIT\n-A OUTPUT -d 10.0.2.2/32 -j ACCEPT"
OUT6 = "-P OUTPUT ACCEPT\n-A OUTPUT -o lo -j ACCEPT\n-A OUTPUT -j REJECT --reject-with icmp6-port-unreachable"


def test_dogru_kilit_kabul_edilir():
    assert g.kurallar_dogru_mu(OUT, ZINCIR, OUT6) == ""


@pytest.mark.parametrize(
    ("out", "zincir", "out6"),
    [
        (
            "-P OUTPUT ACCEPT\n-A OUTPUT -d 10.0.2.2/32 -j ACCEPT\n-A OUTPUT -j DFA_KILIT",
            ZINCIR,
            OUT6,
        ),  # sıra yanlış
        ("", ZINCIR, OUT6),  # adb cevap vermedi
        (OUT, "\n".join(ZINCIR.splitlines()[:-1]), OUT6),  # REJECT yok
        (OUT, ZINCIR.replace(" -p tcp -m multiport --dports 80,443", ""), OUT6),  # v1-v3: bütün portlar açık
        (OUT, ZINCIR.replace("10.0.2.2/32", "0.0.0.0/0"), OUT6),
        (OUT, ZINCIR.replace("--ctstate ESTABLISHED", "--ctstate NEW,ESTABLISHED"), OUT6),
        (OUT, ZINCIR, "-P OUTPUT ACCEPT"),  # IPv6 açık
        (OUT, ZINCIR, OUT6.replace(" -o lo", "")),
    ],
)
def test_eksik_ya_da_genis_kilit_reddedilir(out, zincir, out6):
    assert g.kurallar_dogru_mu(out, zincir, out6)


def test_kilitle_dogrulanamazsa_hata():
    class SahteAdb:
        def kabuk(self, *a, **k):
            return ""

    with pytest.raises(g.GuvenlikHatasi):
        g.kilitle(SahteAdb())


def test_on_kontrol_zorunlu_denetimde_durur(monkeypatch):
    monkeypatch.setattr(g, "bilgisayari_denetle", lambda: [g.Denetim("x", False, "kapalı")])
    with pytest.raises(SystemExit):
        g.on_kontrol()
    monkeypatch.setattr(g, "bilgisayari_denetle", lambda: [g.Denetim("x", False, "bilgi", zorunlu=False)])
    g.on_kontrol()


KURAL = r"v2.31|Action=Block|Active=TRUE|Dir=Out|App=C:\Sdk\qemu-system-x86_64.exe|Name=DFA emulator cikis engeli - q|"


def test_duvar_kurali_kayit_defteri_metninden_okunur():
    assert g.engellenen_programlar([KURAL, "v2.31|Action=Allow|Dir=In|Name=Baska|"]) == {
        r"c:\sdk\qemu-system-x86_64.exe"
    }


@pytest.mark.parametrize(
    "bozuk",
    [
        KURAL.replace("Block", "Allow"),
        KURAL.replace("TRUE", "FALSE"),
        KURAL.replace("Dir=Out", "Dir=In"),
        KURAL.replace("|Dir=Out", "|Dir=Out|Protocol=6|RPort=80"),  # yalnızca bir portu kapatır
        KURAL.replace("|Dir=Out", "|Dir=Out|Profile=Public"),  # ev ağında geçersiz
        KURAL.replace("DFA emulator", "Baska"),
    ],
)
def test_etkisiz_ya_da_dar_kural_sayilmaz(bozuk):
    assert g.engellenen_programlar([bozuk]) == set()

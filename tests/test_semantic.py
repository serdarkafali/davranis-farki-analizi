import json

import numpy as np
import pandas as pd

from dfa.emulator.pozitif import YUK, degerlendir
from dfa.model import semantic as s
from dfa.ozellik import anlamsal as a


def test_yol_genelle():
    f = a.yol_genelle
    assert f("/data/user/0/x.y/files/a1.db", "x.y") == "/data/data/<pkt>/files/a#.db"
    assert f("/data/data/x.y/files/0a1b2c3d4e5f6a7b", "x.y") == f(
        "/data/data/x.y/files/ffffeeee11112222", "x.y"
    )
    assert f("/storage/emulated/0/DCIM/k.jpg") == "/sdcard/DCIM/k.jpg"


def test_strace_olaylari():
    o = a.strace_olaylari(
        [
            '1 10:00:00.1 openat(AT_FDCWD, "/data/user/0/x.y/files/k.bin", O_WRONLY|O_CREAT|O_TRUNC, 0600) = 5',
            '1 10:00:00.1 openat(AT_FDCWD, "/data/user/0/x.y/files/oku.bin", O_RDONLY) = 5',
            '1 10:00:00.1 openat(AT_FDCWD, "/data/user/0/x.y/files/yok", O_RDWR) = -1 ENOENT (No such file)',
            '1 10:00:00.1 openat(AT_FDCWD, "/proc/self/oom", O_RDWR) = 5',
            '1 10:00:00.1 execve("/system/bin/id", ["/system/bin/id"], 0x7 /* 1 var */) = 0',
            '1 10:00:00.1 renameat(AT_FDCWD, "/data/data/x.y/a", AT_FDCWD, "/data/data/x.y/b") = 0',
            "1 10:00:00.1 connect(9, {sa_family=AF_INET6, sin6_port=htons(3434), sin6_flowinfo=htonl(0), "
            'inet_pton(AF_INET6, "::ffff:9.8.7.6", &sin6_addr), sin6_scope_id=0}, 28) = -1 EINPROGRESS (x)',
            '1 10:00:00.1 connect(9, {sa_family=AF_INET, sin_port=htons(443), sin_addr=inet_addr("10.0.2.2")}, 16) = 0',
            '1 10:00:00.1 connect(9, {sa_family=AF_UNIX, sun_path="/dev/socket/dnsproxyd"}, 110) = 0',
        ],
        "x.y",
    )
    assert o == {
        "yaz:/data/data/<pkt>/files/k.bin",
        "calistir:/system/bin/id",
        "tasi:/data/data/<pkt>/b",
        "baglan:9.8.7.6:3434",
    }


def test_frida_olaylari():
    satir = [
        json.dumps(x)
        for x in (
            {"k": "api", "a": "Sms"},
            {"k": "kontrol", "a": "proc"},
            {"k": "ag", "a": "dns", "d": "K.com."},
        )
    ]
    satir += [
        json.dumps({"k": "ag", "a": "url", "d": u}) for u in ("https://C2.ru:81/x?y=1", "http://1.2.3.4/a")
    ]
    assert a.frida_olaylari([*satir, "bozuk"]) == {"api:Sms", "dns:k.com", "dns:c2.ru"}


def test_skor_kararli_farki_yakalar_gurultuyu_yakalamaz():
    ortak = {"a", "b", "c"}
    kacan = s.skorla([ortak, ortak], [ortak | {"x", "y"}, ortak | {"x", "y"}])
    assert kacan["E"] > 0.3 and kacan["yalniz_B"] == ["x", "y"] and kacan["yalniz_A"] == []
    gurultu = s.skorla([ortak, ortak | {"x"}], [ortak | {"x"}, ortak])
    assert gurultu["E"] < 0


def test_oran_testi_ve_arka_plan():
    rng = np.random.default_rng(0)
    t = pd.DataFrame(
        {
            "etiket": ["zararli"] * 100 + ["iyi"] * 100,
            "E": np.r_[np.full(15, 0.5), rng.uniform(-0.2, -0.01, 85), np.full(2, 0.2), np.full(98, -0.1)],
        }
    )
    r = s.oran_testi(t).set_index("esik")
    assert r.loc["E >= 0.1", "zararli"] == "15/100" and r.loc["E >= 0.1", "p_fisher"] < 0.01
    assert r["ana_test"].sum() == 1
    k = s.arka_plani_cikar([{"dns:g.com", "yaz:x"}, {"dns:g.com"}, {"dns:g.com", "dns:c2.ru"}])
    assert k == [{"yaz:x"}, set(), {"dns:c2.ru"}] or "dns:g.com" not in set().union(*k)


def test_tekrar_kumeleri_satir_sirasi():
    satirlar = []
    for i in range(12):
        for o in "AB":
            for t in (1, 0):
                n = 10 * i + (100 if o == "B" else 0) + t
                satirlar.append(
                    {"sha256": f"s{i:02}", "ortam": o, "tekrar": t, "ozellikler": {"sc": {"read": n}, "sc_toplam": n},
                     "etiket": "zararli" if i % 2 else "iyi", "aile": "x", "grup_id": str(i)}
                )  # fmt: skip
    meta, k = s.tekrar_kumeleri(pd.DataFrame(satirlar))
    assert list(meta.y) == [0, 1] * 6
    assert np.isclose(k["AA_tek"].iloc[3]["AA_tek__sc_read"], np.log1p(31) - np.log1p(30))
    assert np.isclose(k["D_tek"].iloc[3]["D_tek__sc_read"], np.log1p(130) - np.log1p(30))


def test_pozitif_kontrol_olcutleri():
    temel = {"yaz:/data/data/<pkt>/files/gunluk.txt", "dns:x"}
    yuk = temel | {YUK, "calistir:/system/bin/id", "yaz:a"}
    assert degerlendir("emulator", [temel] * 3, [yuk] * 3)["sonuc"] == "GEÇTİ"
    assert degerlendir("emulator", [yuk] * 3, [yuk] * 3)["sonuc"] == "KALDI"
    assert degerlendir("acik", [yuk] * 3, [yuk] * 3)["sonuc"] == "GEÇTİ"

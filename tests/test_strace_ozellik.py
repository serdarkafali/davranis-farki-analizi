"""strace kaydından özellik çıkarımı: çağrı sayıları, hata kodları, ardışık ikililer."""

from dfa.ozellik.cikarim import strace_ozellik

SATIRLAR = [
    '100 10:00:00.000100 openat(AT_FDCWD, "/a", O_RDONLY) = -1 ENOENT (No such file or directory)',
    '100 10:00:00.000200 openat(AT_FDCWD, "/b", O_RDONLY) = 3',
    '100 10:00:00.000300 read(3, "x", 1) = 1',
    "101 10:00:00.000400 connect(4, {sa_family=AF_INET}, 16) = -1 ECONNREFUSED (Connection refused)",
    "100 10:00:00.000500 <... read resumed> ) = 1",
    "100 10:00:00.000600 +++ exited with 0 +++",
    "bozuk satır",
]


def test_cagri_sayilari(strace_dosyasi):
    o = strace_ozellik(strace_dosyasi(SATIRLAR), sure=180)
    assert o["sc"] == {"openat": 2, "read": 1, "connect": 1}
    assert o["sc_toplam"] == 4


def test_hata_kodlari_cagri_adiyla_birlikte(strace_dosyasi):
    o = strace_ozellik(strace_dosyasi(SATIRLAR), sure=180)
    assert o["sc_hata"] == {"openat:ENOENT": 1, "connect:ECONNREFUSED": 1}


def test_ikililer_surec_basina_ayri_izlenir(strace_dosyasi):
    """101 numaralı sürecin connect çağrısı, 100'ün read'inden sonra gelse de onunla eşleşmez."""
    o = strace_ozellik(strace_dosyasi(SATIRLAR), sure=180)
    assert o["sc_bi"] == {"openat>openat": 1, "openat>read": 1}


def test_devam_ve_cikis_satirlari_sayilmaz(strace_dosyasi):
    o = strace_ozellik(strace_dosyasi(SATIRLAR), sure=180)
    assert "resumed" not in str(o["sc"]) and "exited" not in str(o["sc"])


def test_ilk_60_saniye_kesiti(strace_dosyasi):
    satirlar = [
        '100 10:00:00.000000 openat(AT_FDCWD, "/a", 0) = 3',
        '100 10:00:59.000000 openat(AT_FDCWD, "/b", 0) = 3',
        '100 10:01:30.000000 openat(AT_FDCWD, "/c", 0) = 3',
    ]
    o = strace_ozellik(strace_dosyasi(satirlar), sure=180)
    assert o["sc_kesit"]["60"] == {"openat": 2}
    assert o["sc"]["openat"] == 3


def test_gece_yarisi_gecen_kayit(strace_dosyasi):
    satirlar = [
        '100 23:59:59.000000 openat(AT_FDCWD, "/a", 0) = 3',
        '100 00:00:10.000000 openat(AT_FDCWD, "/b", 0) = 3',
    ]
    o = strace_ozellik(strace_dosyasi(satirlar), sure=180)
    assert o["sc_kesit"]["60"] == {"openat": 2}


def test_dosya_yoksa_bos_sozluk(tmp_path):
    assert strace_ozellik(tmp_path / "yok.gz", sure=180) == {}

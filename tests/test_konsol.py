from dfa.konsol import donmayan_kip, donmayi_kapat


def test_yalnizca_secim_modu_kapanir():
    assert donmayan_kip(0x01F7) == 0x01B7  # Ctrl+C (0x1) ve diğer bayraklar korunur
    assert donmayan_kip(0x0001) == 0x0081


def test_windows_disinda_etkisiz():
    assert donmayi_kapat() is False

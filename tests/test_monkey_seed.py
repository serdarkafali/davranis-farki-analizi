"""Monkey seed'i APK'nın SHA-256 değerinden türetilir (hocanın 2. maddesi)."""

from dfa.emulator.kosucu import monkey_seed

SHA_A = "ea832ffd966341b068065875ce11cd5f3021487475947322ec8cc93af6f6f4f9"
SHA_B = "0b1c2d3e4f5a69788796a5b4c3d2e1f00112233445566778899aabbccddeeff0"


def test_ayni_apk_ayni_seed_verir():
    assert monkey_seed(SHA_A) == monkey_seed(SHA_A)


def test_farkli_apk_farkli_seed_verir():
    assert monkey_seed(SHA_A) != monkey_seed(SHA_B)


def test_seed_ilk_sekiz_karakterden_turetilir():
    assert monkey_seed(SHA_A) == int("ea832ffd", 16) % (2**31 - 1)


def test_seed_monkey_icin_gecerli_aralikta():
    for sha in (SHA_A, SHA_B, "f" * 64, "0" * 64):
        assert 0 <= monkey_seed(sha) < 2**31 - 1

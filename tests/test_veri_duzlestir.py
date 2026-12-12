"""Özellik sözlüğünün model tablosuna düzleştirilmesi."""

from dfa.model.veri import _duzlestir, _grup


def test_sutun_gruplari():
    assert _grup("sc_openat") == "sc"
    assert _grup("sc_bi_openat>read") == "sc"
    assert _grup("ag_connect_sayi") == "ag"
    assert _grup("ag_pcap_paket") == "ag"
    assert _grup("api_Telephony_getImei") == "api"
    assert _grup("kontrol_proc_oku") == "api"


def test_bigram_sadece_sozlukte_varsa_alinir():
    o = {"sc_bi": {"openat>read": 5, "nadir>cift": 1}}
    v = _duzlestir(o, set(), None, bigramlar={"openat>read"})
    assert v["sc_bi_openat>read"] == 5
    assert "sc_bi_nadir>cift" not in v


def test_arka_plan_alan_adlari_on_plan_sayisina_girmez():
    o = {"ag_dns_listesi": ["google.com", "kotu.ru"], "pcap_dns_listesi": ["google.com"]}
    v = _duzlestir(o, arka_plan={"google.com"}, kesit=None, bigramlar=set())
    assert v["ag_frida_dns_onplan"] == 1
    assert v["ag_pcap_dns_onplan"] == 0


def test_uygulama_oldu_bayragi_cokmeyi_gosterir():
    """pid_olu_sn >= 0: uygulama o saniyede öldü (çöktü). -1: analiz boyunca yaşadı."""
    assert _duzlestir({"meta": {"pid_olu_sn": -1}}, set(), None, set())["uygulama_oldu"] == 0
    assert _duzlestir({"meta": {"pid_olu_sn": 0}}, set(), None, set())["uygulama_oldu"] == 1
    assert _duzlestir({"meta": {"pid_olu_sn": 4}}, set(), None, set())["uygulama_oldu"] == 1
    assert _duzlestir({"meta": {}}, set(), None, set())["uygulama_oldu"] == 0


def test_kontrol_toplami():
    v = _duzlestir({"kontrol": {"proc_oku": 3, "native_prop": 2}}, set(), None, set())
    assert v["kontrol_toplam"] == 5


def test_kesit_modunda_sadece_o_kesit_alinir():
    o = {
        "sc_kesit": {"60": {"openat": 2}},
        "frida_kesit": {"60": {"api_x": 1, "ag_dns": 3}},
        "sc": {"openat": 9},
    }
    v = _duzlestir(o, set(), "60", set())
    assert v == {"sc_openat": 2, "api_x": 1, "ag_dns": 3}

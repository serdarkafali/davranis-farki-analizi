"""Gerçekçilik katmanları ve sahte kullanıcı verisi testleri (emülatör gerekmez)."""

from __future__ import annotations

import pytest

from dfa.emulator.layers import ALL_LAYERS, parse_layers
from dfa.emulator.persona import (
    build_shell_script,
    generate_persona,
    install_persona_apps,
)
from dfa.emulator.realism import fingerprint_notes


class TestParseLayers:
    def test_empty_means_v1_behaviour(self):
        assert parse_layers(None) == frozenset()
        assert parse_layers("") == frozenset()
        assert parse_layers("  ") == frozenset()

    def test_legacy_flag_enables_everything(self):
        assert parse_layers(None, True) == frozenset(ALL_LAYERS)

    def test_explicit_list_wins_over_legacy_flag(self):
        assert parse_layers("sensor, CPU", True) == {"sensor", "cpu"}

    def test_all_keyword(self):
        assert parse_layers("hepsi") == frozenset(ALL_LAYERS)

    def test_typo_is_an_error_not_silently_ignored(self):
        with pytest.raises(ValueError, match="bilinmeyen"):
            parse_layers("sensor,kimlk")


class TestPersona:
    def test_is_deterministic(self):
        assert generate_persona(7) == generate_persona(7)
        assert generate_persona(7) != generate_persona(8)

    def test_sizes_and_fake_numbers(self):
        p = generate_persona()
        assert len(p.sms) == 36 and len(p.events) == 8
        assert all(m.number.startswith("+90555") for m in p.sms)  # gerçek operatör aralığı değil
        assert any(m.incoming for m in p.sms) and any(not m.incoming for m in p.sms)

    def test_sms_are_in_the_past(self):
        assert all(m.seconds_ago > 0 for m in generate_persona().sms)


class TestShellScript:
    def test_counts_of_inserts(self):
        p = generate_persona()
        s = build_shell_script(p, simdi_ms=1_700_000_000_000)
        assert s.startswith("#!/system/bin/sh")
        assert s.count("insert --uri content://sms") == len(p.sms)
        assert s.count("insert --uri content://com.android.calendar/events") == len(p.events)

    def test_does_not_touch_v1_contacts_calls_or_photos(self):
        """v1'in temiz_B snapshot'ı rehber, arama ve fotoğraf içerir; bu katman onlara dokunmamalı."""
        s = build_shell_script(generate_persona(), 1_700_000_000_000)
        for yasak in ("com.android.contacts", "call_log", "DCIM", "media/external"):
            assert yasak not in s

    def test_wipes_own_old_data_before_inserting(self):
        s = build_shell_script(generate_persona(), 1_700_000_000_000)
        ilk_ekleme = s.index("content insert")
        assert 0 <= s.index("content delete --uri content://sms") < ilk_ekleme
        assert 0 <= s.index("events?caller_is_syncadapter") < ilk_ekleme

    def test_calendar_id_is_read_from_the_device(self):
        s = build_shell_script(generate_persona(), 1_700_000_000_000)
        assert "calendar_id:i:$cal" in s and "calendar_id:i:1 " not in s

    def test_single_quote_is_escaped_for_the_shell(self):
        s = build_shell_script(generate_persona(), 1_700_000_000_000)
        assert "Ahmet'in" not in s  # kaçırılmamış tek tırnak kabuk argümanını bozardı


class _FakeAdb:
    def __init__(self, basarili: bool = True):
        self.kurulanlar: list[str] = []
        self._basarili = basarili

    def kur(self, apk):
        self.kurulanlar.append(apk.name)
        return self._basarili, "Success" if self._basarili else "INSTALL_FAILED"


class TestPersonaApps:
    def test_empty_or_missing_folder_is_reported(self, tmp_path):
        assert install_persona_apps(_FakeAdb(), tmp_path / "yok") == ["persona_uygulama=0/0"]  # type: ignore[arg-type]
        assert install_persona_apps(_FakeAdb(), tmp_path) == ["persona_uygulama=0/0"]  # type: ignore[arg-type]

    def test_installs_sorted_and_limits_count(self, tmp_path):
        for ad in ("b.apk", "a.apk", "c.apk"):
            (tmp_path / ad).write_bytes(b"x")
        adb = _FakeAdb()
        notlar = install_persona_apps(adb, tmp_path, en_cok=2)  # type: ignore[arg-type]
        assert adb.kurulanlar == ["a.apk", "b.apk"]
        assert notlar == ["persona_uygulama=2/2"]

    def test_failures_are_counted(self, tmp_path):
        (tmp_path / "a.apk").write_bytes(b"x")
        assert install_persona_apps(_FakeAdb(False), tmp_path) == ["persona_uygulama=0/1"]  # type: ignore[arg-type]


class TestFingerprintNotes:
    def test_agent_layers_match(self):
        n = fingerprint_notes(frozenset({"gpu", "cpu"}), True, None, "ab" * 32, ["gpu"], ["gpu"])
        assert "katmanlar=cpu+gpu" in n and "cpuinfo_maske=ok" in n and "ajan_katmanlari=gpu" in n

    def test_stale_bundle_is_visible_in_the_notes(self):
        n = fingerprint_notes(frozenset({"gpu"}), False, None, "ab" * 32, ["gpu"], None)
        assert any("paket-eski" in x for x in n)

    def test_mismatch_is_visible(self):
        n = fingerprint_notes(
            frozenset({"gpu", "kimlik"}), False, None, "ab" * 32, ["gpu", "kimlik"], ["gpu"]
        )
        assert any(x.startswith("ajan_katmanlari_uyumsuz") for x in n)

    def test_cpu_note_only_when_layer_is_on(self):
        n = fingerprint_notes(frozenset({"gpu"}), False, None, "ab" * 32, ["gpu"], ["gpu"])
        assert not any(x.startswith("cpuinfo_maske") for x in n)


def test_yok_eski_bayragi_ezer():
    from dfa.emulator.layers import parse_layers

    assert parse_layers("yok", eski_bayrak=True) == frozenset()
    assert parse_layers("", eski_bayrak=True)  # boş = eski bayrak geçerli

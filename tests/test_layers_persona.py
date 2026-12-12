"""Gerçekçilik katmanları ve sahte kullanıcı verisi testleri (emülatör gerekmez)."""

from __future__ import annotations

import pytest

from dfa.emulator.layers import ALL_LAYERS, parse_layers
from dfa.emulator.persona import (
    build_shell_script,
    generate_persona,
    install_persona_apps,
    make_photos,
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
        assert len(p.contacts) == 24 and len({c.number for c in p.contacts}) == 24
        assert all(c.number.startswith("+90555") for c in p.contacts)  # gerçek operatör aralığı değil
        assert p.calls and p.sms and p.events and p.photo_count > 0
        assert {c.call_type for c in p.calls} <= {1, 2, 3}

    def test_calls_and_sms_refer_to_known_contacts(self):
        p = generate_persona()
        numbers = {c.number for c in p.contacts}
        assert {c.number for c in p.calls} <= numbers
        assert {m.number for m in p.sms} <= numbers

    def test_shell_script_counts_and_quoting(self):
        p = generate_persona()
        s = build_shell_script(p, simdi_ms=1_700_000_000_000)
        assert s.startswith("#!/system/bin/sh")
        assert s.count("insert --uri content://com.android.contacts/raw_contacts") == len(p.contacts)
        assert s.count("vnd.android.cursor.item/phone_v2") == len(p.contacts)
        assert s.count("insert --uri content://call_log/calls") == len(p.calls)
        assert s.count("content insert --uri content://sms") == len(p.sms)
        assert s.count("insert --uri content://com.android.calendar/events") == len(p.events)

    def test_single_quote_is_escaped_for_the_shell(self):
        # "Ahmet'in doğum günü" gibi başlıklar tek tırnaklı kabuk argümanını bozmamalı
        s = build_shell_script(generate_persona(), 1_700_000_000_000)
        assert "Ahmet'\\''in doğum günü" in s or "Ahmet'in" not in s

    def test_timestamps_are_in_the_past_for_calls_and_sms(self):
        simdi = 1_700_000_000_000
        p = generate_persona()
        assert all(c.seconds_ago > 0 for c in p.calls)
        assert all(m.seconds_ago > 0 for m in p.sms)
        s = build_shell_script(p, simdi)
        assert f"date:l:{simdi}" not in s

    def test_photos_are_valid_jpegs_and_reproducible(self, tmp_path):
        a = make_photos(tmp_path / "a", 2)
        b = make_photos(tmp_path / "b", 2)
        assert [f.name for f in a] == [f.name for f in b]
        assert a[0].read_bytes()[:2] == b"\xff\xd8"  # JPEG başlığı
        assert a[0].read_bytes() == b[0].read_bytes()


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


class TestIdempotentScript:
    def test_wipes_old_data_before_inserting(self):
        s = build_shell_script(generate_persona(), 1_700_000_000_000)
        ilk_ekleme = s.index("content insert")
        for silme in (
            "raw_contacts?caller_is_syncadapter",
            "content delete --uri content://call_log/calls",
            "content delete --uri content://sms",
            "rm -f /sdcard/DCIM/Camera/*",
        ):
            assert 0 <= s.index(silme) < ilk_ekleme

    def test_contact_ids_are_read_from_the_device_not_assumed(self):
        s = build_shell_script(generate_persona(), 1_700_000_000_000)
        assert "raw_contact_id:i:$rid" in s and "raw_contact_id:i:1 " not in s
        assert "calendar_id:i:$cal" in s


def test_photo_names_do_not_depend_on_cache(tmp_path):
    """Hata: önbellekte dosya varken adlar kayıyordu; cihaza ikinci sette farklı adlı 12 dosya daha gidiyordu."""
    ilk = make_photos(tmp_path, 4)
    ikinci = make_photos(tmp_path, 4)  # aynı klasör -> hepsi önbellekten
    assert [f.name for f in ilk] == [f.name for f in ikinci]
    assert len({f.name for f in ilk}) == 4
    assert len(list(tmp_path.glob("*.jpg"))) == 4

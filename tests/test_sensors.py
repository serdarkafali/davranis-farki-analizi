"""Gerçekçi sensör senaryosu testleri (emülatör gerekmez)."""

import math
import socket
import threading
from pathlib import Path

import pytest

from dfa.emulator.sensors import (
    EARTH_M_PER_DEG,
    GRAVITY,
    EmulatorConsole,
    SensorDriver,
    console_commands,
    fake_cpuinfo,
    generate_scenario,
    seed_from_sha256,
)

SHA = "ea832ffd" + "0" * 56


def test_seed_matches_monkey_rule():
    assert seed_from_sha256(SHA) == int("ea832ffd", 16) % (2**31 - 1)


def test_scenario_is_deterministic_and_seed_dependent():
    a = generate_scenario(1)
    assert a == generate_scenario(1)
    assert a != generate_scenario(2)
    assert len(a) == 180 * 5 + 1 and a[0].t == 0 and a[-1].t == 180


def test_location_is_not_constant_and_moves_at_human_speed():
    f = generate_scenario(7)
    assert len({(x.lat, x.lon) for x in f}) > 100  # sabit konum yok
    for a, b in zip(f[::5], f[5::5], strict=False):  # 1 sn aralıklı noktalar
        dy = (b.lat - a.lat) * EARTH_M_PER_DEG
        dx = (b.lon - a.lon) * EARTH_M_PER_DEG * math.cos(math.radians(a.lat))
        assert math.hypot(dx, dy) < 15  # GPS gürültüsü dahil, koşandan hızlı değil
    assert 40.5 < f[0].lat < 41.6 and 28.4 < f[0].lon < 29.5  # İstanbul çevresi


def test_accelerometer_magnitude_is_near_gravity_and_vibrates_when_walking():
    f = generate_scenario(3)
    norm = [math.sqrt(sum(v * v for v in x.accel)) for x in f]
    still = [n for n, x in zip(norm, f, strict=True) if not x.walking]
    walk = [n for n, x in zip(norm, f, strict=True) if x.walking]
    assert all(5.0 < n < 15.0 for n in norm)  # yürürken adım ivmesi yer çekiminin ±%50'si kadar salınır
    if still:
        assert abs(sum(still) / len(still) - GRAVITY) < 0.3
    if walk:
        mean = sum(walk) / len(walk)
        assert max(walk) - min(walk) > 2.0 and abs(mean - GRAVITY) < 1.0


def test_battery_is_non_increasing_and_other_values_in_range():
    f = generate_scenario(5)
    seviye = [x.battery_level for x in f]
    assert seviye == sorted(seviye, reverse=True) and seviye[0] <= 73 and seviye[0] - seviye[-1] <= 1
    assert all(5 <= x.light <= 900 for x in f)
    assert all(30 < math.sqrt(sum(v * v for v in x.mag)) < 70 for x in f)


def test_console_commands_contain_gps_only_when_requested():
    fr = generate_scenario(1)[0]
    assert any(k.startswith("geo fix") for k in console_commands(fr, True))
    assert not any(k.startswith("geo fix") for k in console_commands(fr, False))
    assert any(k.startswith("sensor set acceleration ") for k in console_commands(fr, False))


def test_fake_cpuinfo_looks_like_arm_phone_not_x86():
    t = fake_cpuinfo()
    assert t.count("processor") == 8 and "Exynos" in t
    assert "Intel" not in t and "GenuineIntel" not in t and "AuthenticAMD" not in t and "x86" not in t


class _FakeConsole:
    def __init__(self):
        self.commands: list[str] = []
        self.closed = False

    def connect(self):
        pass

    def send(self, c):
        self.commands.append(c)
        return "OK"

    def close(self):
        self.closed = True


def test_driver_sends_all_frames_with_gps_once_per_second_and_battery_changes():
    frames = generate_scenario(11, duration_s=10, hz=5)
    konsol, pil = _FakeConsole(), []
    sanal = {"t": 0.0}
    surucu = SensorDriver(
        konsol,  # type: ignore[arg-type]
        frames,
        set_battery=pil.append,
        clock=lambda: sanal["t"],
        sleep=lambda s: sanal.__setitem__("t", sanal["t"] + s),
    )
    surucu.run()
    gps = [c for c in konsol.commands if c.startswith("geo fix")]
    assert len(gps) == 11  # t = 0..10 saniye, saniyede bir
    assert surucu.sent == len(konsol.commands) == len(frames) * 4 + len(gps)
    assert pil == [frames[0].battery_level] and konsol.closed and surucu.error is None


def test_driver_stop_ends_early():
    frames = generate_scenario(1, duration_s=60)
    konsol = _FakeConsole()
    surucu = SensorDriver(konsol, frames, clock=lambda: 0.0, sleep=lambda s: None)  # type: ignore[arg-type]
    surucu.stop()
    surucu.run()
    assert konsol.commands == [] and konsol.closed


def test_driver_records_error_instead_of_raising():
    class Bozuk(_FakeConsole):
        def connect(self):
            raise ConnectionRefusedError("kapalı")

    surucu = SensorDriver(Bozuk(), generate_scenario(1, 5), sleep=lambda s: None)  # type: ignore[arg-type]
    surucu.run()
    assert surucu.error and "ConnectionRefusedError" in surucu.error


def test_console_authenticates_and_sends_over_real_socket(tmp_path: Path):
    """Sahte bir TCP sunucusuyla gerçek soket üzerinden: karşılama → auth → komut → OK."""
    alinan: list[str] = []
    sunucu = socket.socket()
    sunucu.bind(("127.0.0.1", 0))
    sunucu.listen(1)
    port = sunucu.getsockname()[1]

    def sun():
        c, _ = sunucu.accept()
        c.sendall(b"Android Console: Authentication required\r\nOK\r\n")
        tampon = b""
        while True:
            parca = c.recv(1024)
            if not parca:
                break
            tampon += parca
            while b"\n" in tampon:
                satir, tampon = tampon.split(b"\n", 1)
                alinan.append(satir.decode())
                c.sendall(b"OK\r\n")
        c.close()

    th = threading.Thread(target=sun, daemon=True)
    th.start()
    token = tmp_path / "token"
    token.write_text("abc123\n")
    k = EmulatorConsole(port, token_path=token)
    k.connect()
    k.send("sensor set light 100")
    k.close()
    th.join(timeout=3)
    sunucu.close()
    assert alinan[:2] == ["auth abc123", "sensor set light 100"]


def test_console_raises_on_ko():
    sunucu = socket.socket()
    sunucu.bind(("127.0.0.1", 0))
    sunucu.listen(1)
    port = sunucu.getsockname()[1]

    def sun():
        c, _ = sunucu.accept()
        c.sendall(b"OK\r\n")
        c.recv(100)
        c.sendall(b"KO: unknown command\r\n")
        c.close()

    threading.Thread(target=sun, daemon=True).start()
    k = EmulatorConsole(port, token_path=Path("/yok/token"))
    k.connect()
    with pytest.raises(OSError, match="reddetti"):
        k.send("foo")
    sunucu.close()


def test_driver_reconnects_after_connection_reset_and_keeps_going():
    class Kopan(_FakeConsole):
        def __init__(self):
            super().__init__()
            self.connects = 0
            self.once = True

        def connect(self):
            self.connects += 1

        def send(self, c):
            if self.once and len(self.commands) == 3:
                self.once = False
                raise ConnectionResetError("koptu")
            return super().send(c)

    frames = generate_scenario(5, duration_s=4, hz=5)
    konsol = Kopan()
    surucu = SensorDriver(konsol, frames, clock=lambda: 0.0, sleep=lambda s: None)  # type: ignore[arg-type]
    surucu.run()
    assert surucu.error is None and surucu.skipped == 0 and surucu.reconnects == 1
    assert konsol.connects == 2  # ilk bağlantı + yeniden bağlanma
    assert surucu.sent == len(konsol.commands) and surucu.sent > len(frames) * 4


def test_driver_skips_a_dead_command_but_gives_up_after_many_in_a_row():
    class Olu(_FakeConsole):
        def send(self, c):
            raise TimeoutError("zaman aşımı")

    surucu = SensorDriver(Olu(), generate_scenario(5, duration_s=30), clock=lambda: 0.0, sleep=lambda s: None)  # type: ignore[arg-type]
    surucu.run()
    assert surucu.sent == 0 and surucu.skipped == SensorDriver.MAKS_ATLAMA
    assert surucu.error and "art arda" in surucu.error

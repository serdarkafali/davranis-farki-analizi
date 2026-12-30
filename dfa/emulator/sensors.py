"""Ortam B için gerçekçi sensör ve cihaz bilgisi senaryosu (v2).

Neden? Literatürde emülatörü ele veren en yaygın ipucu sabit konum ve hareketsiz sensörlerdir:
gerçek bir telefon cebinde yürürken GPS noktası değişir, ivmeölçer titrer, pil azalır. Dersin hocası da
sensörlerin gerçekçi olmasını istedi. v1'deki B ortamında konum ve sensörler sabitti.

Bu modül iki iş yapar:

1. `generate_scenario`: bir APK'nın SHA-256'sından türetilen tohumla **tekrarlanabilir** bir hareket
   senaryosu üretir (konum rotası, ivmeölçer, jiroskop, manyetik alan, ışık, pil). Aynı APK her
   zaman aynı senaryoyu görür; farklı APK'lar farklı rotalar görür.
2. `SensorDriver`: bu senaryoyu gerçek zamanlı olarak emülatör konsoluna (`geo fix`, `sensor set`)
   gönderir. Konsol bağlantısı tek bir TCP soketidir; her güncellemede `adb` süreci açmaktan çok
   daha hafiftir.

Yalnızca B ortamında çalışır; A ortamı olduğu gibi kalır (incelenen fark budur).
"""

from __future__ import annotations

import logging
import math
import random
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

GRAVITY = 9.80665  # m/s²
EARTH_M_PER_DEG = 111_320.0  # 1 derece enlem ≈ 111,32 km
ISTANBUL = (41.015, 28.979)  # (enlem, boylam): cihaz saat dilimi ve operatör (Turkcell) ile tutarlı
SCENARIO_VERSION = "v2.0"


@dataclass(frozen=True)
class SensorFrame:
    """Senaryonun bir anı (t saniye)."""

    t: float
    lat: float
    lon: float
    alt: float
    accel: tuple[float, float, float]  # m/s², cihaz ekseninde
    gyro: tuple[float, float, float]  # rad/s
    mag: tuple[float, float, float]  # µT
    light: float  # lux
    battery_level: int  # yüzde
    walking: bool


def seed_from_sha256(sha256: str) -> int:
    """SHA-256'dan 31 bitlik tohum (Monkey tohumuyla aynı kural: ilk 8 hane)."""
    return int(sha256[:8], 16) % (2**31 - 1)


def generate_scenario(
    seed: int, duration_s: int = 180, hz: float = 5.0, start_battery: int = 73
) -> list[SensorFrame]:
    """Deterministik bir "cepte yürüyen kullanıcı" senaryosu üretir.

    Model: kullanıcı dururken (ivmeölçer ≈ yer çekimi + küçük gürültü) ve yürürken (≈1,8 adım/sn,
    dikey ivmede ±2-3 m/s² salınım) dönüşümlü hareket eder. Yürüyüş hızı 1,0-1,6 m/s, yön
    yavaşça değişir. GPS noktasına ±3 m gürültü eklenir. Işık yavaş rastgele yürüyüşle değişir.
    Pil, 6-10 dakikada %1 hızıyla azalır (3 dakikada çoğunlukla 0-1 puan).
    """
    rnd = random.Random(seed)  # noqa: S311  (tekrarlanabilir senaryo; güvenlik amaçlı değil)
    lat = ISTANBUL[0] + rnd.uniform(-0.05, 0.05)
    lon = ISTANBUL[1] + rnd.uniform(-0.05, 0.05)
    alt = rnd.uniform(20.0, 80.0)
    heading = rnd.uniform(0, 2 * math.pi)
    tilt = [rnd.uniform(-0.3, 0.3), rnd.uniform(0.2, 0.9)]  # cihazın eğimi (rad)
    light = rnd.uniform(40, 400)
    walking = rnd.random() < 0.6
    phase_left = rnd.uniform(8, 30)
    speed = rnd.uniform(1.0, 1.6)
    drain_every = rnd.uniform(360, 600)  # saniye / %1
    frames: list[SensorFrame] = []
    dt = 1.0 / hz
    steps = int(duration_s * hz) + 1
    for i in range(steps):
        t = i * dt
        phase_left -= dt
        if phase_left <= 0:
            walking = not walking
            phase_left = rnd.uniform(8, 30)
            speed = rnd.uniform(1.0, 1.6)
        # konum: yürürken ilerle, yön yavaşça sapar
        if walking:
            heading += rnd.gauss(0, 0.03)
            lat += speed * dt * math.cos(heading) / EARTH_M_PER_DEG
            lon += speed * dt * math.sin(heading) / (EARTH_M_PER_DEG * math.cos(math.radians(lat)))
        jitter = 3.0 / EARTH_M_PER_DEG
        lat_obs = lat + rnd.gauss(0, jitter / 2)
        lon_obs = lon + rnd.gauss(0, jitter / 2)
        alt_obs = alt + rnd.gauss(0, 1.5)
        # eğim yavaşça değişir
        tilt[0] += rnd.gauss(0, 0.004)
        tilt[1] += rnd.gauss(0, 0.004)
        gx = GRAVITY * math.sin(tilt[0])
        gy = GRAVITY * math.cos(tilt[0]) * math.cos(tilt[1])
        gz = GRAVITY * math.cos(tilt[0]) * math.sin(tilt[1])
        if walking:
            step = math.sin(2 * math.pi * 1.8 * t)
            ax = gx + 0.8 * math.sin(2 * math.pi * 0.9 * t) + rnd.gauss(0, 0.15)
            ay = gy + 2.5 * step + rnd.gauss(0, 0.25)
            az = gz + 1.2 * math.sin(2 * math.pi * 1.8 * t + 1.0) + rnd.gauss(0, 0.2)
            gyro = (rnd.gauss(0, 0.5), rnd.gauss(0, 0.4), rnd.gauss(0, 0.3))
        else:
            ax, ay, az = gx + rnd.gauss(0, 0.04), gy + rnd.gauss(0, 0.04), gz + rnd.gauss(0, 0.04)
            gyro = (rnd.gauss(0, 0.02), rnd.gauss(0, 0.02), rnd.gauss(0, 0.02))
        # manyetik alan: toplam ≈ 44 µT (İstanbul), yön cihazın yönüyle döner
        mag = (
            44.0 * math.cos(heading) * 0.5 + rnd.gauss(0, 0.6),
            44.0 * math.sin(heading) * 0.5 + rnd.gauss(0, 0.6),
            -38.0 + rnd.gauss(0, 0.6),
        )
        light = min(900.0, max(5.0, light + rnd.gauss(0, 6.0)))
        battery = max(1, start_battery - int(t // drain_every))
        frames.append(
            SensorFrame(
                t=round(t, 3),
                lat=lat_obs,
                lon=lon_obs,
                alt=alt_obs,
                accel=(ax, ay, az),
                gyro=gyro,
                mag=mag,
                light=light,
                battery_level=battery,
                walking=walking,
            )
        )
    return frames


class EmulatorConsole:
    """Emülatör konsoluna (127.0.0.1:<port>) bağlanıp komut gönderen küçük TCP istemcisi.

    Konsol, kullanıcının ev klasöründeki `.emulator_console_auth_token` dosyasındaki anahtarla
    doğrulama ister. Bağlantı kurulamazsa ya da komut reddedilirse `OSError` fırlatılır.
    """

    def __init__(self, port: int, token_path: Path | None = None, host: str = "127.0.0.1") -> None:
        self.port = port
        self.host = host
        self.token_path = token_path or Path.home() / ".emulator_console_auth_token"
        self._sock: socket.socket | None = None

    def _read_until_ok(self, timeout: float = 15.0) -> str:
        assert self._sock is not None
        self._sock.settimeout(timeout)
        veri = b""
        while not (veri.rstrip().endswith(b"OK") or b"KO" in veri):
            parca = self._sock.recv(4096)
            if not parca:
                break
            veri += parca
        metin = veri.decode("utf-8", errors="replace")
        if "KO" in metin:
            raise OSError(f"emülatör konsolu komutu reddetti: {metin.strip()[-120:]}")
        return metin

    def connect(self) -> None:
        self._sock = socket.create_connection((self.host, self.port), timeout=5)
        self._read_until_ok()  # karşılama ("Android Console: ... OK")
        if self.token_path.exists():
            self.send(f"auth {self.token_path.read_text().strip()}")

    def send(self, command: str) -> str:
        if self._sock is None:
            self.connect()
        assert self._sock is not None
        self._sock.sendall((command + "\n").encode())
        return self._read_until_ok()

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.sendall(b"quit\n")
            except OSError:
                log.debug("konsol kapatılırken hata", exc_info=True)
            self._sock.close()
            self._sock = None


def console_commands(f: SensorFrame, send_gps: bool) -> list[str]:
    """Bir senaryo anı için emülatör konsolu komutları (GPS yalnızca `send_gps` ise)."""
    komutlar = [
        f"sensor set acceleration {f.accel[0]:.3f}:{f.accel[1]:.3f}:{f.accel[2]:.3f}",
        f"sensor set gyroscope {f.gyro[0]:.4f}:{f.gyro[1]:.4f}:{f.gyro[2]:.4f}",
        f"sensor set magnetic-field {f.mag[0]:.2f}:{f.mag[1]:.2f}:{f.mag[2]:.2f}",
        f"sensor set light {f.light:.1f}",
    ]
    if send_gps:
        komutlar.append(f"geo fix {f.lon:.6f} {f.lat:.6f} {f.alt:.1f}")
    return komutlar


class SensorDriver(threading.Thread):
    """Senaryoyu gerçek zamanlı olarak emülatöre uygular (arka plan iş parçacığı).

    `stop()` çağrılınca ya da senaryo bitince durur. Konsol bağlantısı koparsa (emülatör yoğunken
    `ConnectionResetError`/zaman aşımı olur) bağlantı yeniden kurulur ve komut tekrar denenir; bir komut
    üç denemede de gitmezse atlanır. Art arda `MAKS_ATLAMA` komut atlanırsa senaryo bırakılır ve `error`
    alanına yazılır. Koşu hiçbir durumda çökmez; olanlar `sent`, `skipped`, `reconnects`, `error` ile notlara işlenir.
    `clock`/`sleep` test için değiştirilebilir.
    """

    MAKS_ATLAMA = 20
    DENEME = 3

    def __init__(
        self,
        console: EmulatorConsole,
        frames: list[SensorFrame],
        set_battery: Callable[[int], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        gps_every_s: float = 1.0,
    ) -> None:
        super().__init__(daemon=True, name="sensor-driver")
        self.console = console
        self.frames = frames
        self.set_battery = set_battery
        self.clock = clock
        self.sleep = sleep
        self.gps_every_s = gps_every_s
        self.sent = 0
        self.skipped = 0  # üç denemede de gitmeyen komutlar
        self.reconnects = 0  # konsol bağlantısının yeniden kurulma sayısı
        self.error: str | None = None
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def _ilk_baglanti(self) -> None:
        for i in range(self.DENEME):
            try:
                self.console.connect()
            except OSError:
                if i == self.DENEME - 1:
                    raise
                self.sleep(0.5)
            else:
                return

    def _gonder(self, komut: str) -> bool:
        """Komutu gönderir; bağlantı koparsa yeniden bağlanıp en çok `DENEME` kez dener. Gitti mi? döndürür."""
        for _ in range(self.DENEME):
            try:
                self.console.send(komut)
            except OSError as e:
                log.debug("sensör komutu başarısız (%s); yeniden bağlanılıyor", e)
                self.reconnects += 1
                self.console.close()
                self.sleep(0.5)
                try:
                    self.console.connect()
                except OSError:
                    log.debug("yeniden bağlanma başarısız", exc_info=True)
            else:
                self.sent += 1
                return True
        return False

    def run(self) -> None:
        try:
            self._ilk_baglanti()
            ardisik_atlama = 0
            t0 = self.clock()
            last_gps = -math.inf
            last_battery = None
            for f in self.frames:
                if self._stop_event.is_set():
                    break
                bekle = f.t - (self.clock() - t0)
                if bekle > 0:
                    self.sleep(bekle)
                send_gps = f.t - last_gps >= self.gps_every_s
                for k in console_commands(f, send_gps):
                    if self._gonder(k):
                        ardisik_atlama = 0
                    else:
                        self.skipped += 1
                        ardisik_atlama += 1
                        if ardisik_atlama >= self.MAKS_ATLAMA:
                            raise ConnectionError(f"{ardisik_atlama} komut art arda gitmedi")
                if send_gps:
                    last_gps = f.t
                if self.set_battery and f.battery_level != last_battery:
                    self.set_battery(f.battery_level)
                    last_battery = f.battery_level
        except OSError as e:
            self.error = f"{type(e).__name__}: {e}"[:200]
            log.warning("Sensör senaryosu durdu: %s", self.error)
        finally:
            self.console.close()


# ----------------------------------------------------------------------- CPU bilgisi
def fake_cpuinfo(cores: int = 8) -> str:
    """Samsung Exynos 2100 (Galaxy S21) görünümlü `/proc/cpuinfo` metni.

    Emülatör x86_64 olduğu için `/proc/cpuinfo` normalde Intel/AMD satırları gösterir; bu, emülatör
    tespitinde sık kullanılan bir ipucudur. B ortamında dosya bu metinle örtülür (bind mount).
    """
    parcalar = []
    for i in range(cores):
        parcalar.append(
            f"processor\t: {i}\n"
            "BogoMIPS\t: 52.00\n"
            "Features\t: fp asimd evtstrm aes pmull sha1 sha2 crc32 atomics fphp asimdhp cpuid "
            "asimdrdm lrcpc dcpop asimddp\n"
            "CPU implementer\t: 0x41\n"
            "CPU architecture: 8\n"
            "CPU variant\t: 0x1\n"
            f"CPU part\t: {'0xd44' if i < 2 else '0xd41' if i < 6 else '0xd46'}\n"
            "CPU revision\t: 0\n"
        )
    return "\n".join(parcalar) + "\nHardware\t: Samsung Exynos 2100\n"

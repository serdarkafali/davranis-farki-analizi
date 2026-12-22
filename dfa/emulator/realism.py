"""Ortam B'yi gerçek telefona yaklaştıran koşu-anı adımları (v2).

`kosucu.kosu_yap` bu modülü yalnızca B ortamında ve `.env` içinde `B_GERCEKCI=1` ise çağırır.
Varsayılan kapalıdır; böylece v1 davranışı değişmez ve pilot koşuda açılıp denenir.

Adımlar (hangi adımın çalışacağı `layers.py` ile seçilir):
  * `apply_cpu_mask`: `/proc/cpuinfo` dosyasını Exynos 2100 görünümlü metinle örter.
  * `start_sensors`: konum, ivmeölçer, jiroskop, manyetik alan, ışık ve pil senaryosunu başlatır.

Her adım başarısız olursa koşuyu çökertmez; sonucu `notlar` listesine yazılır ki hangi koşuda
hangi maskenin çalıştığı kayıtlı olsun (ortam parmak izi).
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from .sensors import (
    SCENARIO_VERSION,
    EmulatorConsole,
    SensorDriver,
    fake_cpuinfo,
    generate_scenario,
    seed_from_sha256,
)

if TYPE_CHECKING:
    from .adb import Adb

log = logging.getLogger(__name__)

REMOTE_CPUINFO = "/data/local/tmp/dfa_cpuinfo"


def apply_cpu_mask(adb: Adb) -> bool:
    """`/proc/cpuinfo` üzerine sahte dosyayı bağlar ve işe yarayıp yaramadığını geri okuyarak doğrular."""
    with tempfile.TemporaryDirectory() as d:
        yerel = Path(d) / "cpuinfo"
        yerel.write_text(fake_cpuinfo(), encoding="utf-8")
        adb.push(yerel, REMOTE_CPUINFO)
    adb.kabuk(f"chmod 644 {REMOTE_CPUINFO}")
    # /data/local/tmp dosyası "shell_data_file" etiketlidir ve uygulamalar onu OKUYAMAZ (EACCES); bu da bir
    # emülatör izidir. /proc türü bir etiket (proc_cpuinfo) /data'daki dosyaya verilemiyor. "system_file"
    # verilebilir ve her uygulama okuyabilir (/system altındaki her şey gibi).
    adb.kabuk(f"chcon u:object_r:system_file:s0 {REMOTE_CPUINFO}")
    adb.kabuk(f"mount -o bind {REMOTE_CPUINFO} /proc/cpuinfo")
    gorulen = adb.kabuk("grep -c Exynos /proc/cpuinfo").strip()
    ok = gorulen.isdigit() and int(gorulen) > 0
    if not ok:
        log.warning("cpuinfo maskesi uygulanamadı (SELinux/izin olabilir): %r", gorulen)
    return ok


def start_sensors(adb: Adb, port: int, sha256: str, duration_s: int) -> SensorDriver:
    """Senaryoyu üretip arka plan iş parçacığında başlatır (çağıran `stop()` ile durdurur)."""
    kareler = generate_scenario(seed_from_sha256(sha256), duration_s)

    def pil_ayarla(seviye: int) -> None:
        adb.kabuk(f"dumpsys battery set level {seviye}")

    surucu = SensorDriver(EmulatorConsole(port), kareler, set_battery=pil_ayarla)
    surucu.start()
    return surucu


def fingerprint_notes(
    katman: frozenset[str],
    cpu_mask_ok: bool,
    driver: SensorDriver | None,
    sha256: str,
    beklenen_ajan: list[str],
    bildirilen_ajan: list[str] | None,
) -> list[str]:
    """Koşunun ham kaydına yazılacak notlar: hangi gerçekçilik katmanı gerçekten çalıştı?

    `ajan_katmanlari`: ajanın kurduğunu bildirdiği katmanlar. Paket yeniden derlenmediyse bu liste
    gelmez ya da beklenenden farklı olur; o koşu "kimlik/gpu açık" diye sayılmamalıdır.
    """
    notlar = [f"b_gercekci={SCENARIO_VERSION}", "katmanlar=" + "+".join(sorted(katman))]
    if "cpu" in katman:
        notlar.append(f"cpuinfo_maske={'ok' if cpu_mask_ok else 'basarisiz'}")
    if driver is not None:
        notlar.append(f"sensor_tohum={seed_from_sha256(sha256)}")
        notlar.append(f"sensor_komut={driver.sent}")
        if driver.reconnects:
            notlar.append(f"sensor_yeniden_baglanma={driver.reconnects}")
        if driver.skipped:
            notlar.append(f"sensor_atlanan={driver.skipped}")
        if driver.error:
            notlar.append(f"sensor_hata={driver.error}")
    if bildirilen_ajan is None:
        notlar.append("ajan_katmanlari=bildirilmedi(paket-eski?)")
    elif bildirilen_ajan != beklenen_ajan:
        notlar.append(f"ajan_katmanlari_uyumsuz={bildirilen_ajan}!={beklenen_ajan}")
    else:
        notlar.append("ajan_katmanlari=" + "+".join(bildirilen_ajan))
    return notlar

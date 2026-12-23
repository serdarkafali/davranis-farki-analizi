"""Ortam yoklaması (`dfa ortam-yoklama`): B gerçekten gerçek cihaz gibi mi görünüyor?

Her ortam, analiz koşusundaki adımların aynısıyla hazırlanır (temiz anlık görüntü, saat, Frida, B'de açık
katmanlar, `AG_GERCEKCI` ise ağ). Sonra bir sistem uygulaması (Ayarlar) Frida ile başlatılır, önce ortamın
ajanı, ardından `ajanlar/yoklama.bundle.js` yüklenir ve bilinen emülatör kontrolleri uygulamanın içinden
çalıştırılır. Sonuç: her kontrol için A ve B'de görülen değer ve "emülatör" deyip demediği.

Bu, "gerçekçilik katmanları işe yarıyor mu?" sorusunun doğrudan kanıtıdır: B'de "emülatör" diyen kontrol
sayısı A'dakinden ne kadar az?
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import pandas as pd

from ..config import ayarlar
from .ag import ca_dosyasi, ca_kur, internet_dogrula
from .guvenlik import kilitle
from .kosucu import _frida_isit, _saati_esitle, ajan_kaynagi
from .layers import AGENT_LAYERS, CPU, USER_DATA
from .persona import apply_user_data
from .realism import apply_cpu_mask
from .yonetici import Emulator, frida_baslat

log = logging.getLogger(__name__)
HEDEF = "com.android.settings"


def ortami_yokla(emu: Emulator) -> tuple[list[dict], list[str]]:
    ay = ayarlar()
    adb = emu.adb
    katman = ay.b_katmanlar if emu.ortam == "B" else frozenset()
    notlar: list[str] = []
    adb.snapshot_yukle(f"temiz_{emu.ortam}")
    adb.acilis_bekle(90)
    adb.root()
    notlar.append(kilitle(adb))
    _saati_esitle(adb)
    frida_baslat(adb)
    if ay.ag_gercekci:
        notlar += [ca_kur(adb, ca_dosyasi(ay.sahte_ag_kayit_dir)), internet_dogrula(adb)]
    if CPU in katman:
        notlar.append(f"cpuinfo_maske={'ok' if apply_cpu_mask(adb) else 'hata'}")
    if USER_DATA in katman:
        notlar += apply_user_data(adb, ay.data_dir / "tmp" / "persona", emu.port)
    adb.kabuk(f"am force-stop {HEDEF}")
    cihaz = _frida_isit(emu, adb)
    pid = cihaz.spawn([HEDEF])
    oturum = cihaz.attach(pid)
    hazir = threading.Event()

    def mesaj(m, _v):
        if m.get("type") == "send" and m["payload"].get("t") == "hazir":
            hazir.set()

    ajan = oturum.create_script(ajan_kaynagi(emu.ortam))
    ajan.on("message", mesaj)
    ajan.load()
    if emu.ortam == "B":
        ajan.post({"type": "ayar", "katmanlar": sorted(katman & AGENT_LAYERS)})
    if not hazir.wait(10):
        notlar.append("ajan hazir mesajı gelmedi")
    yoklama = oturum.create_script((ay.ajan_dir / "yoklama.bundle.js").read_text(encoding="utf-8"))
    yoklama.load()
    cihaz.resume(pid)
    time.sleep(4)  # uygulama bağlamı (Application) oluşsun
    sonuc = yoklama.exports_sync.yokla()
    oturum.detach()
    return sonuc, notlar


def rapor(sonuclar: dict[str, list[dict]], notlar: dict[str, list[str]], cikti: Path) -> Path:
    cikti.mkdir(parents=True, exist_ok=True)
    tablo = None
    for ortam, liste in sonuclar.items():
        df = (
            pd.DataFrame(liste)
            .set_index("kontrol")
            .rename(columns={"deger": f"{ortam}_deger", "emulator": f"{ortam}_emulator"})
        )
        tablo = df if tablo is None else tablo.join(df, how="outer")
    assert tablo is not None
    tablo = tablo.reset_index()
    tablo.to_csv(cikti / "yoklama.csv", index=False)
    say = {o: int((tablo[f"{o}_emulator"] == True).sum()) for o in sonuclar}  # noqa: E712
    toplam = {o: int(tablo[f"{o}_emulator"].notna().sum()) for o in sonuclar}
    metin = [
        "# Ortam yoklaması: bilinen emülatör kontrolleri A ve B'de\n",
        "Kontroller uygulamanın içinden, ortamın ajanı yüklüyken çalıştırıldı (zararlının göreceği değerler). "
        '`*_emulator` = True: kontrol "burası emülatör" diyor. Boş: bilgi amaçlı ya da izin yok.\n',
        '| Ortam | "Emülatör" diyen kontrol | Değerlendirilen kontrol |',
        "|---|---|---|",
        *[f"| {o} | {say[o]} | {toplam[o]} |" for o in sonuclar],
        "\n## Kontroller\n",
        tablo.to_markdown(index=False),
        "\n## Hazırlık notları\n",
        *[f"- {o}: {', '.join(n) or '-'}" for o, n in notlar.items()],
        "",
    ]
    yol = cikti / "yoklama.md"
    yol.write_text("\n".join(metin), encoding="utf-8")
    return yol


def run(cikti: Path) -> Path:
    from .worker import _emulatorleri_ac, _kapat

    a, b = _emulatorleri_ac(0)
    try:
        sonuclar, notlar = {}, {}
        for emu in (a, b):
            sonuclar[emu.ortam], notlar[emu.ortam] = ortami_yokla(emu)
            log.info("%s: %d kontrol", emu.ortam, len(sonuclar[emu.ortam]))
    finally:
        _kapat(a, b)
    return rapor(sonuclar, notlar, cikti)

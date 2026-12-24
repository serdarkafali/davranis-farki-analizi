"""Proje genelindeki ayarlar.

Ayarlar tek yerden okunur: önce ortam değişkenleri, sonra .env dosyası.
Kodun geri kalanı ayarlara hep `ayarlar()` üzerinden ulaşır.
"""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

from .emulator.layers import parse_layers

PROJE_KOKU = Path(__file__).resolve().parent.parent


def _bool(deger: str | None, varsayilan: bool) -> bool:
    if deger is None or deger == "":
        return varsayilan
    return deger.strip().lower() in {"1", "true", "evet", "yes"}


def _varsayilan_sdk() -> str:
    yerel = os.getenv("LOCALAPPDATA")
    return str(Path(yerel) / "Android" / "Sdk") if yerel else str(Path.home() / "Android" / "Sdk")


@dataclass(frozen=True)
class Ayarlar:
    # --- Veri seti ---
    mb_auth_key: str = field(repr=False)
    data_dir: Path
    emu_api_level: int
    emu_arm_translation: bool
    hedef_zararli: int
    hedef_iyi: int
    # --- Veritabanı / backend ---
    database_url: str = field(repr=False)
    apk_kaynak_url: str  # boşsa APK'lar yerel data klasöründen okunur
    # --- Emülatör ---
    android_sdk: Path
    avd_adi: str
    avd_home: Path  # AVD'lerin duracağı klasör (C: dolmasın diye proje diskinde)
    sistem_imaji: str
    cift_sayisi: int
    emu_ram_mb: int
    emu_cekirdek: int
    pencereli: bool
    dns_sunucu: str
    frida_server: Path
    strace_yolu: str  # cihazda strace yoksa push edilecek yerel dosya (boş = cihazdakini kullan)
    # --- Analiz ---
    analiz_suresi: int
    monkey_throttle_ms: int
    parca: str  # "0/1" = hepsi; "1/3" = 3 makineden 2.'si (SHA tabanlı bölme)
    worker_adi: str
    b_katmanlar: frozenset[str]  # v2: B ortamında açık gerçekçilik katmanları (boş = v1 davranışı)
    # --- v2 kampanyası ---
    ag_gercekci: bool  # v3: sahte ağın CA'sı cihaza tanıtılır, "internet var" doğrulanır (A ve B'de aynı)
    tekrar_sayisi: int  # v3: her APK aynı çiftte art arda kaç kez koşulsun (örnek başına kaçınma skoru için)
    tetikle: bool  # v3: uygulama başlayınca Erişilebilirlik vb. özel erişimler verilir (A ve B'de aynı)
    kampanya: str  # boş = v1; "v2" -> ayrı manifest, ham kayıt ve pcap klasörleri (v1 verisi bozulmaz)
    vt_api_key: str = field(
        repr=False
    )  # VirusTotal (iyi huylu APK'ların temiz olduğunu doğrulamak için; boşsa kontrol atlanır)

    # Türetilen klasörler
    @property
    def ham_zararli_dir(self) -> Path:
        return self.data_dir / "raw" / "malware"

    @property
    def ham_iyi_dir(self) -> Path:
        return self.data_dir / "raw" / "benign"

    def _kampanyali(self, ad: str) -> str:
        """Kampanya adı varsa klasör/dosya adına eklenir: runs -> runs_v2. Boşsa v1 adı korunur."""
        return f"{ad}_{self.kampanya}" if self.kampanya else ad

    @property
    def manifest_ham_yolu(self) -> Path:
        """İndirilen HER APK (v1 + v2 indirmeleri). İndirme komutları buraya yazar."""
        return self.data_dir / "manifest.csv"

    @property
    def manifest_yolu(self) -> Path:
        """Kampanyanın analiz edeceği APK'lar. v1'de ham manifest; v2'de `dfa v2-sec` çıktısı."""
        return self.data_dir / (f"manifest_{self.kampanya}.csv" if self.kampanya else "manifest.csv")

    @property
    def sahte_ag_kayit_dir(self) -> Path:
        """docker-compose: ./data/sahte_ag -> konteynerde /kayit (ağ günlüğü ve CA burada)."""
        return self.data_dir / "sahte_ag"

    @property
    def vt_onbellek_yolu(self) -> Path:
        return self.onbellek_dir / "virustotal.jsonl"

    @property
    def basarisiz_indirme_yolu(self) -> Path:
        return self.data_dir / "basarisiz_indirmeler.csv"

    @property
    def onbellek_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def kosu_dir(self) -> Path:
        """Ham analiz kayıtları: data/runs/<sha256>/<A|B>/..."""
        return self.data_dir / self._kampanyali("runs")

    @property
    def pcap_dir(self) -> Path:
        return self.data_dir / self._kampanyali("pcap")

    @property
    def sonuc_dir(self) -> Path:
        """Sonuç klasörü. v1: sonuclar/ (sunumdaki sonuçlar). Kampanya varsa: sonuclar/<kampanya>/ (v1 ezilmez)."""
        kok = PROJE_KOKU / "sonuclar"
        if self.kampanya:
            kok = kok / self.kampanya
            kok.mkdir(parents=True, exist_ok=True)
        return kok

    @property
    def ajan_dir(self) -> Path:
        return PROJE_KOKU / "ajanlar"

    @property
    def b_gercekci(self) -> bool:
        """En az bir gerçekçilik katmanı açık mı?"""
        return bool(self.b_katmanlar)

    @property
    def persona_uygulama_dir(self) -> Path:
        """Katman `uygulama`: B ortamına kurulacak yaygın uygulama APK'ları (WhatsApp, Chrome vb.)."""
        return self.data_dir / "persona_apps"

    @property
    def adb(self) -> str:
        return str(self.android_sdk / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb"))

    @property
    def emulator(self) -> str:
        return str(self.android_sdk / "emulator" / ("emulator.exe" if os.name == "nt" else "emulator"))

    @property
    def avdmanager(self) -> str:
        ad = "avdmanager.bat" if os.name == "nt" else "avdmanager"
        aday = self.android_sdk / "cmdline-tools" / "latest" / "bin" / ad
        return str(aday)


def _kampanya() -> str:
    """KAMPANYA değeri. "v1" ya da boş = kampanyasız eski düzen.

    "v1" yazılabilmesi şunun için: PowerShell'de `$env:KAMPANYA = ""` değişkeni siler ve .env'deki değer geri gelir.
    """
    k = os.getenv("KAMPANYA", "").strip().lower()
    return "" if k == "v1" else k


@lru_cache(maxsize=1)
def ayarlar() -> Ayarlar:
    load_dotenv(PROJE_KOKU / ".env")
    a = Ayarlar(
        mb_auth_key=os.getenv("MB_AUTH_KEY", "").strip(),
        data_dir=Path(os.getenv("DATA_DIR", str(PROJE_KOKU / "data"))).resolve(),
        emu_api_level=int(os.getenv("EMU_API_LEVEL", "30")),
        emu_arm_translation=_bool(os.getenv("EMU_ARM_TRANSLATION"), True),
        hedef_zararli=int(os.getenv("HEDEF_ZARARLI", "850")),
        hedef_iyi=int(os.getenv("HEDEF_IYI", "300")),
        database_url=os.getenv("DATABASE_URL", "postgresql+psycopg://dfa:dfa@localhost:5432/dfa"),
        apk_kaynak_url=os.getenv("APK_KAYNAK_URL", "").rstrip("/"),
        android_sdk=Path(os.getenv("ANDROID_SDK_ROOT", _varsayilan_sdk())),
        avd_adi=os.getenv("AVD_ADI", "dfa_api30"),
        avd_home=Path(os.getenv("AVD_HOME", str(PROJE_KOKU / "avd"))).resolve(),
        sistem_imaji=os.getenv("SISTEM_IMAJI", "system-images;android-30;google_apis;x86_64"),
        cift_sayisi=int(os.getenv("CIFT_SAYISI", "1")),
        emu_ram_mb=int(os.getenv("EMU_RAM_MB", "3072")),
        emu_cekirdek=int(os.getenv("EMU_CEKIRDEK", "2")),
        pencereli=_bool(os.getenv("EMU_PENCERELI"), False),
        dns_sunucu=os.getenv("DNS_SUNUCU", "127.0.0.1"),
        frida_server=Path(os.getenv("FRIDA_SERVER", r"C:\FridaLab\frida-server")),
        strace_yolu=os.getenv("STRACE_YOLU", "").strip(),
        analiz_suresi=int(os.getenv("ANALIZ_SURESI", "180")),
        monkey_throttle_ms=int(os.getenv("MONKEY_THROTTLE_MS", "300")),
        parca=os.getenv("PARCA", "0/1"),
        worker_adi=os.getenv("WORKER_ADI", socket.gethostname()),
        b_katmanlar=parse_layers(os.getenv("B_KATMANLAR"), _bool(os.getenv("B_GERCEKCI"), False)),
        ag_gercekci=_bool(os.getenv("AG_GERCEKCI"), False),
        tetikle=_bool(os.getenv("TETIKLE"), False),
        tekrar_sayisi=max(1, int(os.getenv("TEKRAR_SAYISI", "1"))),
        kampanya=_kampanya(),
        vt_api_key=os.getenv("VT_API_KEY", "").strip(),
    )
    for klasor in (a.ham_zararli_dir, a.ham_iyi_dir, a.onbellek_dir, a.kosu_dir, a.pcap_dir, a.avd_home):
        klasor.mkdir(parents=True, exist_ok=True)
    # avdmanager ve emulator bu değişkeni okur; alt süreçlere de miras kalır
    os.environ["ANDROID_AVD_HOME"] = str(a.avd_home)
    # Emülatör geçici dosyalarını (çökme dökümleri vb.) sistem diskine (C:) değil proje diskine yazsın:
    # C: dolunca Docker/PostgreSQL çöküyordu.
    gecici = a.data_dir / "tmp_sistem"
    gecici.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = str(gecici)
    return a

"""v2 analiz kümesi seçimi: ham manifest (indirilenlerin hepsi) -> `manifest_<kampanya>.csv`.

Hocanın eleştirileri ve karşılıkları:
  * "Aynı paket/sürüm tekrar etmesin"      -> paket başına TEK APK (kural aşağıda).
  * "İyi ve kötü sayısı eşit olsun"        -> `dengele=True`: çoğunluk sınıfı, azınlık sayısına düşürülür.
  * "Ailelere göre dağılım"                -> `aile_tavani`: tek bir aile kümeyi bastırmasın.
  * "İyi huylu gerçekten temiz mi?"        -> VirusTotal sonucu (`vt_durum`) ile süzme.

Seçim KURALLARI sonuçtan bağımsızdır: hiçbir kural APK'nın analiz sonucuna (A/B farkı, model skoru)
bakmaz. Aksi hâlde "işe yarayanı seçmek" olurdu (seçim yanlılığı). Sıralama için SHA-256'dan türetilen,
tohuma bağlı deterministik bir anahtar kullanılır: aynı girdi + aynı tohum = aynı küme.
"""

from __future__ import annotations

import hashlib
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .manifest import Manifest, ManifestSatiri

log = logging.getLogger(__name__)


def _anahtar(satir: ManifestSatiri, tohum: int) -> str:
    """Deterministik 'rastgele' sıra anahtarı (sonuca bağlı değil)."""
    return hashlib.sha256(f"{tohum}:{satir.sha256}".encode()).hexdigest()


@dataclass
class SecimOzeti:
    adaylar: int = 0
    paket_tekrari_elenen: int = 0
    kod_kopyasi_elenen: int = 0
    vt_elenen: int = 0
    aile_tavani_elenen: int = 0
    dengeleme_elenen: int = 0
    secilen: dict[str, int] = field(default_factory=dict)  # etiket -> sayı
    iyi_kaynaklar: dict[str, int] = field(default_factory=dict)
    zararli_aileler: dict[str, int] = field(default_factory=dict)


def paket_basina_bir(satirlar: list[ManifestSatiri], tohum: int) -> tuple[list[ManifestSatiri], int]:
    """Her paket adından tek APK bırakır: anahtarı en küçük olan (sürüm numarasına bakmaz)."""
    en_iyi: dict[str, ManifestSatiri] = {}
    for s in satirlar:
        # Paket adı yoksa (okunamadı) SHA-256 kendi grubudur; tekrar sayılmaz.
        k = s.paket or f"sha:{s.sha256}"
        if k not in en_iyi or _anahtar(s, tohum) < _anahtar(en_iyi[k], tohum):
            en_iyi[k] = s
    secilen = list(en_iyi.values())
    return secilen, len(satirlar) - len(secilen)


def kod_basina_bir(
    satirlar: list[ManifestSatiri], ozetler: dict[str, str], tohum: int
) -> tuple[list[ManifestSatiri], int]:
    """Program kodu aynı olan APK'lardan (paket adı farklı olsa da) tekini bırakır. Özeti bilinmeyen tekrar sayılmaz."""
    en_iyi: dict[str, ManifestSatiri] = {}
    for s in satirlar:
        k = ozetler.get(s.sha256) or f"sha:{s.sha256}"
        if k not in en_iyi or _anahtar(s, tohum) < _anahtar(en_iyi[k], tohum):
            en_iyi[k] = s
    return list(en_iyi.values()), len(satirlar) - len(en_iyi)


def vt_suz(
    satirlar: list[ManifestSatiri], bilinmiyor_kabul: bool, zorunlu_kaynaklar: frozenset[str]
) -> list[ManifestSatiri]:
    """Yalnızca iyi huylular: VirusTotal "zararlı" dediyse atılır.

    `zorunlu_kaynaklar` (örn. apkpure) için sonuç mutlaka "temiz" olmalı (kontrol yapılmamış ya da
    "bilinmiyor" ise `bilinmiyor_kabul` yoksa atılır). F-Droid kaynaktan derlenir: kontrol yoksa kabul.
    """
    sonuc = []
    for s in satirlar:
        if s.etiket != "iyi":
            sonuc.append(s)
            continue
        if s.vt_durum == "zararli":
            continue
        if s.kaynak in zorunlu_kaynaklar:
            if s.vt_durum == "temiz" or (s.vt_durum == "bilinmiyor" and bilinmiyor_kabul):
                sonuc.append(s)
            continue
        if s.vt_durum == "bilinmiyor" and not bilinmiyor_kabul:
            continue
        sonuc.append(s)
    return sonuc


def aile_tavani_uygula(
    satirlar: list[ManifestSatiri], tavan: int, tohum: int
) -> tuple[list[ManifestSatiri], int]:
    """Zararlılarda her aileden en fazla `tavan` APK (0 = sınırsız). Fazla olanlar anahtara göre atılır."""
    if tavan <= 0:
        return satirlar, 0
    aileler: dict[str, list[ManifestSatiri]] = defaultdict(list)
    digerleri: list[ManifestSatiri] = []
    for s in satirlar:
        (aileler[s.aile.lower()] if s.etiket == "zararli" else digerleri).append(s)
    kalan = list(digerleri)
    for grup in aileler.values():
        kalan.extend(sorted(grup, key=lambda x: _anahtar(x, tohum))[:tavan])
    return kalan, len(satirlar) - len(kalan)


def _kaynaklara_esit_dagit(satirlar: list[ManifestSatiri], n: int, tohum: int) -> list[ManifestSatiri]:
    """n APK'yı kaynaklar arasında sırayla (round-robin) seçer; bir kaynak biterse diğerleri doldurur."""
    kovalar: dict[str, list[ManifestSatiri]] = defaultdict(list)
    for s in sorted(satirlar, key=lambda x: _anahtar(x, tohum)):
        kovalar[s.kaynak].append(s)
    sirali = [kovalar[k] for k in sorted(kovalar)]
    secilen: list[ManifestSatiri] = []
    i = 0
    while len(secilen) < n and any(sirali):
        kova = sirali[i % len(sirali)]
        if kova:
            secilen.append(kova.pop(0))
        i += 1
    return secilen


def sec(
    satirlar: list[ManifestSatiri],
    *,
    tohum: int = 2026,
    dengele: bool = True,
    aile_tavani: int = 0,
    vt_bilinmiyor_kabul: bool = False,
    vt_zorunlu_kaynaklar: frozenset[str] = frozenset({"apkpure"}),
    en_fazla_her_sinif: int = 0,
    kod_ozetleri: dict[str, str] | None = None,
) -> tuple[list[ManifestSatiri], SecimOzeti]:
    """Ham satırlardan v2 analiz kümesini seçer. Sıra: uyumluluk -> paket tekilliği -> VT -> aile tavanı -> denge."""
    oz = SecimOzeti()
    uyumlu = [s for s in satirlar if s.uyumlu]
    oz.adaylar = len(uyumlu)

    bir, oz.paket_tekrari_elenen = paket_basina_bir(uyumlu, tohum)
    bir, oz.kod_kopyasi_elenen = kod_basina_bir(bir, kod_ozetleri or {}, tohum)
    temiz = vt_suz(bir, vt_bilinmiyor_kabul, vt_zorunlu_kaynaklar)
    oz.vt_elenen = len(bir) - len(temiz)
    tavanli, oz.aile_tavani_elenen = aile_tavani_uygula(temiz, aile_tavani, tohum)

    zararli = [s for s in tavanli if s.etiket == "zararli"]
    iyi = [s for s in tavanli if s.etiket == "iyi"]
    hedef_z, hedef_i = len(zararli), len(iyi)
    if dengele:
        hedef_z = hedef_i = min(hedef_z, hedef_i)
    if en_fazla_her_sinif > 0:
        hedef_z, hedef_i = min(hedef_z, en_fazla_her_sinif), min(hedef_i, en_fazla_her_sinif)
    z_sec = sorted(zararli, key=lambda x: _anahtar(x, tohum))[:hedef_z]
    # İyi huylu: kaynaklar (F-Droid / APKPure ...) eşit dağıtılır -> kaynak karıştırıcı etkeni azalır.
    i_sec = _kaynaklara_esit_dagit(iyi, hedef_i, tohum)
    oz.dengeleme_elenen = (len(zararli) - len(z_sec)) + (len(iyi) - len(i_sec))

    sonuc = sorted(z_sec + i_sec, key=lambda x: x.sha256)
    oz.secilen = dict(Counter(s.etiket for s in sonuc))
    oz.iyi_kaynaklar = dict(Counter(s.kaynak for s in i_sec))
    oz.zararli_aileler = dict(Counter(s.aile for s in z_sec).most_common(15))
    return sonuc, oz


def manifeste_yaz(secilen: list[ManifestSatiri], hedef: Manifest) -> None:
    for s in secilen:
        hedef.ekle(s)

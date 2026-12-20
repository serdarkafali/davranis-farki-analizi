"""Ortam B gerçekçilik katmanları: hangi katman açık? (ablasyon için tek tek açılıp kapanır)

`.env` içinde iki yol vardır:
  * `B_KATMANLAR=sensor,cpu,kimlik`  -> yalnızca listelenenler açılır.
  * `B_GERCEKCI=1`                   -> (eski ayar) bütün katmanlar açılır.
  * `B_KATMANLAR=yok`                -> hepsi kapalı (B_GERCEKCI'yi ezer; kontrol koşusu için).
Her ikisi de yoksa katman kapalıdır ve B ortamı v1'deki gibi davranır.

Katmanlar iki gruba ayrılır:
  * Ajan katmanları (`AGENT_LAYERS`): Frida ajanı içinde çalışır; koşu başında ajana bildirilir.
  * Cihaz katmanları: Python tarafında adb/emülatör konsolu ile uygulanır.
"""

from __future__ import annotations

SENSOR = "sensor"  # konum rotası, ivmeölçer, jiroskop, manyetik alan, ışık, pil
CPU = "cpu"  # /proc/cpuinfo -> Exynos görünümü
GPU = "gpu"  # glGetString -> Mali-G78 (ajan)
IDENTITY = "kimlik"  # Build.SUPPORTED_ABIS, seri no, sensör adları, adb bayrakları (ajan)
USER_DATA = "kullanici"  # rehber, SMS, arama kaydı, fotoğraf, takvim
APPS = "uygulama"  # yaygın uygulamaların kurulu olması

ALL_LAYERS: tuple[str, ...] = (SENSOR, CPU, GPU, IDENTITY, USER_DATA, APPS)
AGENT_LAYERS: frozenset[str] = frozenset({GPU, IDENTITY})


def parse_layers(katmanlar: str | None, eski_bayrak: bool = False) -> frozenset[str]:
    """`B_KATMANLAR` metnini (virgülle ayrılmış) ve eski `B_GERCEKCI` bayrağını katman kümesine çevirir.

    Bilinmeyen bir ad yazım hatasıdır; sessizce yok sayılırsa deney yanlış ayarla koşar,
    bu yüzden `ValueError` verilir.
    """
    if katmanlar is not None and katmanlar.strip():
        ad_listesi = [a.strip().lower() for a in katmanlar.split(",") if a.strip()]
        if ad_listesi == ["hepsi"]:
            return frozenset(ALL_LAYERS)
        if ad_listesi == ["yok"]:  # açıkça kapalı (B_GERCEKCI=1 olsa bile); kontrol koşusu için
            return frozenset()
        bilinmeyen = sorted(set(ad_listesi) - set(ALL_LAYERS))
        if bilinmeyen:
            raise ValueError(f"bilinmeyen B katmanı: {bilinmeyen}; geçerli: {list(ALL_LAYERS)} veya 'hepsi'")
        return frozenset(ad_listesi)
    return frozenset(ALL_LAYERS) if eski_bayrak else frozenset()

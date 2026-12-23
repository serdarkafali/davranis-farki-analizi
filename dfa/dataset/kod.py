"""Kod kopyası denetimi: paket adı farklı ama program kodu (classes*.dex) birebir aynı olan APK'lar.

Zararlı üreticileri aynı kodu rastgele paket adlarıyla yeniden paketler. Paket adına bakan tekilleştirme
bunları yakalayamaz; aynı kodun eğitim ve teste dağılması skoru olduğundan yüksek gösterir.

Kod özeti, ZIP dizinindeki dex adı + CRC32 + boyut değerlerinden hesaplanır. Dex açılmaz: hem hızlıdır hem de
bazı zararlıların "şifreli" işaretiyle bozduğu ZIP'lerde de çalışır. Dosya yalnızca bellekte okunur.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import zipfile
from collections.abc import Iterable
from pathlib import Path

import pyzipper

from .manifest import ManifestSatiri

log = logging.getLogger(__name__)


def kod_ozeti(apk: bytes) -> str:
    """Aynı kod -> aynı özet. Dex yoksa ya da ZIP dizini okunamıyorsa boş metin ("bilinmiyor")."""
    try:
        with zipfile.ZipFile(io.BytesIO(apk)) as z:
            dex = sorted(
                (i.CRC, i.file_size)
                for i in z.infolist()
                if i.filename.startswith("classes") and i.filename.endswith(".dex")
            )
    except (zipfile.BadZipFile, ValueError, NotImplementedError):
        return ""
    return hashlib.sha256(repr(dex).encode()).hexdigest() if dex else ""


def _apk_oku(yol: Path) -> bytes:
    veri = yol.read_bytes()
    if yol.suffix == ".zip":  # MalwareBazaar: şifreli ZIP, yalnızca bellekte açılır
        with pyzipper.AESZipFile(io.BytesIO(veri)) as z:
            z.setpassword(b"infected")
            return z.read(z.namelist()[0])
    return veri


def kod_ozetleri(satirlar: Iterable[ManifestSatiri], data_dir: Path, onbellek: Path) -> dict[str, str]:
    """sha256 -> kod özeti. Hesaplananlar `onbellek` dosyasında saklanır."""
    bilinen: dict[str, str] = json.loads(onbellek.read_text(encoding="utf-8")) if onbellek.exists() else {}
    for s in satirlar:
        if s.sha256 in bilinen:
            continue
        try:
            bilinen[s.sha256] = kod_ozeti(_apk_oku(data_dir / s.dosya.replace("\\", "/")))
        except Exception as e:  # tek bozuk dosya seçimi durdurmasın; özeti bilinmiyor sayılır
            log.warning("%s okunamadı: %s", s.sha256[:10], e)
    onbellek.parent.mkdir(parents=True, exist_ok=True)
    onbellek.write_text(json.dumps(bilinen), encoding="utf-8")
    return bilinen

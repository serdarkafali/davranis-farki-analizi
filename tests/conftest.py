"""Ortak test yardımcıları."""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest


@pytest.fixture
def strace_dosyasi(tmp_path: Path):
    """Verilen satırlardan sıkıştırılmış bir strace kaydı yazan fabrika."""

    def yaz(satirlar: list[str]) -> Path:
        yol = tmp_path / "strace.txt.gz"
        with gzip.open(yol, "wt", encoding="utf-8") as f:
            f.write("\n".join(satirlar) + "\n")
        return yol

    return yaz

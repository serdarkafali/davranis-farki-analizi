"""Windows konsolunun "tıklayınca donma" davranışını program çalışırken kapatır.

PowerShell penceresine fareyle tıklanınca Windows seçim moduna (QuickEdit) geçer; program ekrana bir satır yazmak
istediği anda Enter'a basılana kadar bekler. Günler süren koşularda bu, analizin saatlerce durması demektir.
Ayar yalnızca bu programın çalıştığı süre için değişir, çıkışta eski hâline döner.
"""

from __future__ import annotations

import atexit
import ctypes
import os
from typing import Any

HIZLI_DUZENLEME = 0x0040  # ENABLE_QUICK_EDIT_MODE
GENISLETILMIS = 0x0080  # ENABLE_EXTENDED_FLAGS: yukarıdaki bayrağın dikkate alınması için gerekir
STD_GIRIS = -10


def donmayan_kip(kip: int) -> int:
    return (kip & ~HIZLI_DUZENLEME) | GENISLETILMIS


def donmayi_kapat() -> bool:
    """Konsol varsa seçim modunu kapatır. Konsol yoksa ya da Windows değilse hiçbir şey yapmaz (False)."""
    if os.name != "nt":
        return False
    c: Any = ctypes
    k = c.windll.kernel32
    k.GetStdHandle.restype = c.c_void_p
    giris = c.c_void_p(k.GetStdHandle(STD_GIRIS))
    eski = c.c_uint32()
    if not k.GetConsoleMode(giris, c.byref(eski)):
        return False  # çıktı bir dosyaya yönlendirilmiş
    if not k.SetConsoleMode(giris, donmayan_kip(eski.value)):
        return False
    atexit.register(k.SetConsoleMode, giris, eski.value | GENISLETILMIS)
    return True

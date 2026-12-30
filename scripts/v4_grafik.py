# ruff: noqa: E741
"""Rapordaki aile ve SDK dağılımı grafikleri. Çalıştırma: python scripts/v4_grafik.py"""

import matplotlib

matplotlib.use("Agg")
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

R = Path(__file__).resolve().parents[1] / "sonuclar" / "v4"
C = R / "rapor"
plt.rcParams.update(
    {"font.family": "Liberation Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False}
)
a = pd.read_csv(C / "1_aileler.csv")
z = a[a.etiket == "zararli"].sort_values("secilen")
z = z[z.secilen >= 5]
f, ax = plt.subplots(figsize=(8.6, 6.8))
i = np.arange(len(z))
ax.barh(i + 0.2, z.secilen, 0.38, color="#b9c8d8", label="Seçilen (çalıştırmadan önce)")
ax.barh(i - 0.2, z.kullanilabilir, 0.38, color="#14365c", label="Kullanılan (çalıştırdıktan sonra)")
for k, (s, u) in enumerate(zip(z.secilen, z.kullanilabilir, strict=False)):
    ax.text(s + 0.7, k + 0.2, s, va="center", fontsize=8.5, color="#55606e")
    ax.text(u + 0.7, k - 0.2, u, va="center", fontsize=8.5)
ax.set_yticks(i, z.aile)
ax.set_xlabel("APK sayısı")
ax.set_xlim(0, 74)
ax.legend(loc="lower right", frameon=False)
f.tight_layout()
f.savefig(C / "aile_dagilimi.png", dpi=170)
plt.close(f)
m = pd.read_csv(R / "veri/manifest_v4.csv")
f, x = plt.subplots(1, 2, figsize=(9.6, 3.2), sharey=True)
for ax, k, t in zip(
    x, ("min_sdk", "target_sdk"), ("En düşük SDK (minSdk)", "Hedef SDK (targetSdk)"), strict=False
):
    b = np.arange(0.5, 38.5)
    for e, c, l in (("iyi", "#3d9a7a", "İyi huylu"), ("zararli", "#c0504d", "Zararlı")):
        ax.hist(m[(m.etiket == e) & (m[k] > 0)][k], bins=b, color=c, alpha=0.62, label=l)
    ax.set_title(t, fontsize=10.5)
    ax.set_xlabel("API seviyesi")
    ax.axvline(30, color="#333", ls=":", lw=1)
x[0].set_ylabel("APK sayısı")
x[1].legend(frameon=False, loc="upper left")
x[1].text(29.6, x[1].get_ylim()[1] * 0.6, "emülatörümüz\n(API 30)", fontsize=8, va="top", ha="right")
f.tight_layout()
f.savefig(C / "sdk_dagilimi.png", dpi=170)

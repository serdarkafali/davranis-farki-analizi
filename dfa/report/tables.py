"""Rapor tabloları (`dfa rapor-tablolari`): hocanın istediği tabloları ve grafikleri tek yerde üretir.

Çıktı: `sonuclar/<kampanya>/rapor/`
  1) Veri seti: sınıf × kaynak sayıları, SDK istatistikleri (min/medyan/maks minSdk ve targetSdk),
     paket adı tekilliği, aile × aşama tablosu (veri hunisinden)
  2) Koşu durumu: kaç APK koştu / bitti / başarısız / kaldı; ortam başına koşu durumları
  3) Ortam ve kaynak kullanımı: ana bilgisayar (CPU, RAM), emülatör yapılandırması (Android sürümü, ABI,
     GPU modu, RAM, çekirdek, eş zamanlı emülatör sayısı), koşu süresi, CPU ve bellek kullanımı
  4) Eğitim eğrileri: LightGBM iterasyon başına eğitim/test kaybı (logloss) ve F1, en düşük test kaybının
     görüldüğü iterasyon; RandomForest ağaç sayısına göre F1; eğitim ve tahmin süreleri
  5) SHAP özeti (A+D) ve grafiğin nasıl okunacağı
"""

from __future__ import annotations

import contextlib
import ctypes
import logging
import os
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- 1) veri seti
def sdk_ozeti(manifest: pd.DataFrame) -> pd.DataFrame:
    """Sınıf başına minSdk ve targetSdk: en düşük, medyan, en yüksek (0 = okunamadı, hariç)."""
    satirlar = []
    for etiket, g in manifest.groupby("etiket"):
        for alan in ("min_sdk", "target_sdk"):
            d = pd.to_numeric(g[alan], errors="coerce")
            d = d[d > 0]
            satirlar.append(
                {
                    "sinif": etiket,
                    "alan": alan,
                    "n": int(d.size),
                    "en_dusuk": int(d.min()) if d.size else None,
                    "medyan": float(d.median()) if d.size else None,
                    "en_yuksek": int(d.max()) if d.size else None,
                }
            )
    return pd.DataFrame(satirlar)


def kaynak_tablosu(manifest: pd.DataFrame) -> pd.DataFrame:
    return manifest.pivot_table(
        index="kaynak", columns="etiket", values="sha256", aggfunc="count", fill_value=0
    )


def tekillik(manifest: pd.DataFrame) -> dict[str, int]:
    dolu = manifest[manifest["paket"].fillna("") != ""]
    return {
        "apk": len(manifest),
        "paket_adi_okunan": len(dolu),
        "tekil_paket": int(dolu["paket"].nunique()),
        "tekrar_eden_paket": int((dolu["paket"].value_counts() > 1).sum()),
        "tekil_sha256": int(manifest["sha256"].nunique()),
    }


# ---------------------------------------------------------------- 2-3) koşular ve ortam
def kosu_ozeti(kosular: pd.DataFrame, apk: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(APK durumları, ortam × koşu durumu, kaynak kullanımı)."""
    apk_durum = apk.pivot_table(
        index="durum", columns="etiket", values="sha256", aggfunc="count", fill_value=0
    )
    apk_durum.loc["toplam"] = apk_durum.sum()
    kd = kosular.pivot_table(
        index=["ortam", "tekrar"], columns="durum", values="sha256", aggfunc="count", fill_value=0
    )
    ok = kosular[kosular["durum"] != "basarisiz"]
    kaynak = (
        ok.groupby("ortam")
        .agg(
            kosu=("sha256", "count"),
            sure_ort_sn=("sure_sn", "mean"),
            sure_medyan_sn=("sure_sn", "median"),
            cpu_ort_yuzde=("cpu_ort", "mean"),
            ram_tepe_ort_mb=("ram_maks_mb", "mean"),
            ram_tepe_maks_mb=("ram_maks_mb", "max"),
        )
        .round(1)
    )
    return apk_durum, kd, kaynak


def ana_bilgisayar() -> dict[str, str]:
    """Raporu üreten bilgisayarın donanımı (koşuların yapıldığı bilgisayarda çalıştırılmalı)."""
    bilgi = {
        "isletim_sistemi": f"{platform.system()} {platform.release()} ({platform.version()})",
        "islemci": platform.processor() or platform.machine(),
        "mantiksal_cekirdek": str(os.cpu_count()),
    }
    if platform.system() == "Windows":

        class _Bellek(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        b = _Bellek()
        b.dwLength = ctypes.sizeof(_Bellek)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(b)):  # type: ignore[attr-defined]
            bilgi["ram_gb"] = f"{b.ullTotalPhys / 2**30:.1f}"
    elif hasattr(os, "sysconf"):
        with contextlib.suppress(ValueError, OSError):
            bilgi["ram_gb"] = f"{os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30:.1f}"
    return bilgi


def emulator_yapilandirmasi(ay) -> dict[str, str]:
    return {
        "android": f"Android 11 (API {ay.emu_api_level}), Google APIs imajı",
        "abi": "x86_64 (ARM uygulamaları ARM çeviri katmanıyla çalışır)"
        if ay.emu_arm_translation
        else "x86_64",
        "gpu_modu": "swiftshader_indirect (yazılımsal GPU; ana bilgisayar GPU'su kullanılmaz)",
        "hizlandirma": "Windows Hypervisor Platform (WHPX)" if platform.system() == "Windows" else "KVM",
        "emulator_ram_mb": str(ay.emu_ram_mb),
        "emulator_cekirdek": str(ay.emu_cekirdek),
        "es_zamanli_emulator": f"{ay.cift_sayisi} çift = {2 * ay.cift_sayisi} emülatör (her çiftte bir A, bir B)",
        "analiz_suresi_sn": str(ay.analiz_suresi),
        "tekrar_sayisi": str(ay.tekrar_sayisi),
        "b_katmanlari": "+".join(sorted(ay.b_katmanlar)) or "yok",
        "gercekci_ag": "evet" if ay.ag_gercekci else "hayır",
        "tetikleme": "evet" if ay.tetikle else "hayır",
    }


# ---------------------------------------------------------------- 4) eğitim eğrileri
def egitim_egrileri(
    X: pd.DataFrame, y: np.ndarray, g: np.ndarray, cikti: Path, seed: int = 1
) -> pd.DataFrame:
    """Tek gruplu bölmede (%80 eğitim / %20 test) LightGBM ve RandomForest öğrenme eğrileri.

    Ağaç modellerinde "epoch" yoktur; karşılığı LightGBM'de iterasyon (eklenen ağaç), RandomForest'ta ağaç
    sayısıdır. Sabit bir sayı seçmek yerine test kaybının en düşük olduğu iterasyon raporlanır.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lightgbm import LGBMClassifier
    from sklearn.ensemble import RandomForestClassifier

    tr, te = next(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed).split(X, y, g))
    Xtr, Xte, ytr, yte = X.iloc[tr], X.iloc[te], y[tr], y[te]

    lgb = LGBMClassifier(
        n_estimators=400,
        learning_rate=0.05,
        num_leaves=31,
        subsample=0.9,
        colsample_bytree=0.7,
        class_weight="balanced",
        verbose=-1,
        random_state=seed,
    )
    t0 = time.perf_counter()
    lgb.fit(Xtr, ytr, eval_set=[(Xtr, ytr), (Xte, yte)], eval_metric="binary_logloss")
    lgb_fit = time.perf_counter() - t0
    t0 = time.perf_counter()
    lgb.predict(Xte)
    lgb_pred = time.perf_counter() - t0
    kayip = lgb.evals_result_
    egitim_kaybi = np.array(kayip["training"]["binary_logloss"])
    test_kaybi = np.array(kayip["valid_1"]["binary_logloss"])
    en_iyi = int(test_kaybi.argmin()) + 1
    adimlar = [1, 5, 10, 25, 50, 75, 100, 150, 200, 250, 300, 350, 400]
    lgb_f1 = [f1_score(yte, lgb.predict(Xte, num_iteration=k)) for k in adimlar]

    rf_adim = [10, 25, 50, 100, 150, 200, 300, 400]
    rf_egitim, rf_test = [], []
    for n in rf_adim:  # her ağaç sayısı için ayrı model (warm_start "balanced" ağırlıklarla uyumsuz)
        rf = RandomForestClassifier(
            n_estimators=n, class_weight="balanced_subsample", n_jobs=-1, random_state=seed
        )
        rf.fit(Xtr, ytr)
        rf_egitim.append(f1_score(ytr, rf.predict(Xtr)))
        rf_test.append(f1_score(yte, rf.predict(Xte)))
    t0 = time.perf_counter()
    rf.fit(Xtr, ytr)  # son model (400 ağaç): süre ölçümü
    rf_fit = time.perf_counter() - t0
    t0 = time.perf_counter()
    rf.predict(Xte)
    rf_pred = time.perf_counter() - t0

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.2))
    it = np.arange(1, len(egitim_kaybi) + 1)
    a1.plot(it, egitim_kaybi, "--", label="Eğitim kaybı")
    a1.plot(it, test_kaybi, label="Test kaybı")
    a1.axvline(en_iyi, color="gray", lw=0.8)
    a1.scatter([en_iyi], [test_kaybi[en_iyi - 1]], zorder=3)
    a1.annotate(
        f"En düşük test kaybı\n({en_iyi}. iterasyon: {test_kaybi[en_iyi - 1]:.3f})",
        (en_iyi, test_kaybi[en_iyi - 1]),
        textcoords="offset points",
        xytext=(10, 25),
        fontsize=8,
    )
    a1.set(
        title="LightGBM: iterasyon başına kayıp (logloss)",
        xlabel="Boosting iterasyonu (ağaç sayısı)",
        ylabel="Log-kayıp",
    )
    a1.legend()
    a2.plot(adimlar, lgb_f1, "o-", label="LightGBM (test)")
    a2.plot(rf_adim, rf_test, "s-", label="RandomForest (test)")
    a2.plot(rf_adim, rf_egitim, "s--", alpha=0.6, label="RandomForest (eğitim)")
    a2.set(title="Ağaç / iterasyon sayısına göre F1", xlabel="Ağaç / iterasyon sayısı", ylabel="F1")
    a2.legend()
    fig.tight_layout()
    fig.savefig(cikti / "egitim_egrileri.png", dpi=150)
    plt.close(fig)

    return pd.DataFrame(
        [
            {
                "model": "LightGBM",
                "egitim_apk": len(tr),
                "test_apk": len(te),
                "agac_iterasyon": 400,
                "en_dusuk_test_kaybi_iterasyonu": en_iyi,
                "en_dusuk_test_kaybi": round(float(test_kaybi.min()), 4),
                "test_f1_400": round(lgb_f1[-1], 4),
                "egitim_sn": round(lgb_fit, 2),
                "test_tahmin_ms": round(lgb_pred * 1000, 1),
                "apk_basina_ms": round(lgb_pred * 1000 / len(te), 2),
            },
            {
                "model": "RandomForest",
                "egitim_apk": len(tr),
                "test_apk": len(te),
                "agac_iterasyon": rf_adim[-1],
                "en_dusuk_test_kaybi_iterasyonu": int(rf_adim[int(np.argmax(rf_test))]),
                "en_dusuk_test_kaybi": None,
                "test_f1_400": round(rf_test[-1], 4),
                "egitim_sn": round(rf_fit, 2),
                "test_tahmin_ms": round(rf_pred * 1000, 1),
                "apk_basina_ms": round(rf_pred * 1000 / len(te), 2),
            },
        ]
    )


def sensor_grafigi(cikti: Path, seed: int = 2026) -> None:
    """B ortamındaki sensör senaryosundan bir örnek: GPS rotası ve ivmeölçer (A'da konum sabittir)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from ..emulator.sensors import generate_scenario

    k = generate_scenario(seed, 180)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4))
    lat0, lon0 = k[0].lat, k[0].lon
    a1.plot(
        [(f.lon - lon0) * 111_320 * np.cos(np.radians(lat0)) for f in k],
        [(f.lat - lat0) * 111_320 for f in k],
        lw=1,
    )
    a1.scatter([0], [0], color="red", zorder=3, label="Başlangıç (A ortamı burada sabit kalır)")
    a1.set(title="B: 180 sn'lik GPS rotası (±3 m gürültü)", xlabel="Doğu (m)", ylabel="Kuzey (m)")
    a1.legend(fontsize=8)
    a1.axis("equal")
    t = [f.t for f in k]
    for i, ad in enumerate("xyz"):
        a2.plot(t, [f.accel[i] for f in k], lw=0.7, label=f"ivme {ad}")
    a2.set(title="B: ivmeölçer (yürüme/durma dönüşümlü)", xlabel="Zaman (sn)", ylabel="m/s²")
    a2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(cikti / "sensor_senaryosu.png", dpi=150)
    plt.close(fig)


SHAP_OKUMA = """**SHAP grafiği nasıl okunur?**
- Her satır bir özellik; yukarıdan aşağı önem sırası (ortalama mutlak SHAP değeri).
- Her nokta bir APK. Yatay eksen o özelliğin o APK'nın kararına katkısı: sağa (+) "zararlı" yönüne,
  sola (−) "iyi huylu" yönüne iter.
- Renk özelliğin değeri: kırmızı yüksek, mavi düşük. Ör. kırmızı noktalar sağdaysa "bu davranış ne kadar
  çoksa o kadar zararlı" demektir.
- **Ortada (0 çizgisinde) toplanma:** o APK'larda bu özellik karara neredeyse hiç katkı vermiyor (çoğu zaman
  davranış hiç görülmemiştir, değer 0'dır). Noktaların ortada yığılıp yalnızca bir kısmının iki yana
  dağılması, özelliğin az sayıda APK için belirleyici olduğunu gösterir.
- `A__` tek ortam (A) davranışı, `D__` A ile B arasındaki fark (log1p(B) − log1p(A)) özelliğidir.
"""


# ---------------------------------------------------------------- ana akış
def run() -> Path:
    from sqlalchemy import text

    from ..config import ayarlar
    from ..dataset.manifest import Manifest
    from ..db.oturum import motor
    from ..model.egitim import shap_analizi
    from ..model.veri import veri_kur

    ay = ayarlar()
    cikti = ay.sonuc_dir / "rapor"
    cikti.mkdir(parents=True, exist_ok=True)
    manifest = pd.DataFrame([vars(s) for s in Manifest(ay.manifest_yolu).satirlar()])
    with motor().connect() as c:
        apk = pd.read_sql(text("SELECT sha256, etiket, aile, durum FROM apk"), c)
        kosular = pd.read_sql(
            text(
                "SELECT k.sha256, k.ortam, k.tekrar, k.durum, k.cpu_ort, k.ram_maks_mb, "
                "k.bitis - k.baslangic AS sure_sn FROM kosu k WHERE k.sure_hedef = :s"
            ),
            c,
            params={"s": ay.analiz_suresi},
        )
    sdk = sdk_ozeti(manifest)
    kaynak = kaynak_tablosu(manifest)
    tek = tekillik(manifest)
    apk_durum, kosu_durum, kaynak_kullanim = kosu_ozeti(kosular, apk)
    sdk.to_csv(cikti / "1_sdk.csv", index=False)
    kaynak.to_csv(cikti / "1_kaynak.csv")
    apk_durum.to_csv(cikti / "2_apk_durum.csv")
    kosu_durum.to_csv(cikti / "2_kosu_durum.csv")
    kaynak_kullanim.to_csv(cikti / "3_kaynak_kullanimi.csv")

    v = veri_kur()
    y, g = v.meta["y"].to_numpy(), v.meta["grup_id"].to_numpy()
    egri = egitim_egrileri(v.kume("A+D"), y, g, cikti)
    egri.to_csv(cikti / "4_egitim.csv", index=False)
    from ..model.egitim import modeller

    shap_metin = shap_analizi(v.kume("A+D"), y, clone(modeller()["LightGBM"]), cikti, "A+D")

    sensor_grafigi(cikti)
    aile_yolu = ay.sonuc_dir / "veri" / "funnel_by_family.csv"
    aile = (
        pd.read_csv(aile_yolu).to_markdown(index=False)
        if aile_yolu.exists()
        else "_`dfa veri-hunisi` çalıştırılmadı._"
    )
    metin = [
        f"# Rapor tabloları · kampanya: {ay.kampanya or 'v1'}\n",
        "## 1) Veri seti\n",
        "### Sınıf × kaynak\n",
        kaynak.to_markdown(),
        "\n### Paket adı tekilliği\n",
        pd.Series(tek).to_frame("sayi").to_markdown(),
        "\n### SDK sürümleri (0 = okunamadı, hariç)\n",
        sdk.to_markdown(index=False),
        "\n### Aile × aşama (veri hunisi)\n",
        aile,
        "\n## 2) Koşu durumu\n",
        "### APK durumu\n",
        apk_durum.to_markdown(),
        "\n### Koşular: ortam × tekrar × durum\n",
        "`basarili`: iki ortamda da tam süre izlendi · `eksik`: uygulama çöktü/yeniden başladı (modele girmez) · "
        "`basarisiz`: kurulamadı ya da ortam hatası.\n",
        kosu_durum.to_markdown(),
        "\n## 3) Ortam ve kaynak kullanımı\n",
        "### Ana bilgisayar\n",
        pd.Series(ana_bilgisayar()).to_frame("deger").to_markdown(),
        "\n### Emülatör yapılandırması\n",
        pd.Series(emulator_yapilandirmasi(ay)).to_frame("deger").to_markdown(),
        "\n### Koşu başına kaynak kullanımı (başarısızlar hariç)\n",
        kaynak_kullanim.to_markdown(),
        "\n## 4) Eğitim eğrileri ve süreler (A+D, tek gruplu bölme)\n",
        "![](egitim_egrileri.png)\n",
        "Ağaç modellerinde epoch yoktur; LightGBM'de her iterasyon bir ağaç ekler. Sabit bir sayı yerine test "
        "kaybının en düşük olduğu iterasyon raporlanmıştır.\n",
        egri.to_markdown(index=False),
        "\n## 5) Sensör ve konum gerçekçiliği (B)\n",
        "Literatürde emülatörün en bilinen izi sabit konum ve hareketsiz sensörlerdir. B ortamında her APK için "
        'SHA-256\'dan türetilen tohumla tekrarlanabilir bir "cepte yürüyen kullanıcı" senaryosu üretilir ve '
        "emülatör konsoluna gerçek zamanlı gönderilir (GPS saniyede bir, sensörler saniyede 5 kez). "
        "Sensör adları gerçek yonga adlarıdır (ör. LSM6DSO). A ortamında konum ve sensörler sabittir.\n",
        "![](sensor_senaryosu.png)\n",
        "\n## 6) SHAP\n",
        "![](shap_ozet.png)\n",
        SHAP_OKUMA,
        *shap_metin,
    ]
    yol = cikti / "rapor_tablolari.md"
    yol.write_text("\n".join(metin), encoding="utf-8")
    return yol

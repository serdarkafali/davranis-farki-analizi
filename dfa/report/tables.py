"""Rapor tabloları (`dfa rapor-tablolari`): hocanın istediği tabloları ve grafikleri tek yerde üretir.

Çıktı: `sonuclar/<kampanya>/rapor/`
  1) Veri seti: sınıf × kaynak sayıları, SDK istatistikleri (min/medyan/maks minSdk ve targetSdk),
     paket adı tekilliği, aile × aşama tablosu (veri hunisinden)
  2) Koşu durumu: kaç APK koştu / bitti / başarısız / kaldı; ortam başına koşu durumları
  3) Ortam ve kaynak kullanımı: ana bilgisayar (CPU, RAM), emülatör yapılandırması (Android sürümü, ABI,
     GPU modu, RAM, çekirdek, eş zamanlı emülatör sayısı), koşu süresi, CPU ve bellek kullanımı
  4) Eğitim eğrileri: LightGBM iterasyon başına eğitim/test kaybı (logloss) ve F1, en düşük test kaybının
     görüldüğü iterasyon; RandomForest ağaç sayısına göre F1; eğitim ve tahmin süreleri
  5) Standart grafikler (sızıntısız tahminlerle): ROC, PR, karışıklık matrisi, kalibrasyon; öğrenme eğrisi
  6) Erken durdurma ile sabit 400 iterasyonun karşılaştırılması
  7) B'deki sensör/GPS senaryosundan örnek
  8) SHAP özeti (A+D) ve grafiğin nasıl okunacağı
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
                "SELECT k.sha256, k.ortam, k.tekrar, k.durum, k.cpu_ort, k.ram_maks_mb, k.worker, k.emulator, "
                "k.olusturma, k.bitis - k.baslangic AS sure_sn FROM kosu k "
                "WHERE k.sure_hedef = :s AND k.tekrar < 90"  # 90 ve üstü: emu-test deneme koşuları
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
    shap_metin = [
        m.replace("## 9) SHAP (en etkili 20 özellik)", "### SHAP önem tablosu (en etkili 20 özellik)")
        for m in shap_metin
    ]
    lgbm = clone(modeller()["LightGBM"])
    oof = oof_grafikleri({k: v.kume(k) for k in ("A", "B", "A+D")}, y, g, lgbm, cikti)
    oof.to_csv(cikti / "5_oof.csv", index=False)
    oe = ogrenme_egrisi(v.kume("A+D"), y, g, lgbm, cikti)
    oe.to_csv(cikti / "6_ogrenme_egrisi.csv", index=False)
    ed_test, ed_secim = erken_durdurma(v.kume("A+D"), y, g)
    ed_test.to_csv(cikti / "7_erken_durdurma.csv", index=False)
    ed_secim.to_csv(cikti / "7_erken_durdurma_iterasyon.csv", index=False)
    apk_sure = apk_basina_sure(kosular)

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
        "`sure`: bir ortamın izleme süresi (hedef 180 sn). `cpu_ort_yuzde`: emülatör sürecinin ortalama CPU "
        "kullanımı, bir çekirdeğin yüzdesi olarak (200 ≈ 2 çekirdek tam dolu; emülatöre 2 çekirdek verildi). "
        "`ram_tepe`: emülatör sürecinin en yüksek belleği (misafir Android'e ayrılan 3 GB dahil).\n",
        kaynak_kullanim.to_markdown(),
        "\n### APK başına toplam süre (kurulum + A ve B eş zamanlı + kayıt, bir çiftte)\n",
        apk_sure.to_markdown(index=False),
        "\n## 4) Eğitim eğrileri ve süreler (A+D, tek gruplu bölme)\n",
        "![](egitim_egrileri.png)\n",
        "Ağaç modellerinde epoch yoktur; LightGBM'de her iterasyon bir ağaç ekler. Sabit bir sayı yerine test "
        "kaybının en düşük olduğu iterasyon raporlanmıştır.\n",
        egri.to_markdown(index=False),
        "\nSoldaki grafikte test kaybı bir noktadan sonra yükselir: model eğitim verisini ezberlemeye başlar "
        "(aşırı öğrenme). Bu yüzden sabit 400 iterasyon ile erken durdurma ayrıca karşılaştırıldı (bölüm 6). "
        "Tek bölmedeki test F1'i, 71 APK'lık tek bir test parçasına dayandığı için 5×5 çapraz doğrulama "
        "ortalamasından (bölüm 5) sapabilir. RandomForest'ta eğitim F1'inin 1'e yakın olması bu yöntemde "
        "beklenen bir durumdur (her ağaç eğitim verisini tam öğrenir); genelleme test eğrisiyle okunur.\n",
        "\n## 5) Standart model grafikleri (sızıntısız tahminler, gruplu 5 parça)\n",
        "Her APK yalnızca test parçasındayken aldığı tahminle çizilir.\n",
        oof.to_markdown(index=False),
        "\n![](roc_pr.png)\n",
        "- **ROC eğrisi:** eşik değiştikçe yakalama oranı (zararlıların ne kadarı bulundu) ve yanlış alarm "
        "oranı. Sol üst köşeye ne kadar yakınsa o kadar iyi; köşegen şans düzeyidir.\n"
        "- **PR eğrisi:** bulunan zararlıların ne kadarının gerçekten zararlı olduğu (kesinlik) ve ne kadarının "
        "bulunduğu (duyarlılık). Yatay noktalı çizgi şans düzeyidir.\n",
        "![](karisiklik.png)\n",
        "- **Karışıklık matrisi:** sol üst doğru iyi huylu, sağ alt doğru zararlı; sağ üst yanlış alarm, sol alt "
        "kaçırılan zararlı.\n",
        "![](kalibrasyon.png)\n",
        '- **Kalibrasyon:** model "%80 zararlı" dediğinde gerçekten yaklaşık %80\'i zararlı mı? Noktalı köşegene '
        "yakınlık iyi kalibrasyon demektir.\n",
        "\n### Öğrenme eğrisi (eğitim verisi büyüdükçe)\n",
        "![](ogrenme_egrisi.png)\n",
        oe.to_markdown(index=False),
        "\nTest eğrisi hâlâ yükseliyorsa daha fazla veri modeli iyileştirir; eğitim ile test arasındaki boşluk "
        "aşırı öğrenmenin büyüklüğünü gösterir.\n",
        "\n## 6) Erken durdurma (A+D, 5 tohum × 5 parça, aynı bölmeler)\n",
        "Erken durdurma: her eğitim parçasının %15'i iç doğrulama olarak ayrılır; doğrulama kaybı 30 iterasyon "
        "iyileşmezse eğitim durur. Test verisi iterasyon seçimine karışmaz.\n",
        ed_test.to_markdown(index=False),
        "\nSeçilen iterasyon sayısı (25 parça):\n",
        ed_secim.to_markdown(index=False),
        "\n## 7) Sensör ve konum gerçekçiliği (B)\n",
        "Literatürde emülatörün en bilinen izi sabit konum ve hareketsiz sensörlerdir. B ortamında her APK için "
        'SHA-256\'dan türetilen tohumla tekrarlanabilir bir "cepte yürüyen kullanıcı" senaryosu üretilir ve '
        "emülatör konsoluna gerçek zamanlı gönderilir (GPS saniyede bir, sensörler saniyede 5 kez). "
        "Sensör adları gerçek yonga adlarıdır (ör. LSM6DSO). A ortamında konum ve sensörler sabittir.\n",
        "![](sensor_senaryosu.png)\n",
        "\n## 8) SHAP\n",
        "![](shap_ozet.png)\n",
        SHAP_OKUMA,
        *shap_metin,
    ]
    yol = cikti / "rapor_tablolari.md"
    yol.write_text("\n".join(metin), encoding="utf-8")
    return yol


# ---------------------------------------------------------------- 7) standart model grafikleri
def oof_grafikleri(
    kumeler: dict[str, pd.DataFrame], y: np.ndarray, g: np.ndarray, model, cikti: Path
) -> pd.DataFrame:
    """Her örneğin yalnızca test parçasındayken aldığı tahminlerle (sızıntısız) ROC, PR, karışıklık matrisi
    ve kalibrasyon grafikleri. Tek bölme (tohum 1, 5 parça, gruplu)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.calibration import calibration_curve
    from sklearn.metrics import (
        ConfusionMatrixDisplay,
        average_precision_score,
        confusion_matrix,
        precision_recall_curve,
        roc_auc_score,
        roc_curve,
    )

    from ..model.evaluation import out_of_fold

    sonuc, oof = [], {}
    for ad, X in kumeler.items():
        pred, proba = out_of_fold(X, y, g, model)
        oof[ad] = (pred, proba)
        sonuc.append(
            {
                "kume": ad,
                "roc_auc": roc_auc_score(y, proba),
                "pr_auc": average_precision_score(y, proba),
                "f1": f1_score(y, pred),
            }
        )

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.5))
    for ad, (_, p) in oof.items():
        fpr, tpr, _ = roc_curve(y, p)
        a1.plot(fpr, tpr, label=f"{ad} (AUC {roc_auc_score(y, p):.3f})")
        pr, rc, _ = precision_recall_curve(y, p)
        a2.plot(rc, pr, label=f"{ad} (AP {average_precision_score(y, p):.3f})")
    a1.plot([0, 1], [0, 1], "k:", lw=0.8)
    a1.set(title="ROC eğrisi", xlabel="Yanlış alarm oranı (FPR)", ylabel="Yakalama oranı (TPR)")
    a2.axhline(y.mean(), color="k", ls=":", lw=0.8)
    a2.set(
        title="Kesinlik–duyarlılık (PR) eğrisi", xlabel="Duyarlılık (recall)", ylabel="Kesinlik (precision)"
    )
    a1.legend(fontsize=8)
    a2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(cikti / "roc_pr.png", dpi=150)
    plt.close(fig)

    son = list(oof)[-1]
    fig, axes = plt.subplots(1, len(oof), figsize=(4.2 * len(oof), 3.8))
    for ax, (ad, (pred, _)) in zip(np.atleast_1d(axes), oof.items(), strict=True):
        ConfusionMatrixDisplay(confusion_matrix(y, pred), display_labels=["iyi", "zararlı"]).plot(
            ax=ax, colorbar=False, cmap="Blues"
        )
        ax.set_title(f"Karışıklık matrisi: {ad}")
    fig.tight_layout()
    fig.savefig(cikti / "karisiklik.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    for ad, (_, p) in oof.items():
        dogru, tahmin = calibration_curve(y, p, n_bins=10, strategy="quantile")
        ax.plot(tahmin, dogru, "o-", label=ad)
    ax.plot([0, 1], [0, 1], "k:", lw=0.8, label="Mükemmel kalibrasyon")
    ax.set(
        title="Kalibrasyon: tahmin edilen olasılık vs gerçek oran",
        xlabel="Ortalama tahmin olasılığı",
        ylabel="Gerçekte zararlı oranı",
    )
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(cikti / "kalibrasyon.png", dpi=150)
    plt.close(fig)
    log.info("OOF grafikleri: son küme %s", son)
    return pd.DataFrame(sonuc).round(4)


def ogrenme_egrisi(
    X: pd.DataFrame, y: np.ndarray, g: np.ndarray, model, cikti: Path, seed: int = 1
) -> pd.DataFrame:
    """Eğitim kümesi büyüdükçe eğitim ve test F1 (gruplu 5 parça; eğitim gruplarının bir kısmı kullanılır).

    Eğitim ve test eğrisi birbirine yaklaşıyorsa daha fazla veri az kazandırır; aralarında büyük boşluk ve
    yükselen test eğrisi varsa daha fazla veri işe yarar.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rng = np.random.default_rng(seed)
    oranlar = [0.1, 0.2, 0.4, 0.6, 0.8, 1.0]
    satirlar = []
    for tr, te in StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed).split(X, y, g):
        gruplar = np.unique(g[tr])
        rng.shuffle(gruplar)
        for oran in oranlar:
            secili = set(gruplar[: max(2, int(len(gruplar) * oran))])
            alt = tr[np.isin(g[tr], list(secili))]
            if len(np.unique(y[alt])) < 2:
                continue
            m = clone(model).fit(X.iloc[alt], y[alt])
            satirlar.append(
                {
                    "oran": oran,
                    "egitim_apk": len(alt),
                    "egitim_f1": f1_score(y[alt], m.predict(X.iloc[alt])),
                    "test_f1": f1_score(y[te], m.predict(X.iloc[te])),
                }
            )
    df = (
        pd.DataFrame(satirlar)
        .groupby("oran")
        .agg(
            egitim_apk=("egitim_apk", "mean"),
            egitim_f1=("egitim_f1", "mean"),
            egitim_std=("egitim_f1", "std"),
            test_f1=("test_f1", "mean"),
            test_std=("test_f1", "std"),
        )
        .reset_index()
    )
    fig, ax = plt.subplots(figsize=(6, 4.2))
    ax.errorbar(df.egitim_apk, df.egitim_f1, yerr=df.egitim_std, fmt="s--", label="Eğitim F1", capsize=3)
    ax.errorbar(df.egitim_apk, df.test_f1, yerr=df.test_std, fmt="o-", label="Test F1", capsize=3)
    ax.set(title="Öğrenme eğrisi: eğitim verisi büyüdükçe F1", xlabel="Eğitimdeki APK sayısı", ylabel="F1")
    ax.legend()
    fig.tight_layout()
    fig.savefig(cikti / "ogrenme_egrisi.png", dpi=150)
    plt.close(fig)
    return df.round(4)


class ErkenDurduranLGBM:
    """LightGBM + erken durdurma: eğitim verisinin %15'i iç doğrulama ayrılır, doğrulama kaybı 30 iterasyon
    iyileşmezse durulur. Test verisi bu seçime hiç karışmaz (sızıntı yok). sklearn `clone` ile uyumludur."""

    def __init__(self, en_fazla: int = 1000, sabir: int = 30, ic_oran: float = 0.15, random_state: int = 1):
        self.en_fazla = en_fazla
        self.sabir = sabir
        self.ic_oran = ic_oran
        self.random_state = random_state

    def get_params(self, deep: bool = True) -> dict:
        return {
            "en_fazla": self.en_fazla,
            "sabir": self.sabir,
            "ic_oran": self.ic_oran,
            "random_state": self.random_state,
        }

    def set_params(self, **p):
        for k, v in p.items():
            setattr(self, k, v)
        return self

    def fit(self, X, y):
        import lightgbm as lgbm
        from sklearn.model_selection import StratifiedShuffleSplit

        tr, va = next(
            StratifiedShuffleSplit(1, test_size=self.ic_oran, random_state=self.random_state).split(X, y)
        )
        self.model_ = lgbm.LGBMClassifier(
            n_estimators=self.en_fazla,
            learning_rate=0.05,
            num_leaves=31,
            subsample=0.9,
            colsample_bytree=0.7,
            class_weight="balanced",
            verbose=-1,
            random_state=self.random_state,
        )
        self.model_.fit(
            X.iloc[tr],
            y[tr],
            eval_set=[(X.iloc[va], y[va])],
            eval_metric="binary_logloss",
            callbacks=[lgbm.early_stopping(self.sabir, verbose=False)],
        )
        self.best_iteration_ = int(self.model_.best_iteration_ or self.en_fazla)
        self.classes_ = self.model_.classes_
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(X, num_iteration=self.best_iteration_)

    def predict(self, X):
        return self.model_.predict(X, num_iteration=self.best_iteration_)


def erken_durdurma(
    X: pd.DataFrame, y: np.ndarray, g: np.ndarray, seeds=(1, 2, 3, 4, 5)
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sabit 400 iterasyon ile erken durdurmalı LightGBM aynı bölmelerde; seçilen iterasyon sayıları."""
    from ..model.egitim import modeller
    from ..model.evaluation import corrected_resampled_ttest, repeated_group_cv

    sabit = repeated_group_cv(X, y, g, clone(modeller()["LightGBM"]), seeds=seeds)
    erken = repeated_group_cv(X, y, g, ErkenDurduranLGBM(), seeds=seeds)
    iterasyon = []
    for seed in seeds:
        for tr, _ in StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed).split(X, y, g):
            iterasyon.append(ErkenDurduranLGBM().fit(X.iloc[tr], y[tr]).best_iteration_)
    testler = []
    for m in ("f1", "mcc", "pr_auc", "roc_auc"):
        t = corrected_resampled_ttest(sabit, erken, m)
        testler.append(
            {
                "metrik": m,
                "sabit_400": t.mean_a,
                "erken_durdurma": t.mean_b,
                "fark": t.mean_diff,
                "ci95_alt": t.ci_low,
                "ci95_ust": t.ci_high,
                "p": t.p_value,
            }
        )
    it = pd.Series(iterasyon)
    secim = pd.DataFrame(
        [
            {
                "parca": len(it),
                "min": int(it.min()),
                "medyan": float(it.median()),
                "maks": int(it.max()),
                "ort_egitim_sn_sabit": sabit.table.fit_seconds.mean(),
                "ort_egitim_sn_erken": erken.table.fit_seconds.mean(),
            }
        ]
    )
    return pd.DataFrame(testler).round(4), secim.round(3)


def apk_basina_sure(kosular: pd.DataFrame) -> pd.DataFrame:
    """Bir APK'nın bir çiftte toplam süresi (kurulum + iki ortam + kayıt): aynı çiftin art arda iki kaydı
    arasındaki süre. 30 dakikadan uzun boşluklar (durdurma, gece) hariç."""
    k = kosular.dropna(subset=["olusturma"]).copy()
    k["cift"] = [f"{str(w).split('#')[0]}#{e}" for w, e in zip(k["worker"], k["emulator"], strict=True)]
    sureler = []
    for _, gk in k[k.ortam == "A"].groupby("cift"):
        t = pd.to_datetime(gk["olusturma"]).sort_values().diff().dt.total_seconds().dropna()
        sureler.extend(t[(t > 60) & (t < 1800)].tolist())
    s = pd.Series(sureler)
    return pd.DataFrame(
        [
            {
                "olcum": len(s),
                "ortalama_sn": round(s.mean(), 1) if len(s) else None,
                "medyan_sn": round(s.median(), 1) if len(s) else None,
            }
        ]
    )

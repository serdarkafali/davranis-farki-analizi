"""Komut satiri: butun asamalar tek bir giris noktasindan calisir.

Ornekler:
  python -m dfa veri-indir                 # .env'deki hedeflere gore zararli + iyi huylu indir
  python -m dfa veri-indir --sadece iyi    # sadece F-Droid
  python -m dfa veri-ozet                  # kac APK var, aile dagilimi, uyumsuzluk nedenleri
"""

from __future__ import annotations

import logging
from collections import Counter

import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

from .config import ayarlar

app = typer.Typer(
    add_completion=False,
    help="BMT440 - Farkli analiz ortamlarinda davranis farki analizi",
    pretty_exceptions_show_locals=False,  # hata çıktısı değişken değerlerini (API anahtarları) göstermesin
)
konsol = Console()


@app.callback()
def _baslangic() -> None:
    """BMT440 - Farkli analiz ortamlarinda davranis farki analizi"""
    from .konsol import donmayi_kapat

    donmayi_kapat()


def _log_ayarla(ayrinti: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if ayrinti else logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(console=konsol, show_path=False)],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


@app.command("veri-indir")
def veri_indir(
    zararli: int = typer.Option(None, help="Hedef uyumlu zararli sayisi (varsayilan: .env HEDEF_ZARARLI)"),
    iyi: int = typer.Option(None, help="Hedef uyumlu iyi huylu sayisi (varsayilan: .env HEDEF_IYI)"),
    sadece: str = typer.Option("", help="'zararli' veya 'iyi' yazilirsa sadece o indirilir"),
    ayrinti: bool = typer.Option(False, "--ayrinti", help="Ayrintili log"),
):
    """APK'lari otomatik indirir. Yarida kesilirse tekrar calistirin; kaldigi yerden devam eder."""
    _log_ayarla(ayrinti)
    ay = ayarlar()
    if sadece in ("", "iyi"):
        from .dataset import fdroid

        fdroid.topla(ay, iyi or ay.hedef_iyi)
    if sadece in ("", "zararli"):
        from .dataset import malwarebazaar

        malwarebazaar.topla(ay, zararli or ay.hedef_zararli)
    veri_ozet()


@app.command("apkpure-indir")
def apkpure_indir(
    hedef: int = typer.Option(150, help="Bu kaynaktan hedef uyumlu iyi huylu APK sayisi"),
    is_parcacigi: int = typer.Option(1, help="Es zamanli indirme sayisi (1 = nazik)"),
    bekleme: float = typer.Option(4.0, help="Her istekten once beklenecek saniye (rastgele +%50)"),
    sogutma: float = typer.Option(180.0, help="403/429 gelince herkesin bekleyecegi saniye"),
    ayrinti: bool = typer.Option(False, "--ayrinti", help="Ayrintili log"),
):
    """APKPure'dan (ikinci iyi huylu kaynak) duz APK indirir; VirusTotal ile kontrol eder. Kaldigi yerden devam eder."""
    _log_ayarla(ayrinti)
    from .dataset import apkpure

    apkpure.topla(ayarlar(), hedef, is_parcacigi, bekleme, sogutma)
    veri_ozet()


@app.command("ice-aktar")
def ice_aktar(
    klasor: str = typer.Argument(..., help="*.apk dosyalarinin bulundugu klasor"),
    kaynak: str = typer.Option("manuel", help="Manifestte yazilacak kaynak adi (ornek: apkeep)"),
):
    """Elle ya da apkeep ile indirilmis iyi huylu APK'lari ayni hattan (uyumluluk + VirusTotal) gecirir."""
    from pathlib import Path

    from .dataset import apkpure

    yol = Path(klasor)
    if not yol.is_dir():
        raise typer.BadParameter(f"klasor bulunamadi: {klasor}")
    sonuc = apkpure.klasorden_aktar(ayarlar(), yol, kaynak)
    typer.echo(f"Sonuc: {sonuc}")


@app.command("vt-kontrol")
def vt_kontrol(
    sinir: int = typer.Option(0, help="En fazla kac APK sorgulansin (0 = hepsi; gunluk kota 500)"),
):
    """Manifestteki iyi huylu APK'larin VirusTotal durumunu doldurur (yalniz SHA-256 sorgulanir)."""
    from .dataset.manifest import Manifest
    from .dataset.virustotal import VtIstemci, VtKotaAsildi

    ay = ayarlar()
    if not ay.vt_api_key:
        raise typer.BadParameter("VT_API_KEY .env icinde tanimli degil")
    m = Manifest(ay.manifest_ham_yolu)
    vt = VtIstemci(ay.vt_api_key, onbellek=ay.vt_onbellek_yolu)
    bekleyen = [s for s in m.satirlar() if s.etiket == "iyi" and s.uyumlu and not s.vt_durum]
    if sinir:
        bekleyen = bekleyen[:sinir]
    typer.echo(f"{len(bekleyen)} APK sorgulanacak (dakikada ~4; durdurulursa kaldigi yerden devam eder)")
    try:
        for s in bekleyen:
            r = vt.sorgula(s.sha256)
            m.guncelle(s.sha256, vt_durum=r.durum, vt_kotu=r.kotu)
    except VtKotaAsildi as e:
        typer.echo(f"Durdu: {e}. Yarin tekrar calistirin.")


@app.command("v2-sec")
def v2_sec(
    tohum: int = typer.Option(2026, help="Deterministik secim tohumu"),
    aile_tavani: int = typer.Option(0, help="Zararlilarda aile basina en fazla APK (0 = sinirsiz)"),
    dengele: bool = typer.Option(True, "--dengele/--dengeleme", help="Iyi ve zararli sayilarini esitle"),
    vt_bilinmiyor_kabul: bool = typer.Option(False, help="VirusTotal'in tanimadigi APK'lari kabul et"),
    en_fazla: int = typer.Option(0, help="Her siniftan en fazla kac APK (0 = sinirsiz)"),
    kaynak: str = typer.Option(
        "",
        help="Secimin yapilacagi manifest (bos = ham manifest). Ornek: data/manifest_v2.csv -> v2'nin alt kumesi",
    ),
):
    """Ham manifestten v2 analiz kumesini secer (paket basina 1 APK, esit sinif, VT temiz). KAMPANYA=v2 gerekir."""
    from .dataset.manifest import Manifest
    from .dataset.secim import manifeste_yaz, sec

    ay = ayarlar()
    if not ay.kampanya:
        raise typer.BadParameter("Once .env icine KAMPANYA=v2 yazin (v1 manifestinin uzerine yazilmasin)")
    from pathlib import Path

    kaynak_yol = Path(kaynak) if kaynak else ay.manifest_ham_yolu
    if not kaynak_yol.exists():
        raise typer.BadParameter(f"manifest bulunamadi: {kaynak_yol}")
    if kaynak_yol.resolve() == ay.manifest_yolu.resolve():
        raise typer.BadParameter("kaynak ile hedef manifest ayni olamaz; KAMPANYA'yi degistirin")
    ham = Manifest(kaynak_yol).satirlar()
    from .dataset.kod import kod_ozetleri

    typer.echo("Kod kopyalari araniyor (ilk seferde birkac dakika surer)...")
    ozetler = kod_ozetleri([s for s in ham if s.uyumlu], ay.data_dir, ay.onbellek_dir / "kod_ozeti.json")
    secilen, oz = sec(
        ham,
        tohum=tohum,
        dengele=dengele,
        aile_tavani=aile_tavani,
        vt_bilinmiyor_kabul=vt_bilinmiyor_kabul,
        en_fazla_her_sinif=en_fazla,
        kod_ozetleri=ozetler,
    )
    hedef_yol = ay.manifest_yolu
    if hedef_yol.exists():
        hedef_yol.rename(hedef_yol.with_suffix(".csv.eski"))
    manifeste_yaz(secilen, Manifest(hedef_yol))
    typer.echo(
        f"Aday (uyumlu): {oz.adaylar} | paket tekrari elenen: {oz.paket_tekrari_elenen} | "
        f"kod kopyasi elenen: {oz.kod_kopyasi_elenen} | "
        f"VT elenen: {oz.vt_elenen} | aile tavani elenen: {oz.aile_tavani_elenen} | denge elenen: {oz.dengeleme_elenen}"
    )
    typer.echo(f"SECILEN: {oz.secilen}  | iyi kaynaklari: {oz.iyi_kaynaklar}")
    typer.echo(f"En kalabalik zararli aileler: {oz.zararli_aileler}")
    typer.echo(f"Yazildi: {hedef_yol}")


@app.command("veri-ozet")
def veri_ozet():
    """Indirilen (ham) veri setinin ozetini gosterir. Secilmis v2 kumesi icin `v2-sec` ciktisina bakin."""
    from .dataset.manifest import Manifest

    m = Manifest(ayarlar().manifest_ham_yolu)
    satirlar = m.satirlar()
    t = Table(title="Veri seti ozeti")
    for k in ("Etiket", "Toplam", "Uyumlu", "Internet izni olan (uyumlu)"):
        t.add_column(k)
    for etiket in ("zararli", "iyi"):
        s = [x for x in satirlar if x.etiket == etiket]
        t.add_row(
            etiket,
            str(len(s)),
            str(sum(x.uyumlu for x in s)),
            str(sum(1 for x in s if x.uyumlu and x.internet_izni)),
        )
    konsol.print(t)

    aileler = Table(title="Zararli aile dagilimi (uyumlu, ilk 15)")
    aileler.add_column("Aile")
    aileler.add_column("Sayi")
    for aile, n in list(m.aile_sayilari().items())[:15]:
        aileler.add_row(aile, str(n))
    konsol.print(aileler)

    nedenler = Counter(x.uyumsuzluk_nedeni.split(":")[0] for x in satirlar if not x.uyumlu)
    if nedenler:
        konsol.print("[bold]Uyumsuzluk nedenleri:[/bold]", dict(nedenler.most_common(5)))


# ============================== Backend / veritabanı ==============================
@app.command("db-kur")
def db_kur():
    """Tabloları oluşturur ve manifest.csv'deki uyumlu APK'ları kuyruğa ekler."""
    _log_ayarla(False)
    from .db.yukle import manifesti_yukle

    yeni, toplam = manifesti_yukle()
    konsol.print(f"[green]Kuyruk hazır:[/green] {yeni} yeni APK eklendi (toplam uyumlu {toplam}).")


@app.command("durum")
def durum():
    """Kuyruk ve koşu durumunu özetler (panel: http://localhost:8000)."""
    from sqlalchemy import text

    from .db.oturum import motor

    with motor().connect() as c:
        apk = c.execute(text("SELECT durum, count(*) FROM apk GROUP BY durum ORDER BY 1")).all()
        kosu = c.execute(
            text(
                "SELECT tekrar, ortam, durum, count(*) FROM kosu WHERE tekrar<90 GROUP BY 1,2,3 ORDER BY 1,2,3"
            )
        ).all()
    t = Table(title="APK kuyruğu")
    t.add_column("Durum")
    t.add_column("Sayı")
    for d, n in apk:
        t.add_row(d, str(n))
    konsol.print(t)
    t2 = Table(title="Koşular")
    for k in ("Tur", "Ortam", "Durum", "Sayı"):
        t2.add_column(k)
    for r, o, d, n in kosu:
        t2.add_row(str(r + 1), o, d, str(n))
    konsol.print(t2)


# ============================== Emülatör ==============================
@app.command("kuyruk-sifirla")
def kuyruk_sifirla(
    sensor_hatali: bool = typer.Option(
        False,
        "--sensor-hatali",
        help="B'de sensör senaryosu yarıda kesilmiş APK'ları da yeniden koşulmak üzere kuyruğa al",
    ),
):
    """Yarım kalan ('isleniyor') APK'ları kuyruğa geri sarar. Analiz çalışmıyorken kullanın."""
    from .db.oturum import sensor_hatalilari_kuyruga_al, yarim_kalanlari_geri_sar

    konsol.print(f"{yarim_kalanlari_geri_sar()} yarım kalan APK geri sarıldı.")
    if sensor_hatali:
        konsol.print(
            f"{sensor_hatalilari_kuyruga_al()} sensör hatalı APK yeniden koşulmak üzere kuyruğa alındı."
        )


@app.command("emu-hazirla")
def emu_hazirla(
    cift: int = typer.Option(None, help="Kaç çift için hazırlansın (varsayılan: .env CIFT_SAYISI)"),
):
    """Tek seferlik: her emülatör için AVD oluşturur, temiz_A ve temiz_B snapshot'larını kaydeder
    (AVD başına ~3 dk). Hazır olanları atlar; çift sayısını artırınca sadece yenileri kurar."""
    _log_ayarla(False)
    from .emulator.yonetici import snapshotlari_hazirla

    snapshotlari_hazirla(cift or ayarlar().cift_sayisi)
    konsol.print("[green]Snapshot'lar hazır.[/green] Sonraki adım: python -m dfa emu-test")


@app.command("emu-test")
def emu_test(
    sure: int = typer.Option(30, help="Test analizi süresi (sn)"),
    strace_yok: bool = typer.Option(False, "--strace-yok", help="Hata ayıklama: strace olmadan dene"),
):
    """Bir çift emülatör açıp kuyruktaki ilk iyi huylu APK ile kısa bir A/B analizi yapar (duman testi)."""
    _log_ayarla(False)
    from .emulator import kosucu

    kosucu.STRACE_KAPALI = bool(strace_yok)
    import time

    from sqlalchemy import select

    from .db.modeller import Apk
    from .db.oturum import oturum
    from .emulator.worker import _emulatorleri_ac, _kapat, apk_hazirla, cift_analiz

    with oturum() as s:
        apk = s.scalars(select(Apk).where(Apk.etiket == "iyi", Apk.internet_izni.is_(True)).limit(1)).first()
    if apk is None:
        raise SystemExit("Kuyrukta APK yok. Önce: python -m dfa db-kur")
    gecici = ayarlar().data_dir / "tmp" / "test"
    gecici.mkdir(parents=True, exist_ok=True)
    a, b = _emulatorleri_ac(0)
    try:
        t0 = time.time()
        sa, sb = cift_analiz(a, b, apk, apk_hazirla(apk, gecici), sure=sure, tekrar=99)
        for sonuc in (sa, sb):
            konsol.print(
                f"Ortam {sonuc.ortam}: durum={sonuc.durum} frida_olay={sonuc.olay_sayisi} "
                f"strace_satir={sonuc.strace_satir} uygulama_oldu_sn={sonuc.pid_olu_sn} "
                f"cpu={sonuc.cpu_ort:.0f}% ram={sonuc.ram_maks_mb:.0f}MB "
                f"hata={sonuc.hata or '-'} notlar={sonuc.notlar}"
            )
        konsol.print(f"Toplam süre: {time.time() - t0:.0f} sn. Kayıtlar: {sa.ham_dizin}")
    finally:
        _kapat(a, b)


@app.command("karsilastir")
def karsilastir(
    sha: str = typer.Option("ea832ffd", help="Analiz edilecek APK'nın SHA-256'sının başı"),
    sure: int = typer.Option(180, help="Analiz süresi (sn)"),
    pencereli: bool = typer.Option(True, help="Emülatör pencerelerini göster"),
):
    """Tek APK için A/B analizi: iki ortamda eş zamanlı çalıştırır, ardından A ile B'yi karşılaştıran tablolar basar."""
    import os
    import threading
    import time
    from pathlib import Path

    from rich.progress import BarColumn, Progress, TimeRemainingColumn
    from sqlalchemy import select

    if pencereli:
        os.environ["EMU_PENCERELI"] = "1"
        ayarlar.cache_clear()
    _log_ayarla(False)
    from .db.modeller import Apk
    from .db.oturum import oturum
    from .emulator.worker import _emulatorleri_ac, _kapat, apk_hazirla, cift_analiz
    from .ozellik.cikarim import kosu_ozellik

    with oturum() as s:
        apk = s.scalars(select(Apk).where(Apk.sha256.like(f"{sha.lower()}%")).limit(1)).first()
        if apk is None:
            raise SystemExit(f"{sha} ile başlayan APK bulunamadı.")
        s.expunge(apk)
    konsol.rule("[bold]A/B karşılaştırmalı dinamik analiz")
    konsol.print(f"APK : [bold]{apk.paket}[/bold]  ({apk.etiket}, aile: {apk.aile})")
    konsol.print(f"SHA : {apk.sha256}")
    konsol.print(f"Süre: {sure} sn · Monkey seed: {int(apk.sha256[:8], 16) % (2**31 - 1)} (iki ortamda aynı)")
    konsol.print("Sol pencere Ortam A (sade emülatör), sağ pencere Ortam B (gerçek telefon gibi).\n")
    gecici = ayarlar().data_dir / "tmp" / "tekil"
    gecici.mkdir(parents=True, exist_ok=True)
    a, b = _emulatorleri_ac(0)
    sonuc: dict = {}
    try:
        yol = apk_hazirla(apk, gecici)
        is_ = threading.Thread(
            target=lambda: sonuc.update(
                zip("AB", cift_analiz(a, b, apk, yol, sure=sure, tekrar=98), strict=True)
            )
        )
        t0 = time.time()
        is_.start()
        with Progress(
            "[progress.description]{task.description}", BarColumn(), TimeRemainingColumn(), console=konsol
        ) as pr:
            g = pr.add_task("Hazırlık (snapshot, kurulum, Frida)...", total=sure)
            while is_.is_alive():
                time.sleep(1)
                pr.update(
                    g,
                    completed=min(sure, max(0, time.time() - t0 - 25)),
                    description="Analiz sürüyor: Monkey dokunuyor, Frida + strace kaydediyor"
                    if time.time() - t0 > 25
                    else "Hazırlık (snapshot, kurulum, Frida)...",
                )
            pr.update(g, completed=sure, description="Bitti")
    finally:
        _kapat(a, b)
    if "A" not in sonuc:
        raise SystemExit("Analiz tamamlanamadı; yukarıdaki hata satırlarına bak.")
    sa, sb = sonuc["A"], sonuc["B"]
    oa, ob = kosu_ozellik(sa.ham_dizin), kosu_ozellik(sb.ham_dizin)

    t = Table(title="Genel karşılaştırma")
    for c in ("", "Ortam A", "Ortam B"):
        t.add_column(c)
    t.add_row("Durum", sa.durum, sb.durum)
    t.add_row("Frida olayı", str(sa.olay_sayisi), str(sb.olay_sayisi))
    t.add_row("strace satırı", str(sa.strace_satir), str(sb.strace_satir))
    t.add_row("Uygulama kapandı (sn)", str(sa.pid_olu_sn), str(sb.pid_olu_sn))
    t.add_row(
        "CPU ort. / RAM maks",
        f"%{sa.cpu_ort:.0f} / {sa.ram_maks_mb:.0f} MB",
        f"%{sb.cpu_ort:.0f} / {sb.ram_maks_mb:.0f} MB",
    )
    konsol.print(t)

    api_a, api_b = Counter(oa.get("api", {})), Counter(ob.get("api", {}))
    t = Table(title="Hassas API çağrıları (Frida)")
    for c in ("API", "A", "B", "Fark"):
        t.add_column(c)
    for k in sorted(set(api_a) | set(api_b), key=lambda k: -abs(api_b[k] - api_a[k]))[:15]:
        t.add_row(k, str(api_a[k]), str(api_b[k]), f"{api_b[k] - api_a[k]:+d}")
    konsol.print(t)

    kon_a, kon_b = Counter(oa.get("kontrol", {})), Counter(ob.get("kontrol", {}))
    if kon_a or kon_b:
        t = Table(title="Ortam kontrolleri (uygulama emülatörü sorguluyor mu?)")
        for c in ("Kontrol", "A", "B"):
            t.add_column(c)
        for k in sorted(set(kon_a) | set(kon_b), key=lambda k: -(kon_a[k] + kon_b[k]))[:10]:
            t.add_row(k, str(kon_a[k]), str(kon_b[k]))
        konsol.print(t)

    sc_a, sc_b = Counter(oa.get("sc", {})), Counter(ob.get("sc", {}))
    t = Table(title="Sistem çağrıları (strace), en çok farklananlar")
    for c in ("Çağrı", "A", "B", "Fark"):
        t.add_column(c)
    for k in sorted(set(sc_a) | set(sc_b), key=lambda k: -abs(sc_b[k] - sc_a[k]))[:10]:
        t.add_row(k, str(sc_a[k]), str(sc_b[k]), f"{sc_b[k] - sc_a[k]:+d}")
    konsol.print(t)

    ag_a, ag_b = oa.get("ag", {}), ob.get("ag", {})
    t = Table(title="Ağ (Frida seviyesi)")
    for c in ("", "A", "B"):
        t.add_column(c)
    for k in ("dns_sayi", "connect_sayi", "url_sayi", "gonderilen_bayt"):
        t.add_row(k, str(ag_a.get(k, 0)), str(ag_b.get(k, 0)))
    konsol.print(t)

    sadece_b = sorted(k for k in api_b if api_b[k] and not api_a[k])
    sadece_a = sorted(k for k in api_a if api_a[k] and not api_b[k])
    konsol.print(f"[bold]Sadece B'de görülen davranış ({len(sadece_b)}):[/bold] {', '.join(sadece_b) or '-'}")
    konsol.print(f"[bold]Sadece A'da görülen davranış ({len(sadece_a)}):[/bold] {', '.join(sadece_a) or '-'}")
    konsol.print(f"\nHam kayıtlar: {Path(sa.ham_dizin).parent}")


@app.command("calistir")
def calistir(
    cift: int = typer.Option(None, help="Paralel emülatör çifti sayısı (varsayılan: .env CIFT_SAYISI)"),
    tur: int = typer.Option(
        0, help="Bütün APK'ları sırayla kaç tur koş (ör. 3: önce hepsi 1 kez, sonra 2., sonra 3. kez)"
    ),
):
    """Toplu analiz: her çift için ayrı bir worker süreci açar. Ctrl+C ile güvenle durur, kaldığı yerden devam eder."""
    from .db.oturum import (
        bekleyen_sayisi,
        cok_turlu_mu,
        eksik_turlari_kuyruga_al,
        turu_bitenleri_kapat,
        yarim_kalanlari_geri_sar,
    )
    from .emulator.guvenlik import on_kontrol

    on_kontrol()  # yalıtım doğrulanmadan hiçbir zararlı çalıştırılmaz
    ay = ayarlar()
    n = cift or ay.cift_sayisi
    geri = yarim_kalanlari_geri_sar(ay.worker_adi)
    if geri:
        konsol.print(f"[yellow]Önceki durdurmadan yarım kalan {geri} APK kuyruğa geri sarıldı.[/yellow]")
    if not tur:
        if ay.tekrar_sayisi == 1 and cok_turlu_mu():
            raise typer.BadParameter("bu kampanya tur tur koşuluyor; `calistir --tur 3` kullanın")
        _workerlari_calistir(n)
        return
    import os

    for t in range(1, tur + 1):
        turu_bitenleri_kapat(t, ay.analiz_suresi)  # önce: sonraki turu bekleyenler bu turda koşulmasın
        eksik_turlari_kuyruga_al(t, ay.analiz_suresi)
        kalan = bekleyen_sayisi()
        if not kalan:
            konsol.print(f"[green]Tur {t}/{tur} zaten tamam.[/green]")
            continue
        konsol.print(f"[bold]Tur {t}/{tur}: {kalan} APK koşulacak.[/bold]")
        os.environ["TEKRAR_SAYISI"] = str(t)  # worker süreçleri bu değeri okur; biten tekrarlar atlanır
        _workerlari_calistir(n)
        if bekleyen_sayisi():
            konsol.print("Durduruldu. Aynı komut kaldığı yerden devam eder.")
            return


def _workerlari_calistir(n: int) -> None:
    import multiprocessing as mp
    import time

    from .emulator.worker import worker_dongusu

    konsol.print(f"{n} emülatör çifti başlatılıyor ({2 * n} emülatör). Panel: http://localhost:8000")
    surecler = [mp.Process(target=worker_dongusu, args=(i,), name=f"cift{i}") for i in range(n)]
    for p in surecler:
        p.start()
        time.sleep(20)  # emülatörler aynı anda açılıp diski boğmasın
    for p in surecler:
        p.join()


@app.command("guvenlik-kontrol")
def guvenlik_kontrol():
    """Zararlının emülatörden çıkamadığını SINAR: bilgisayar ayarları + emülatörün içinden sızma denemeleri.
    Zararlı çalıştırmaz. Bir emülatör açar (analiz çalışmıyorken kullanın)."""
    _log_ayarla(False)
    from .emulator.guvenlik import bilgisayari_denetle, cikis_engelini_dene, emulatoru_denetle
    from .emulator.worker import _kapat
    from .emulator.yonetici import baslat, cift_portlari

    sonuc = bilgisayari_denetle()
    emu = baslat(cift_portlari(0)[0], "A")
    try:
        sonuc += emulatoru_denetle(emu.adb)
        if all(d.gecti for d in sonuc):  # ikinci katman ancak ilk katmanlar tamamken sınanır
            sonuc.append(cikis_engelini_dene(emu.adb))
    finally:
        _kapat(emu)
    t = Table(title="Güvenlik denetimi")
    for k in ("Sonuç", "Denetim", "Ayrıntı"):
        t.add_column(k)
    for d in sonuc:
        t.add_row("[green]GEÇTİ[/green]" if d.gecti else "[red]KALDI[/red]", d.ad, d.aciklama)
    konsol.print(t)
    if any(d.zorunlu and not d.gecti for d in sonuc):
        konsol.print("[red]Zararlı ÇALIŞTIRMAYIN: yukarıdaki KALDI satırlarını düzeltin.[/red]")
        raise typer.Exit(1)
    konsol.print("[green]Hepsi geçti. Analiz güvenle başlatılabilir.[/green]")


@app.command("pozitif-kontrol")
def pozitif_kontrol(tekrar: int = typer.Option(3, help="Her APK her ortamda kaç kez koşulsun")):
    """Boru hattı bilinen bir kaçınmayı yakalıyor mu? Kendi zararsız test APK'larımı A ve B'de koşar.
    Çıktı: sonuclar/<kampanya>/pozitif_kontrol/"""
    _log_ayarla(False)
    from .emulator.guvenlik import on_kontrol
    from .emulator.pozitif import run

    on_kontrol()
    konsol.print(f"Yazıldı: {run(ayarlar().sonuc_dir / 'pozitif_kontrol', tekrar)}")


@app.command("arayuz")
def arayuz(
    port: int = typer.Option(8600, help="Yerel adresin portu"),
    pencereli: bool = typer.Option(False, help="Canlı koşuda emülatör pencerelerini göster"),
    tarayici: bool = typer.Option(True, help="Tarayıcıyı kendiliğinden aç"),
):
    """Web arayüzü: APK yükle, iki emülatörde koştur, modelin kararını gör (http://localhost:8600)."""
    import os

    # Model v4 verisiyle eğitildi; yeni koşu da birebir v4 ayarlarıyla yapılmalı. Kayıtlar ayrı klasöre gider.
    os.environ |= {
        "KAMPANYA": "arayuz",
        "B_KATMANLAR": "hepsi",
        "AG_GERCEKCI": "1",
        "TETIKLE": "1",
        "TEKRAR_SAYISI": "1",
        "ANALIZ_SURESI": "180",
        "EMU_PENCERELI": "1" if pencereli else "0",
    }
    ayarlar.cache_clear()
    _log_ayarla(False)
    from .arayuz.sunucu import serve

    konsol.print(f"[green]Arayüz: http://localhost:{port}[/green]  (kapatmak için Ctrl+C)")
    serve(port, tarayici)


@app.command("tekrar-kosusu")
def tekrar_kosusu(apk_sayisi: int = 10, tekrar: int = 3):
    """Tekrarlanabilirlik deneyi: seçilen APK'lar aynı ortamda birden çok kez analiz edilir."""
    _deney_kosusu(apk_sayisi, tekrar_sayisi=tekrar, sure=None)


@app.command("sure-kosusu")
def sure_kosusu(apk_sayisi: int = 30):
    """Süre deneyi: küçük örneklem 300 sn analiz edilir (60 sn, 180'lik koşulardan kesitle elde edilir)."""
    _deney_kosusu(apk_sayisi, tekrar_sayisi=1, sure=300)


def _deney_kosusu(apk_sayisi: int, tekrar_sayisi: int, sure: int | None):
    _log_ayarla(False)
    from sqlalchemy import text

    from .db.modeller import Apk
    from .db.oturum import motor, oturum
    from .emulator.worker import _emulatorleri_ac, _kapat, apk_hazirla, cift_analiz

    with motor().connect() as c:
        shalar = [
            r[0]
            for r in c.execute(
                text(
                    "SELECT a.sha256 FROM apk a JOIN kosu k ON k.sha256=a.sha256 AND k.tekrar=0 AND k.durum='basarili' "
                    "GROUP BY a.sha256, a.etiket HAVING count(*)=2 ORDER BY a.etiket, md5(a.sha256) LIMIT :n"
                ),
                {"n": apk_sayisi},
            )
        ]
    gecici = ayarlar().data_dir / "tmp" / "deney"
    gecici.mkdir(parents=True, exist_ok=True)
    a, b = _emulatorleri_ac(0)
    try:
        for sha in shalar:
            with oturum() as s:
                apk = s.get(Apk, sha)
            if apk is None:
                continue
            yol = apk_hazirla(apk, gecici)
            for t in range(1, tekrar_sayisi + 1):
                sa, sb = cift_analiz(a, b, apk, yol, sure=sure, tekrar=t if sure is None else 0)
                konsol.print(f"{sha[:10]} tekrar={t} A={sa.durum} B={sb.durum}")
    finally:
        _kapat(a, b)


# ============================== Özellik ve model ==============================
@app.command("ozellik-cikar")
def ozellik_cikar(yeniden: bool = typer.Option(False, "--yeniden", help="Hepsini baştan çıkar")):
    """Ham kayıtlardan (strace, Frida, pcap) özellik çıkarır ve veritabanına yazar."""
    _log_ayarla(False)
    from .ozellik.cikarim import hepsini_cikar

    konsol.print(f"[green]{hepsini_cikar(yeniden)} koşunun özellikleri çıkarıldı.[/green]")


@app.command("egit")
def egit(hizli: bool = typer.Option(False, "--hizli", help="Sadece 2 algoritma (hızlı deneme)")):
    """Bütün deneyler: küme×algoritma, eşik/kalibrasyon, ablation, 6 sınıf, ortam dedektörü,
    saklanma, ağ doğrulama, kaynak kullanımı, SHAP. Çıktı: sonuclar/rapor.md"""
    _log_ayarla(False)
    from .model.egitim import tum_deneyler

    tum_deneyler(hizli)


@app.command("degerlendir")
def degerlendir(
    model: str = typer.Option("LightGBM", help="Kullanılacak algoritma"),
    hizli: bool = typer.Option(False, "--hizli", help="2 tohum, 300 bootstrap (hızlı deneme)"),
    alt_kume: str = typer.Option(
        "all", help="all | x86 (ARM çıkar) | unique (paket başına tek APK) | x86_unique | hepsi (dördü de)"
    ),
    arm_worker: str = typer.Option(
        "mac-arm", envvar="ARM_WORKERS", help="ARM bilgisayarların worker adları (virgülle)"
    ),
):
    """Güvenilirlik deneyi: tekrarlı çapraz doğrulama, A vs A+D testi, güven aralığı,
    aile dışarıda bırakma. Çıktı: sonuclar/m1[_altküme]/m1_rapor.md"""
    _log_ayarla(False)
    from .model.reliability import SUBSETS, run

    arm = tuple(w.strip() for w in arm_worker.split(",") if w.strip())
    for ad in SUBSETS if alt_kume == "hepsi" else (alt_kume,):
        run(model, fast=hizli, subset=ad, arm_workers=arm)


@app.command("rapor-tablolari")
def rapor_tablolari():
    """Hocanın istediği rapor tabloları: veri seti (kaynak, SDK, tekillik, aile), koşu durumu, ortam ve
    kaynak kullanımı, eğitim eğrileri ve süreler, SHAP. Koşuların yapıldığı bilgisayarda çalıştırın.
    Çıktı: sonuclar/<kampanya>/rapor/rapor_tablolari.md"""
    _log_ayarla(False)
    from .report.tables import run

    konsol.print(f"Yazıldı: {run()}")


@app.command("d-varyantlari")
def d_varyantlari(
    model: str = typer.Option("LightGBM", help="Kullanılacak algoritma"),
    hizli: bool = typer.Option(False, "--hizli", help="2 tohum (hızlı deneme)"),
    alt_kume: str = typer.Option("all", help="all | x86 | unique | x86_unique"),
):
    """Fark vektörünün (D) farklı tanımlarını A ile aynı bölmelerde karşılaştırır (ADR-0012).
    Çıktı: sonuclar/<kampanya>/m1_d/m1_d_rapor.md"""
    _log_ayarla(False)
    from .model.reliability import run_d_variants

    konsol.print(f"Yazıldı: {run_d_variants(model, fast=hizli, subset=alt_kume)}")


@app.command("kontrol-karsilastir")
def kontrol_karsilastir(
    acik_db: str = typer.Option(
        "", help="Katmanlar AÇIK kampanyanın veritabanı (boş = DATABASE_URL'in adı dfa_v2)"
    ),
    hizli: bool = typer.Option(False, "--hizli", help="2 tohum (hızlı deneme)"),
):
    """Aynı APK'larda B katmanları açık (v2) ile kapalı (bu kampanya, v2k) karşılaştırması.
    KAMPANYA=v2k ve DATABASE_URL=...dfa_v2k ile çalıştırın. Çıktı: sonuclar/<kampanya>/kontrol/kontrol_rapor.md"""
    _log_ayarla(False)
    from .model.control import run

    ay = ayarlar()
    kapali = ay.database_url
    acik = acik_db or kapali.rsplit("/", 1)[0] + "/dfa_v2"
    if acik == kapali:
        raise typer.BadParameter(
            "Açık ve kapalı veritabanı aynı; DATABASE_URL kontrol kampanyasını (dfa_v2k) göstermeli"
        )
    yol = run(acik, kapali, ay.sonuc_dir / "kontrol", seeds=(1, 2) if hizli else (1, 2, 3, 4, 5))
    konsol.print(f"Yazıldı: {yol}")


@app.command("ortam-yoklama")
def ortam_yoklama():
    """B gerçekten gerçek cihaz gibi mi? Bilinen emülatör kontrollerini A ve B'de uygulamanın içinden çalıştırır.
    Bir emülatör çifti açar (analiz çalışmıyorken kullanın). Çıktı: sonuclar/<kampanya>/yoklama/yoklama.md"""
    _log_ayarla(False)
    from .emulator.yoklama import run

    konsol.print(f"Yazıldı: {run(ayarlar().sonuc_dir / 'yoklama')}")


@app.command("kacinma-analizi")
def kacinma_analizi():
    """Örnek ve özellik başına kaçınma analizi: B−A özellik testleri (FDR), çökme asimetrisi ve
    (tekrarlı koşu varsa) Disarm tarzı örnek başına skor. Çıktı: sonuclar/<kampanya>/kacinma/kacinma_rapor.md"""
    _log_ayarla(False)
    from .model.evasion import run

    konsol.print(f"Yazıldı: {run(ayarlar().sonuc_dir / 'kacinma')}")


@app.command("anlamsal-analiz")
def anlamsal_analiz():
    """v4 ana analizi: anlamlı eylemlerle örnek başına kaçınma skoru ve gürültü kontrollü D (tekrarlı koşu gerekir).
    Çıktı: sonuclar/<kampanya>/anlamsal/anlamsal_rapor.md"""
    _log_ayarla(False)
    from .model.semantic import run

    konsol.print(f"Yazıldı: {run(ayarlar().sonuc_dir / 'anlamsal')}")


@app.command("veri-hunisi")
def veri_hunisi(
    manifest: str = typer.Option("", help="Okunacak manifest dosyası (boş = kampanyanın manifesti)"),
):
    """Veri akış hunisi: indirilen → uyumlu → kuyrukta → A ve B'de başarılı → modelde.
    Aile × aşama tablosu, elenme nedenleri, paket tekrarları. Çıktı: sonuclar/veri/veri_hunisi.md"""
    _log_ayarla(False)
    from pathlib import Path

    from .report.funnel import run

    yol = Path(manifest) if manifest else None
    if yol is not None and not yol.exists():
        raise typer.BadParameter(f"manifest bulunamadı: {manifest}")
    run(yol)


@app.command("sure-deneyi")
def sure_deneyi_cmd():
    """60 / 180 / 300 sn karşılaştırması (önce sure-kosusu + ozellik-cikar)."""
    _log_ayarla(False)
    from .model.egitim import sure_deneyi

    sure_deneyi()


@app.command("tekrar-deneyi")
def tekrar_deneyi_cmd():
    """Tekrarlanabilirlik analizi (önce tekrar-kosusu + ozellik-cikar)."""
    _log_ayarla(False)
    from .model.egitim import tekrarlanabilirlik

    tekrarlanabilirlik()


if __name__ == "__main__":
    app()

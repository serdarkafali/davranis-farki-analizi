"""Veritabanı bağlantısı ve kuyruk işlemleri."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from ..config import ayarlar
from .modeller import Apk, Taban


@lru_cache(maxsize=1)
def motor():
    return create_engine(ayarlar().database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)


@contextmanager
def oturum() -> Iterator[Session]:
    s = sessionmaker(bind=motor(), expire_on_commit=False)()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def tablolari_olustur() -> None:
    Taban.metadata.create_all(motor())


def _parca_kosulu() -> tuple[str, dict]:
    """PARCA=i/n ise sadece SHA-256 değeri (mod n) == i olan APK'ları al (ağ olmadan çok makineli çalışma)."""
    i, n = (int(x) for x in ayarlar().parca.split("/"))
    if n <= 1:
        return "", {}
    return " AND (('x' || substr(sha256, 1, 8))::bit(32)::bigint % :n) = :i", {"n": n, "i": i}


def is_al(worker: str, bayat_dk: int = 25) -> Apk | None:
    """Kuyruktan bir APK alır. Aynı anda birden çok worker güvenle çalışabilir (FOR UPDATE SKIP LOCKED).

    'isleniyor' durumunda bayat_dk dakikadan uzun kalmış işler (çöken worker) tekrar kuyruğa döner.
    """
    kosul, prm = _parca_kosulu()
    with oturum() as s:
        s.execute(
            text(
                "UPDATE apk SET durum='bekliyor' WHERE durum='isleniyor' "
                "AND alinma < now() - make_interval(mins => :dk)"
            ),
            {"dk": bayat_dk},
        )
        satir = s.execute(
            text(f"""
            UPDATE apk SET durum='isleniyor', worker=:w, alinma=now(), deneme=deneme+1
            WHERE sha256 = (
                SELECT sha256 FROM apk WHERE durum='bekliyor' AND deneme < 2 {kosul}
                ORDER BY oncelik LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING sha256"""),
            {"w": worker, **prm},
        ).first()
        if not satir:
            return None
        return s.get(Apk, satir[0])


def is_bitir(sha256: str, basarili: bool) -> None:
    with oturum() as s:
        s.execute(
            text("UPDATE apk SET durum=:d WHERE sha256=:s"),
            {"d": "tamam" if basarili else "bekliyor", "s": sha256},
        )
        # deneme sayısı 2'ye ulaşan ve hâlâ başarısız olanı kalıcı 'basarisiz' yap
        s.execute(
            text("UPDATE apk SET durum='basarisiz' WHERE sha256=:s AND durum='bekliyor' AND deneme>=2"),
            {"s": sha256},
        )


def yarim_kalanlari_geri_sar(worker_oneki: str | None = None) -> int:
    """Yarıda kesilen ('isleniyor' kalmış) APK'ları kuyruğa geri koyar ve deneme sayısını bir azaltır.

    Neden deneme sayısı azalır? Kullanıcı bilgisayarı kullanmak için analizi durdurduğunda yarım kalan
    iş bir "başarısız deneme" sayılmamalı; aksi hâlde iki kez durdurulan APK kalıcı olarak dışarıda kalırdı.
    Koşu kayıtları (`kosu` tablosu) bir APK'nın iki ortamı da bitince yazıldığı için yarım iş geride kayıt bırakmaz.

    `worker_oneki` verilirse yalnızca o bilgisayarın işleri geri sarılır (başka bilgisayarın çalışan işine dokunulmaz).
    """
    kosul = "AND worker LIKE :w" if worker_oneki else ""
    prm = {"w": f"{worker_oneki}#%"} if worker_oneki else {}
    with oturum() as s:
        return s.execute(
            text(
                "UPDATE apk SET durum='bekliyor', deneme=GREATEST(deneme-1, 0) "
                f"WHERE durum='isleniyor' {kosul}"
            ),
            prm,
        ).rowcount  # type: ignore[attr-defined]  # UPDATE sonucu CursorResult'tır


def sensor_hatalilari_kuyruga_al() -> int:
    """B koşusunda sensör senaryosu yarıda kesilmiş APK'ları kuyruğa geri koyar (A ve B yeniden koşulur).

    Sensör bağlantısı koptuğunda B ortamı senaryonun geri kalanını alamaz; bu koşu "gerçekçi B" sayılamaz.
    Eski kod sürümünde yeniden bağlanma yoktu, o koşuları tekrarlamak için kullanılır.
    Yalnızca durumu 'tamam' olan APK'lara dokunur ve çalışan bir iş varken çağrılmamalıdır.
    """
    with oturum() as s:
        return s.execute(
            text(
                "UPDATE apk SET durum='bekliyor', deneme=0 WHERE durum='tamam' AND sha256 IN ("
                "SELECT sha256 FROM kosu WHERE ortam='B' AND tekrar=0 AND hata LIKE '%sensor_hata=%')"
            )
        ).rowcount  # type: ignore[attr-defined]


def biten_tekrarlar(sha256: str, sure: int) -> set[int]:
    """Bu APK için iki ortamı da başarısız olmadan kaydedilmiş tekrar numaraları (yeniden koşulmaz)."""
    with oturum() as s:
        satirlar = s.execute(
            text(
                "SELECT tekrar FROM kosu WHERE sha256=:s AND sure_hedef=:d AND durum<>'basarisiz' "
                "GROUP BY tekrar HAVING count(DISTINCT ortam)=2"
            ),
            {"s": sha256, "d": sure},
        ).all()
    return {int(r[0]) for r in satirlar}


_TAM_TEKRAR = (  # bu APK'nın ilk :n tekrarından kaçı iki ortamda da başarısız olmadan kayıtlı?
    "(SELECT count(*) FROM (SELECT k.tekrar FROM kosu k WHERE k.sha256=apk.sha256 AND k.sure_hedef=:d "
    "AND k.tekrar < :n AND k.durum<>'basarisiz' GROUP BY k.tekrar HAVING count(DISTINCT k.ortam)=2) t)"
)


def turu_bitenleri_kapat(tur: int, sure: int) -> int:
    """`tur` sayıda tekrarı zaten bitmiş ama kuyrukta duran APK'ları 'tamam' yapar.

    Tur 2 yarıda durdurulunca kuyrukta tur 2'yi bekleyen APK'lar kalır. Bu işaretleme yapılmazsa yeniden
    başlatmada bunlar tur 1'de baştan koşulur ve eski kaydın üzerine yazılır.
    """
    with oturum() as s:
        return s.execute(
            text(f"UPDATE apk SET durum='tamam' WHERE durum='bekliyor' AND {_TAM_TEKRAR} >= :n"),
            {"n": tur, "d": sure},
        ).rowcount  # type: ignore[attr-defined]


def cok_turlu_mu() -> bool:
    """Bu veritabanında birinci turdan sonrası koşulmuş mu?"""
    with oturum() as s:
        return bool(
            s.execute(text("SELECT EXISTS (SELECT 1 FROM kosu WHERE tekrar BETWEEN 1 AND 89)")).scalar_one()
        )


def eksik_turlari_kuyruga_al(tur: int, sure: int) -> int:
    """`tur` sayıda tekrarı tamamlanmamış 'tamam' APK'ları kuyruğa geri koyar (tur tur koşma).

    Tur 1 bütün APK'ları bir kez koşar; tur 2 hepsini ikinci kez... Koşu ne zaman durdurulursa durdurulsun
    elde her APK için eşit sayıda tekrar bulunur. Kalıcı 'basarisiz' APK'lara dokunulmaz.
    """
    with oturum() as s:
        return s.execute(
            text(f"UPDATE apk SET durum='bekliyor', deneme=0 WHERE durum='tamam' AND {_TAM_TEKRAR} < :n"),
            {"n": tur, "d": sure},
        ).rowcount  # type: ignore[attr-defined]


def bekleyen_sayisi() -> int:
    with oturum() as s:
        return int(
            s.execute(text("SELECT count(*) FROM apk WHERE durum IN ('bekliyor','isleniyor')")).scalar_one()
        )

"""Veritabanı şeması (PostgreSQL).

apk   : Her APK bir kez. Aynı zamanda iş kuyruğu (durum alanı + SKIP LOCKED ile).
kosu  : Bir APK'nın bir ortamdaki bir analizi. Hocanın 8. maddesi -> (sha256, ortam, tekrar) benzersiz.
        Başarısız/eksik analizler de burada 'durum' ile ayrı tutulur (9. madde).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JsonTur = JSON().with_variant(JSONB(), "postgresql")


class Taban(DeclarativeBase):
    pass


class Apk(Taban):
    __tablename__ = "apk"
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    etiket: Mapped[str] = mapped_column(String(10), index=True)        # zararli | iyi
    aile: Mapped[str] = mapped_column(String(80), index=True)
    kaynak: Mapped[str] = mapped_column(String(20))
    dosya: Mapped[str] = mapped_column(Text)
    paket: Mapped[str] = mapped_column(String(255), default="", index=True)
    sertifika_sha256: Mapped[str] = mapped_column(String(64), default="", index=True)
    grup_id: Mapped[str] = mapped_column(String(64), default="", index=True)   # 10. madde
    min_sdk: Mapped[int] = mapped_column(Integer, default=0)
    target_sdk: Mapped[int] = mapped_column(Integer, default=0)
    abiler: Mapped[str] = mapped_column(String(100), default="")
    internet_izni: Mapped[bool] = mapped_column(Boolean, default=False)
    # Kuyruk alanları
    durum: Mapped[str] = mapped_column(String(12), default="bekliyor", index=True)  # bekliyor|isleniyor|tamam|basarisiz
    oncelik: Mapped[int] = mapped_column(BigInteger, default=0, index=True)
    worker: Mapped[str] = mapped_column(String(80), default="")
    alinma: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deneme: Mapped[int] = mapped_column(Integer, default=0)


class Kosu(Taban):
    __tablename__ = "kosu"
    __table_args__ = (UniqueConstraint("sha256", "ortam", "tekrar", "sure_hedef", name="uq_kosu"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sha256: Mapped[str] = mapped_column(ForeignKey("apk.sha256"), index=True)
    ortam: Mapped[str] = mapped_column(String(1), index=True)          # A | B
    tekrar: Mapped[int] = mapped_column(Integer, default=0)            # tekrarlanabilirlik deneyi için
    sure_hedef: Mapped[int] = mapped_column(Integer, default=180)      # 60/180/300 deneyi için
    worker: Mapped[str] = mapped_column(String(80))
    emulator: Mapped[str] = mapped_column(String(40))
    monkey_seed: Mapped[int] = mapped_column(BigInteger)
    baslangic: Mapped[float] = mapped_column(Float)                    # epoch saniye (host saati)
    bitis: Mapped[float] = mapped_column(Float, default=0)
    durum: Mapped[str] = mapped_column(String(10), index=True)         # basarili | eksik | basarisiz
    hata: Mapped[str] = mapped_column(Text, default="")
    ham_dizin: Mapped[str] = mapped_column(Text, default="")
    pid_olu_sn: Mapped[float] = mapped_column(Float, default=-1)       # uygulama kaçıncı sn'de öldü (-1 = ölmedi)
    cpu_ort: Mapped[float] = mapped_column(Float, default=0)           # emülatör süreci, host tarafı
    ram_maks_mb: Mapped[float] = mapped_column(Float, default=0)
    ozellikler: Mapped[dict | None] = mapped_column(JsonTur, nullable=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

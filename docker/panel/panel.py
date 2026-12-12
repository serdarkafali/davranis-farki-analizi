"""İzleme paneli + APK dağıtımı.

GET /            -> canlı ilerleme sayfası (10 sn'de bir yenilenir)
GET /api/durum   -> JSON özet
GET /apk/<sha>   -> diğer bilgisayarlardaki worker'lar APK'yı buradan çeker (APK_KAYNAK_URL)
"""

import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import create_engine, text

motor = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
VERI = Path("/veri")
app = FastAPI(title="DFA Panel")


def durum() -> dict:
    with motor.connect() as c:
        apk = dict(c.execute(text("SELECT durum, count(*) FROM apk GROUP BY durum")).all())
        kosu = [
            dict(r._mapping)
            for r in c.execute(
                text(
                    "SELECT ortam, durum, count(*) AS n, round(avg(cpu_ort)::numeric,1) AS cpu, "
                    "round(avg(ram_maks_mb)::numeric,0) AS ram FROM kosu WHERE tekrar=0 AND sure_hedef=180 "
                    "GROUP BY ortam, durum ORDER BY ortam, durum"
                )
            )
        ]
        worker = [
            dict(r._mapping)
            for r in c.execute(
                text(
                    "SELECT worker, count(*) AS n, max(olusturma) AS son FROM kosu GROUP BY worker ORDER BY worker"
                )
            )
        ]
        hata = [
            dict(r._mapping)
            for r in c.execute(
                text(
                    "SELECT sha256, ortam, durum, left(hata, 160) AS hata FROM kosu WHERE durum<>'basarili' "
                    "ORDER BY olusturma DESC LIMIT 15"
                )
            )
        ]
        hiz = c.execute(
            text("SELECT count(*) FROM kosu WHERE olusturma > now() - interval '1 hour'")
        ).scalar()
    return {"apk": apk, "kosu": kosu, "worker": worker, "son_hatalar": hata, "son_1_saat_kosu": hiz}


def _tablo(satirlar: list[dict]) -> str:
    if not satirlar:
        return "<p>-</p>"
    bas = "".join(f"<th>{k}</th>" for k in satirlar[0])
    govde = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in s.values()) + "</tr>" for s in satirlar)
    return f"<table><tr>{bas}</tr>{govde}</table>"


@app.get("/api/durum")
def api_durum():
    return durum()


@app.get("/", response_class=HTMLResponse)
def ana():
    d = durum()
    toplam = sum(d["apk"].values()) or 1
    bitti = d["apk"].get("tamam", 0) + d["apk"].get("basarisiz", 0)
    return f"""<html><head><meta charset="utf-8"><meta http-equiv="refresh" content="10">
    <title>DFA Panel</title><style>body{{font-family:sans-serif;margin:24px;color:#222}}
    table{{border-collapse:collapse;margin-bottom:18px}}td,th{{border:1px solid #ccc;padding:4px 8px;font-size:13px}}
    .bar{{background:#eee;width:500px;height:18px}}.dol{{background:#2f6fd0;height:18px}}</style></head><body>
    <h2>Davranış Farkı Analizi - Canlı Durum</h2>
    <div class="bar"><div class="dol" style="width:{500 * bitti // toplam}px"></div></div>
    <p>{bitti} / {toplam} APK bitti &nbsp; | &nbsp; son 1 saatte {d["son_1_saat_kosu"]} koşu</p>
    <h3>APK kuyruğu</h3>{_tablo([d["apk"]])}
    <h3>Koşular (ortam × durum, ort. CPU % / maks RAM MB)</h3>{_tablo(d["kosu"])}
    <h3>Worker'lar</h3>{_tablo(d["worker"])}
    <h3>Son başarısız/eksik koşular</h3>{_tablo(d["son_hatalar"])}</body></html>"""


@app.get("/apk/{sha}")
def apk_ver(sha: str):
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise HTTPException(400)
    for yol in (VERI / "raw" / "malware" / f"{sha}.zip", VERI / "raw" / "benign" / f"{sha}.apk"):
        if yol.exists():
            return FileResponse(yol)
    raise HTTPException(404)

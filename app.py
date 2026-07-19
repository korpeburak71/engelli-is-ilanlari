from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus

from flask import Flask, jsonify, render_template, request

from dedupe import merge_duplicates
from scrapers import scrape_all

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "ilanlar.db"
app = Flask(__name__, template_folder=str(BASE_DIR / "templates"))


@app.after_request
def add_cors_headers(response):
    # Native mobil uygulama (React Native/Expo) farklı bir origin'den
    # istek attığı için CORS başlıkları gerekiyor. Sadece bu API'nin
    # okuma/yazma uçlarını açık tutuyoruz, başka bir kısıtlama koymuyoruz
    # çünkü bu API zaten kimlik doğrulaması gerektirmiyor (tek kullanıcılık).
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET,POST,PATCH,OPTIONS"
    return response


@app.route("/api/<path:_any>", methods=["OPTIONS"])
def cors_preflight(_any):
    return ("", 204)


PROVINCES = [
    "Adana","Adıyaman","Afyonkarahisar","Ağrı","Amasya","Ankara","Antalya","Artvin","Aydın","Balıkesir","Bilecik","Bingöl","Bitlis","Bolu","Burdur","Bursa","Çanakkale","Çankırı","Çorum","Denizli","Diyarbakır","Edirne","Elazığ","Erzincan","Erzurum","Eskişehir","Gaziantep","Giresun","Gümüşhane","Hakkâri","Hatay","Isparta","Mersin","İstanbul","İzmir","Kars","Kastamonu","Kayseri","Kırklareli","Kırşehir","Kocaeli","Konya","Kütahya","Malatya","Manisa","Kahramanmaraş","Mardin","Muğla","Muş","Nevşehir","Niğde","Ordu","Rize","Sakarya","Samsun","Siirt","Sinop","Sivas","Tekirdağ","Tokat","Trabzon","Tunceli","Şanlıurfa","Uşak","Van","Yozgat","Zonguldak","Aksaray","Bayburt","Karaman","Kırıkkale","Batman","Şırnak","Bartın","Ardahan","Iğdır","Yalova","Karabük","Kilis","Osmaniye","Düzce"
]
ALLOWED_APPLICATION = {"not_applied", "applied", "interview", "negative"}
SCAN_LOCK = threading.Lock()
LAST_STATUS = {"running": False, "last_run": None, "message": "Hazır", "error": None, "sources": {}}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ilanlar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                url TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL,
                sources TEXT NOT NULL DEFAULT '',
                dedup_key TEXT NOT NULL DEFAULT '',
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                is_favorite INTEGER NOT NULL DEFAULT 0,
                application_status TEXT NOT NULL DEFAULT 'not_applied',
                active INTEGER NOT NULL DEFAULT 1,
                missed_count INTEGER NOT NULL DEFAULT 0,
                is_new INTEGER NOT NULL DEFAULT 1
            )
        """)
        columns = {r[1] for r in conn.execute("PRAGMA table_info(ilanlar)")}
        migrations = {
            "is_favorite": "ALTER TABLE ilanlar ADD COLUMN is_favorite INTEGER NOT NULL DEFAULT 0",
            "application_status": "ALTER TABLE ilanlar ADD COLUMN application_status TEXT NOT NULL DEFAULT 'not_applied'",
            "active": "ALTER TABLE ilanlar ADD COLUMN active INTEGER NOT NULL DEFAULT 1",
            "missed_count": "ALTER TABLE ilanlar ADD COLUMN missed_count INTEGER NOT NULL DEFAULT 0",
            "is_new": "ALTER TABLE ilanlar ADD COLUMN is_new INTEGER NOT NULL DEFAULT 1",
        }
        for name, sql in migrations.items():
            if name not in columns:
                conn.execute(sql)


def save_listings(listings: list[dict]) -> None:
    stamp = now_iso()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("UPDATE ilanlar SET missed_count=missed_count+1, is_new=0 WHERE active=1")
        for item in listings:
            conn.execute("""
                INSERT INTO ilanlar(title,company,location,url,source,sources,dedup_key,first_seen,last_seen,active,missed_count,is_new)
                VALUES(?,?,?,?,?,?,?,?,?,1,0,1)
                ON CONFLICT(url) DO UPDATE SET
                    title=excluded.title,
                    company=CASE WHEN excluded.company<>'' THEN excluded.company ELSE ilanlar.company END,
                    location=CASE WHEN excluded.location<>'' THEN excluded.location ELSE ilanlar.location END,
                    source=excluded.source,
                    sources=excluded.sources,
                    dedup_key=excluded.dedup_key,
                    last_seen=excluded.last_seen,
                    active=1, missed_count=0, is_new=0
            """, (
                item["title"], item.get("company", ""), item.get("location", ""), item["url"], item["source"],
                ",".join(item.get("all_sources", [item["source"]])), item.get("dedup_key", ""), stamp, stamp
            ))
        conn.execute("UPDATE ilanlar SET active=0 WHERE missed_count>=3")


def source_urls(city: str = "", keyword: str = "engelli") -> dict[str, str]:
    term = f"{keyword or 'engelli'} {city}".strip()
    return {
        "iskur": "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx",
        "kariyer": "https://www.kariyer.net/is-ilanlari/" + quote_plus(term).replace("+", "-"),
        "yenibiris": "https://www.yenibiris.com/is-ilanlari/" + quote_plus(term).replace("+", "-"),
        "linkedin": "https://www.linkedin.com/jobs/search/?keywords=" + quote_plus(keyword or "engelli") + "&location=" + quote_plus(city or "Türkiye"),
    }


@app.get("/")
def index():
    return render_template("index.html", provinces=PROVINCES)


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "database": DB_PATH.exists()})


@app.get("/api/status")
def status():
    return jsonify(dict(LAST_STATUS))


@app.post("/api/refresh")
def refresh():
    if not SCAN_LOCK.acquire(blocking=False):
        return jsonify({"ok": False, "message": "Başka bir tarama devam ediyor."}), 409
    LAST_STATUS.update(running=True, message="Kaynaklar taranıyor...", error=None, sources={})
    try:
        raw, states = scrape_all()
        merged = merge_duplicates(raw)
        save_listings(merged)
        message = f"Tarama tamamlandı. {len(merged)} ilan bulundu." if merged else "Tarama tamamlandı ancak kaynak siteler otomatik ilan vermedi. Kaynak düğmeleriyle doğrudan arama yapabilirsin."
        LAST_STATUS.update(running=False, last_run=now_iso(), message=message, error=None, sources=states)
        return jsonify({"ok": True, "count": len(merged), "message": message, "sources": states})
    except Exception as exc:
        LAST_STATUS.update(running=False, last_run=now_iso(), message="Tarama tamamlanamadı.", error=f"{type(exc).__name__}: {exc}")
        return jsonify({"ok": False, "message": LAST_STATUS["message"], "error": LAST_STATUS["error"]}), 500
    finally:
        LAST_STATUS["running"] = False
        SCAN_LOCK.release()


@app.get("/api/ilanlar")
def listings():
    q = request.args.get("q", "").strip().casefold()
    source = request.args.get("source", "").strip()
    city = request.args.get("city", "").strip().casefold()
    application = request.args.get("application", "").strip()
    favorites = request.args.get("favorites") == "1"
    include_closed = request.args.get("include_closed") == "1"
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM ilanlar ORDER BY active DESC,is_new DESC,last_seen DESC").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["sources"] = [s for s in (item.get("sources") or item["source"]).split(",") if s]
        haystack = " ".join((item.get("title", ""), item.get("company", ""), item.get("location", ""))).casefold()
        if q and q not in haystack: continue
        if source and source not in item["sources"]: continue
        if city and city not in item.get("location", "").casefold(): continue
        if application and application != item.get("application_status"): continue
        if favorites and not item.get("is_favorite"): continue
        if not include_closed and not item.get("active"): continue
        result.append(item)
    return jsonify({"count": len(result), "results": result, "status": dict(LAST_STATUS), "provinces": PROVINCES})


@app.get("/api/source-urls")
def api_source_urls():
    return jsonify(source_urls(request.args.get("city", ""), request.args.get("q", "engelli")))


@app.patch("/api/ilanlar/<int:item_id>")
def update_listing(item_id: int):
    payload = request.get_json(silent=True) or {}
    sets, values = [], []
    if "is_favorite" in payload:
        sets.append("is_favorite=?"); values.append(1 if payload["is_favorite"] else 0)
    if "application_status" in payload:
        value = str(payload["application_status"])
        if value not in ALLOWED_APPLICATION:
            return jsonify({"ok": False, "message": "Geçersiz başvuru durumu"}), 400
        sets.append("application_status=?"); values.append(value)
    if not sets:
        return jsonify({"ok": False, "message": "Güncellenecek alan yok"}), 400
    values.append(item_id)
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(f"UPDATE ilanlar SET {', '.join(sets)} WHERE id=?", values)
        if cur.rowcount == 0:
            return jsonify({"ok": False, "message": "İlan bulunamadı"}), 404
    return jsonify({"ok": True})


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

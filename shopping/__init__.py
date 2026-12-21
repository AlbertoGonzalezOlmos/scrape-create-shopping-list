"""Cartly: local, single-user shopping agents."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from flask import Flask, abort, g, request

from . import danish, shops


@contextmanager
def database(path):
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        with db:
            yield db


def initialize(path):
    with database(path) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS shops (
                id TEXT PRIMARY KEY, name TEXT, url TEXT UNIQUE, profile TEXT
            );
            CREATE TABLE IF NOT EXISTS preferences (
                shop TEXT, query TEXT, product TEXT, options TEXT, PRIMARY KEY(shop, query)
            );
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, shop TEXT, status TEXT, data TEXT
            );
            INSERT OR IGNORE INTO shops VALUES
                ('fresh', 'Fresh Market', NULL, '{"kind":"Demo"}'),
                ('basket', 'Blue Basket', NULL, '{"kind":"Demo"}');
            UPDATE jobs SET status='interrupted' WHERE status='searching';
        """)
        # Keep IDs, list associations and preferences for shops added before
        # these connectors were installed.
        for kind, url in danish.STORES.items():
            db.execute("INSERT OR IGNORE INTO shops (id, name, url) VALUES (?, ?, ?)",
                       (kind.lower().replace(" ", ""), kind, url))
            db.execute("UPDATE shops SET profile=? WHERE url=?", (json.dumps(shops.discover(url)), url))


def text(value, limit=90):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError(f"Enter between 1 and {limit} characters.")
    return " ".join(value.split())


def parse_lines(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 60:
        raise ValueError("Send between 1 and 60 items per list.")
    lines = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid item.")
        name = text(item.get("name"))
        qty = item.get("quantity")
        line = lines.setdefault(name.casefold(), {"name": name, "quantity": 0})
        if type(qty) is not int or qty < 1 or qty + line["quantity"] > 99:
            raise ValueError("Quantities must be between 1 and 99 per item.")
        line["quantity"] += qty
    return list(lines.values())


def lookup(db, table, key):
    row = db.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
    if not row:
        abort(404)
    return row


def pref_map(db, shop):
    rows = db.execute("SELECT * FROM preferences WHERE shop=?", (shop,))
    return {r["query"]: json.loads(r["product"]) for r in rows}


def find_option(options, sku):
    return next((p for p in options if p["id"] == sku), None)


def save_job(db, job_id, data):
    if "error" in data:
        status = "failed"
    elif any("options" in line for line in data["lines"]):
        status = "waiting"
    else:
        selected = [line for line in data["lines"] if line.get("product")]
        status = "ready" if selected else "empty"
        if selected:
            data["cart"] = shops.cart_url(data["profile"], selected, job_id)
    db.execute("UPDATE jobs SET status=?, data=? WHERE id=?", (status, json.dumps(data), job_id))


def run_agent(path, job_id, shop, data, progress=lambda message: None):
    try:
        profile = json.loads(shop["profile"]) if shop["profile"] else shops.discover(shop["url"])
        data["profile"] = profile
        with database(path) as db:
            db.execute("UPDATE shops SET profile=? WHERE id=?", (json.dumps(profile), shop["id"]))
        with shops.search_session(profile) as search:
            for i, line in enumerate(data["lines"], 1):
                progress(f"Searching {line['name']} ({i}/{len(data['lines'])})")
                line["options"] = search(line["name"])
    except (shops.ShopError, danish.StoreError) as exc:
        data["error"] = str(exc)
    except Exception:
        data["error"] = "Couldn't read this shop's catalog. Check the shop URL or try again later."
    with database(path) as db:
        if "error" not in data:
            preferences = pref_map(db, shop["id"])
            for line in data["lines"]:
                matches = line["options"]
                preferred = preferences.get(line["name"].casefold())
                saved = find_option(matches, preferred["id"]) if preferred else None
                if saved or (not preferred and len(matches) == 1):
                    line["product"] = saved or matches[0]
                    del line["options"]
                elif preferred:
                    # An unavailable favorite must never silently become a substitute.
                    line["unavailable"] = preferred["name"]
        save_job(db, job_id, data)


def create_app(path=None):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=100_000, TRUSTED_HOSTS=["localhost", "127.0.0.1"])
    path = path or Path(app.instance_path) / "cartly.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    initialize(path)
    workers = ThreadPoolExecutor(max_workers=4)
    windows = danish.ShoppingWindows()
    searching = {}  # Job ID -> the item the agent is looking up.

    def find_products(key, shop, data):
        try:
            run_agent(path, key, shop, data, lambda message: searching.update({key: message}))
        finally:
            searching.pop(key, None)

    @app.before_request
    def validate():
        if request.method == "POST":
            g.body = request.get_json()
            if not isinstance(g.body, dict):
                abort(400)

    @app.after_request
    def security(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https:; frame-ancestors 'none'; base-uri 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(ValueError)
    def invalid(exc):
        return {"error": str(exc)}, 400

    @app.get("/")
    @app.get("/cart/<job_id>")
    def index(job_id=None):
        return app.send_static_file("index.html")

    @app.get("/api/state")
    def state():
        with database(path) as db:
            stores = []
            for row in db.execute("SELECT * FROM shops"):
                profile = json.loads(row["profile"] or "{}")
                stores.append(dict(id=row["id"], url=row["url"], name=row["name"],
                                   kind=profile.get("kind"), preferences=pref_map(db, row["id"])))
            return {"shops": stores}

    @app.post("/api/shops")
    def add_shop():
        name = text(g.body.get("name"), 45)
        url = shops.storefront(text(g.body.get("url"), 250))
        key = uuid4().hex
        with database(path) as db:
            try:
                db.execute("INSERT INTO shops VALUES (?,?,?,NULL)", (key, name, url))
            except sqlite3.IntegrityError:
                raise ValueError("That shop is already in your dropdown.")
        return {"id": key}, 201

    @app.post("/api/jobs")
    def start():
        key = uuid4().hex
        shop_id = text(g.body.get("shop"))
        data = dict(name=text(g.body.get("name")), lines=parse_lines(g.body.get("items")))
        with database(path) as db:
            shop = lookup(db, "shops", shop_id)
            db.execute("INSERT INTO jobs VALUES (?,?,'searching',?)",
                       (key, shop_id, json.dumps(data)))
        workers.submit(find_products, key, shop, data)
        return {"id": key}, 202

    @app.get("/api/jobs/<key>")
    def job(key):
        with database(path) as db:
            row = lookup(db, "jobs", key)
            return dict(id=key, shop=row["shop"], status=row["status"], window=windows.status(key),
                        progress=searching.get(key), **json.loads(row["data"]))

    @app.post("/api/jobs/<key>/window")
    def open_window(key):
        with database(path) as db:
            row = lookup(db, "jobs", key)
            data = json.loads(row["data"])
        kind = data.get("profile", {}).get("kind")
        if row["status"] != "ready" or kind not in danish.STORES:
            raise ValueError("Finish selecting products before opening the shop.")
        return windows.start(key, kind, data["lines"]), 202

    @app.post("/api/jobs/<key>/choose")
    def choose(key):
        with database(path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = lookup(db, "jobs", key)
            data = json.loads(row["data"])
            line = next((line for line in data["lines"] if line["name"] == g.body.get("name")), None)
            if row["status"] != "waiting" or not line or "options" not in line:
                raise ValueError("This request is no longer waiting for a choice.")
            options = line.pop("options")
            if g.body.get("skip") is True:
                line["skipped"] = True
            else:
                chosen = find_option(options, g.body.get("sku"))
                if not chosen:
                    raise ValueError("Choose one of the available products.")
                line["product"] = chosen
                db.execute("INSERT OR REPLACE INTO preferences VALUES (?,?,?,?)",
                           (row["shop"], line["name"].casefold(), json.dumps(chosen), json.dumps(options)))
            save_job(db, key, data)
        return {"ok": True}

    @app.get("/api/shops/<key>/preferences")
    def options(key):
        with database(path) as db:
            rows = db.execute("SELECT * FROM preferences WHERE shop=? ORDER BY query", (key,))
            return [dict(query=r["query"], product=json.loads(r["product"]),
                         options=json.loads(r["options"])) for r in rows]

    @app.post("/api/shops/<key>/preferences")
    def update_preference(key):
        query = text(g.body.get("query")).casefold()
        with database(path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM preferences WHERE shop=? AND query=?", (key, query)).fetchone()
            if not row:
                abort(404)
            if g.body.get("remove") is True:
                db.execute("DELETE FROM preferences WHERE shop=? AND query=?", (key, query))
            else:
                chosen = find_option(json.loads(row["options"]), g.body.get("sku"))
                if not chosen:
                    raise ValueError("Invalid preference.")
                db.execute("UPDATE preferences SET product=? WHERE shop=? AND query=?",
                           (json.dumps(chosen), key, query))
        return {"ok": True}

    return app

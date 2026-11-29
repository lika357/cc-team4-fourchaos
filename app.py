import csv
import re
import hmac
import io
import json
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, Response, abort, g, redirect, render_template, request, session, url_for
import qrcode
from qrcode.image.svg import SvgPathImage

ROOT = Path(__file__).parent
app = Flask(__name__)
app.secret_key = os.environ.get("ISKRA_SECRET") or secrets.token_hex(32)
app.config.update(
    DATABASE=os.environ.get("ISKRA_DB", str(ROOT / "iskra.sqlite3")),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=4096,
)
PLAN = "https://ges-2.org/floor-plan"
CALENDAR = "https://ges-2.org/calendar"
GOALS = {
    "walk": "Прогуляться",
    "photo": "Сделать фотографии",
    "walk_photo": "Погулять или поснимать",
    "meet": "Встретиться",
    "work_study": "Поработать или поучиться",
    "culture_event": "На выставку или событие",
    "with_child": "Провести время с ребёнком",
    "other": "Другое",
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS visits (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, day TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
    visit TEXT PRIMARY KEY REFERENCES visits(id), goal TEXT NOT NULL, detail TEXT
);
CREATE TABLE IF NOT EXISTS interactions (
    visit TEXT REFERENCES visits(id), kind TEXT, goal TEXT, card TEXT, day TEXT,
    PRIMARY KEY (visit, kind, goal, card)
);
CREATE TABLE IF NOT EXISTS page_events (
    id INTEGER PRIMARY KEY, visit TEXT REFERENCES visits(id), page TEXT NOT NULL, day TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS daily_flow (
    day TEXT PRIMARY KEY, central INTEGER, parking INTEGER, scans INTEGER,
    source TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS spark_days (
    spark TEXT, day TEXT, PRIMARY KEY (spark, day)
);
"""


def today():
    return datetime.now(timezone(timedelta(hours=3))).date().isoformat()


def connect():
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_error):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def initialize():
    with closing(connect()) as connection:
        connection.executescript(SCHEMA)


def import_flow(path, sample=False):
    with open(path, encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source)
        headers = [" ".join(field.lower().replace("ё", "е").split()) for field in next(rows)]
        columns = [
            next(i for i, header in enumerate(headers) if header == field or header.startswith(prefix))
            for field, prefix in [
                ("date", "дата"), ("central_entries", "счетчик центральный вход"),
                ("parking_entries", "счетчик парковка"), ("ticket_scans", "отсканированные билеты"),
            ]
        ]
        values = []
        for line, row in enumerate(rows, 2):
            if not row or not row[columns[0]].strip():
                continue
            day, *numbers = [row[i].strip() for i in columns]
            try:
                day = datetime.strptime(day, "%d.%m.%Y" if "." in day else "%Y-%m-%d").date().isoformat()
                numbers = [int("".join(number.split())) if number else None for number in numbers]
                if any(n is not None and n < 0 for n in numbers):
                    raise ValueError()
            except ValueError as error:
                raise ValueError(f"Некорректное значение в записи {line}") from error
            values.append((day, *numbers, "Учебный CSV" if sample else "Исходный CSV"))
    with closing(connect()) as connection, connection:
        connection.executemany("""
            INSERT INTO daily_flow VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(day) DO UPDATE SET central=excluded.central, parking=excluded.parking,
                scans=excluded.scans, source=excluded.source
        """, values)
    return len(values)


def visit(source):
    key = "visit_" + source
    current = session.get(key)
    if not current or current[0] != today() or not db().execute(
        "SELECT 1 FROM visits WHERE id=?", (current[1],)
    ).fetchone():
        current = [today(), secrets.token_urlsafe(24)]
        with db():
            db().execute("INSERT INTO visits VALUES (?, ?, ?)", (current[1], source, current[0]))
        session[key] = current
    return current[1]


def foyer_id():
    current = session.get("visit_foyer")
    if not current or current[0] != today():
        abort(409, "Откройте точку встречи заново.")
    row = db().execute("SELECT id FROM visits WHERE id=? AND source='foyer'", (current[1],)).fetchone()
    if row is None:
        abort(409, "Откройте точку встречи заново.")
    return row["id"]


def check_form():
    if not session.get("csrf") or not hmac.compare_digest(session["csrf"], request.form.get("csrf", "")):
        abort(403, "Обновите страницу и попробуйте ещё раз.")


def link():
    base = os.environ.get("ISKRA_BASE_URL", request.host_url).rstrip("/")
    return base + url_for("place")


def cards():
    return json.loads((ROOT / "cards.json").read_text(encoding="utf-8"))


def recommendation(goal):
    return next((card for card in cards() if goal in card["goals"]
                 and card["from"] <= today() <= card["through"]), None)


@app.get("/")
def index():
    return redirect(url_for("poster"))


@app.get("/poster")
def poster():
    base = os.environ.get("ISKRA_BASE_URL", request.host_url).rstrip("/")
    return render_template("poster.html", address=base + url_for("tempo", channel="foyer"))


@app.get("/qr.svg")
def qr():
    base = os.environ.get("ISKRA_BASE_URL", request.host_url).rstrip("/")
    output = io.BytesIO()
    qrcode.make(base + url_for("tempo", channel="foyer"), image_factory=SvgPathImage).save(output)
    return Response(output.getvalue(), mimetype="image/svg+xml")


@app.get("/q/foyer-meeting")
def foyer():
    key = visit("foyer")
    session.setdefault("csrf", secrets.token_urlsafe(24))
    answer = db().execute("SELECT goal, detail FROM answers WHERE visit=?", (key,)).fetchone()
    spark = request.cookies.get("iskra_spark")
    days = 0
    if spark and db().execute("SELECT 1 FROM spark_days WHERE spark=?", (spark,)).fetchone():
        with db():
            db().execute("INSERT OR IGNORE INTO spark_days VALUES (?, ?)", (spark, today()))
        days = db().execute("SELECT COUNT(*) FROM spark_days WHERE spark=?", (spark,)).fetchone()[0]
    result = bool(answer and request.args.get("thanks") == "1")
    card = recommendation(answer["goal"]) if result else None
    return render_template("guest.html", answer=answer, result=result, card=card, days=days,
                           csrf=session["csrf"], goals=GOALS, plan=PLAN, calendar=CALENDAR,
                           public_link=link(), mode="foyer", edit=request.args.get("edit") == "1")


@app.post("/answer")
def answer():
    check_form()
    key = foyer_id()
    goal = request.form.get("goal")
    detail = request.form.get("detail", "").strip()
    if goal not in GOALS or len(detail) > 160:
        abort(400, "Выберите цель. Уточнение должно быть не длиннее 160 символов.")
    with db():
        if request.form.get("action") == "detail":
            updated = db().execute("UPDATE answers SET detail=? WHERE visit=? AND goal='other'", (detail, key))
            if not updated.rowcount:
                abort(409, "Выберите «Другое» ещё раз.")
        else:
            db().execute("""
                INSERT INTO answers VALUES (?, ?, NULL)
                ON CONFLICT(visit) DO UPDATE SET goal=excluded.goal, detail=NULL
                WHERE answers.goal <> excluded.goal
            """, (key, goal))
    if goal == "other" and request.form.get("action") != "detail":
        return redirect(url_for("foyer", edit=1) + "#purpose", code=303)
    page = request.form.get("return_page")
    if page in PACE_SCREENS:
        return redirect(url_for("tempo", channel="foyer", page=page, saved=1), code=303)
    return redirect(url_for("foyer", thanks=1), code=303)


@app.post("/interaction")
def interaction():
    check_form()
    key = foyer_id()
    kind, goal, card_id = (request.form.get(field, "") for field in ("kind", "goal", "card"))
    if kind in {"share", "copy"}:
        goal = card_id = ""
    elif kind in {"show", "open"}:
        card = recommendation(goal)
        if not card or card["id"] != card_id:
            abort(400)
        if kind == "show":
            current = db().execute("SELECT goal FROM answers WHERE visit=?", (key,)).fetchone()
            if not current or current["goal"] != goal:
                abort(409)
        elif not db().execute("""
            SELECT 1 FROM interactions WHERE visit=? AND kind='show' AND goal=? AND card=?
        """, (key, goal, card_id)).fetchone():
            abort(409)
    else:
        abort(400)
    with db():
        db().execute("INSERT OR IGNORE INTO interactions VALUES (?, ?, ?, ?, ?)",
                     (key, kind, goal, card_id, today()))
    return "", 204


@app.post("/spark")
def spark():
    check_form()
    key = foyer_id()
    if not db().execute("SELECT 1 FROM answers WHERE visit=?", (key,)).fetchone():
        abort(403)
    response = redirect(url_for("foyer", thanks=1), code=303)
    saved = request.cookies.get("iskra_spark")
    with db():
        if request.form.get("action") == "forget":
            if saved:
                db().execute("DELETE FROM spark_days WHERE spark=?", (saved,))
            response.delete_cookie("iskra_spark")
        else:
            if not saved or not db().execute("SELECT 1 FROM spark_days WHERE spark=?", (saved,)).fetchone():
                saved = secrets.token_urlsafe(24)
            db().execute("INSERT OR IGNORE INTO spark_days VALUES (?, ?)", (saved, today()))
            response.set_cookie("iskra_spark", saved, max_age=365 * 86400, httponly=True,
                                secure=request.is_secure, samesite="Lax")
    return response


@app.get("/place/ostanovka")
def place():
    visit("shared")
    return render_template("guest.html", mode="shared", plan=PLAN, public_link=link())


@app.get("/plan")
def plan():
    visit("home")
    return render_template("guest.html", mode="home", plan=PLAN, calendar=CALENDAR)


@app.get("/staff")
def staff():
    token = os.environ.get("ISKRA_STAFF_PASSWORD")
    if token:
        auth = request.authorization
        if not auth or auth.type != "basic" or not hmac.compare_digest(auth.password or "", token):
            return Response("Введите пароль панели.", 401, {"WWW-Authenticate": 'Basic realm="Iskra"'})
    elif request.remote_addr not in {"127.0.0.1", "::1"} or request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For") or request.host.split(":")[0] not in {"localhost", "127.0.0.1"}:
        abort(403)
    start, end = request.args.get("start") or today(), request.args.get("end") or today()
    try:
        start, end = [datetime.strptime(day, "%Y-%m-%d").date().isoformat() for day in (start, end)]
    except ValueError:
        abort(400, "Введите даты в формате ГГГГ-ММ-ДД.")
    if start > end:
        abort(400, "Начало периода должно быть раньше окончания.")
    bounds = (start, end)
    sources = dict(db().execute("SELECT source, COUNT(*) FROM visits WHERE day BETWEEN ? AND ? GROUP BY source", bounds))
    counts = dict(db().execute("""
        SELECT goal, COUNT(*) FROM answers JOIN visits ON visits.id=answers.visit
        WHERE source='foyer' AND day BETWEEN ? AND ? GROUP BY goal
    """, bounds))
    interactions = db().execute("""
        SELECT shown.goal, shown.card, COUNT(*) AS shown, COUNT(opened.visit) AS opened
        FROM interactions AS shown JOIN visits ON visits.id=shown.visit
        LEFT JOIN interactions AS opened ON opened.visit=shown.visit AND opened.goal=shown.goal
            AND opened.card=shown.card AND opened.kind='open'
        WHERE shown.kind='show' AND visits.source='foyer' AND shown.day BETWEEN ? AND ?
        GROUP BY shown.goal, shown.card ORDER BY shown.goal, shown.card
    """, bounds).fetchall()
    show_mode = request.args.get("view") == "show"
    flow = [] if show_mode else db().execute("SELECT * FROM daily_flow ORDER BY day DESC").fetchall()
    from guide import PLACES
    destinations = [(PLACES[row[0]][0],row[1],row[2]) for row in db().execute("""
        SELECT card,source,COUNT(DISTINCT visit) FROM interactions JOIN visits ON id=visit
        WHERE kind='place' AND interactions.day BETWEEN ? AND ? GROUP BY card,source ORDER BY 3 DESC
    """, bounds) if row[0] in PLACES]
    choices = db().execute("""
        SELECT card,kind,source,COUNT(DISTINCT visit) AS n FROM interactions
        JOIN visits ON visits.id=interactions.visit
        WHERE kind IN ('pace','activity') AND interactions.day BETWEEN ? AND ?
        GROUP BY card,kind,source ORDER BY kind DESC,n DESC,card
    """,bounds).fetchall()
    page_events = db().execute("SELECT page, source, COUNT(*) AS hits, COUNT(DISTINCT visit) AS sessions FROM page_events JOIN visits ON visits.id=page_events.visit WHERE page_events.day BETWEEN ? AND ? GROUP BY page,source ORDER BY hits DESC", bounds).fetchall()
    return render_template("staff.html", page_events=page_events, start=start, end=end, sources=sources, destinations=destinations, choices=choices, show_mode=show_mode, labels=PACE_LABELS,
                           counts=counts, goals=GOALS, interactions=interactions,
                           cards={card["id"]: card["title"] for card in cards()}, flow=flow)


from guide import install
install(app, db, visit, check_form, today)

# The public prototype and the live guide use the same editorial content.
WALK_HTML = (ROOT / "walks.html").read_text(encoding="utf-8-sig")
PACE_LABELS = dict(re.findall(r'class="choice" href="#(\w+)"><strong>([^<]+?) ↗</strong>', WALK_HTML))
PACE_SCREENS = dict(re.findall(r'<section id="(\w+)"[^>]*>(.*?)</section>', WALK_HTML, re.S))


@app.get("/visit/<channel>")
def tempo(channel):
    if channel not in ("foyer", "home"):
        abort(404)
    page = request.args.get("page", "walks")
    if page not in PACE_SCREENS:
        abort(404)
    key = visit(channel)
    token = session.setdefault("csrf", secrets.token_urlsafe(24))
    with db():
        db().execute("INSERT INTO page_events(visit,page,day) VALUES (?,?,?)", (key,page,today()))
    content = PACE_SCREENS[page].replace('src="static/places/', 'src="/static/places/')
    leaf = 'class="choice"' not in content
    metric_page = page[3:] if page.startswith("fig") else page
    if metric_page in ("quick", "slow") or leaf:
        kind = "activity" if leaf else "pace"
        with db():
            db().execute("INSERT OR IGNORE INTO interactions VALUES (?, ?, '', ?, ?)",
                         (key,kind,metric_page,today()))
    content = re.sub(r'href="#(\w+)"', lambda m: 'href="' + url_for("tempo",channel=channel,page=m[1]) + '"', content)
    if leaf and channel == "foyer":
        content += render_template("purpose.html", csrf=token, goals=GOALS, page=page,
                                   saved=request.args.get("saved") == "1")
    return WALK_HTML.split("<section",1)[0] + f'<section id="{page}">' + content + "</section></main></html>"

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Локальный запуск Искры")
    parser.add_argument("--import-flow", type=Path)
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    initialize()
    if args.import_flow:
        print(f"Импортировано строк: {import_flow(args.import_flow, args.sample)}")
    else:
        app.run(host=args.host, port=args.port)


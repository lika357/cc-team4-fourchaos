"""Сквозная проверка HTTP-маршрутов и SQLite в отдельной временной базе."""

import argparse
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from datetime import date, timedelta
from unittest.mock import patch

from app import app, import_flow, initialize, today


def snapshot():
    with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
        return connection.execute("SELECT * FROM daily_flow ORDER BY day").fetchall()


def verify(source):
    app.config["TESTING"] = True
    initialize()
    assert import_flow(source, sample=source.name == "sample-flow.csv")
    before = snapshot()
    import_flow(source, sample=source.name == "sample-flow.csv")
    assert snapshot() == before, "Повторный импорт изменил строки"
    guest = app.test_client()
    staff = app.test_client()
    assert b"<svg" in guest.get("/qr.svg").data
    page = guest.get("/q/foyer-meeting").get_data(as_text=True)
    assert page.index("Поделиться точкой") < page.index("А что привело вас")
    assert guest.get("/q/foyer-meeting").status_code == 200
    with guest.session_transaction() as browser:
        csrf = browser["csrf"]
    assert guest.post("/interaction", data={"csrf": csrf, "kind": "share"}).status_code == 204
    with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
        assert connection.execute("SELECT COUNT(*) FROM answers").fetchone() == (0,)
    work = {"csrf": csrf, "goal": "work_study"}
    for _ in range(2):
        response = guest.post("/answer", data=work, follow_redirects=True)
        assert "Перерыв на 10 минут" in response.get_data(as_text=True)
    assert "<strong>1 · 100%</strong>" in staff.get("/staff").get_data(as_text=True)
    card = dict(work, card="break")
    for kind in ("show", "show", "open", "open"):
        assert guest.post("/interaction", data=dict(card, kind=kind)).status_code == 204
    assert "с открытием — 1 (100%)" in staff.get("/staff").get_data(as_text=True)
    guest.post("/answer", data=dict(work, goal="meet"))
    assert guest.get("/plan").status_code == 200
    shared = guest.get("/place/ostanovka").get_data(as_text=True)
    assert "А что привело" not in shared
    with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
        assert connection.execute("SELECT goal FROM answers").fetchall() == [("meet",)]
        assert connection.execute("SELECT DISTINCT goal FROM interactions WHERE card='break'").fetchall() == [("work_study",)]
        assert connection.execute("SELECT COUNT(*) FROM visits WHERE source='foyer'").fetchone() == (1,)
    guest.post("/answer", data=dict(work, goal="other"))
    other = dict(work, goal="other", action="detail")
    assert guest.post("/answer", data=dict(other, detail="я" * 161)).status_code == 400
    assert guest.post("/answer", data=dict(other, detail="Жду ребёнка после занятия")).status_code == 303
    guest.post("/answer", data=work)
    with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
        assert connection.execute("SELECT goal, detail FROM answers").fetchall() == [("work_study", None)]
    assert guest.post("/spark", data={"csrf": csrf, "action": "save"}).status_code == 303
    guest.get("/q/foyer-meeting")
    with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
        assert connection.execute("SELECT COUNT(*) FROM spark_days").fetchone() == (1,)
    tomorrow = (date.fromisoformat(today()) + timedelta(days=1)).isoformat()
    with patch("app.today", return_value=tomorrow):
        guest.get("/plan")
        guest.get("/place/ostanovka")
        with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
            assert connection.execute("SELECT COUNT(*) FROM spark_days").fetchone() == (1,)
        assert "Ваша вторая отметка" in guest.get("/q/foyer-meeting").get_data(as_text=True)
        assert guest.post("/answer", data=work).status_code == 303
        assert guest.post("/spark", data={"csrf": csrf, "action": "forget"}).status_code == 303
    with closing(sqlite3.connect(app.config["DATABASE"])) as connection:
        assert connection.execute("SELECT COUNT(*) FROM spark_days").fetchone() == (0,)
    assert snapshot() == before
    assert staff.get("/staff", environ_base={"REMOTE_ADDR": "192.0.2.1"}).status_code == 403
    print(f"Проверено: одна цель, один показ и одно открытие, все {len(before)} строк потока неизменны.")
    for day, central, parking, scans, _ in before:
        if day in {"2026-10-24", "2026-10-25", "2026-10-26"}:
            print(day, central + parking if central is not None and parking is not None else "Нет данных", scans)
    print(f"Дата текущих сессий: {today()}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path, nargs="?", default=Path("sample-flow.csv"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        app.config["DATABASE"] = str(Path(directory) / "verification.sqlite3")
        verify(args.csv)


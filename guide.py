"""Мобильный путеводитель и агрегаты выбранных мест."""
import secrets
import json
from pathlib import Path
from flask import abort, redirect, render_template, request, session, url_for

QUESTIONS = {
    "work_study": "Хочу поработать или поучиться. Где сесть?",
    "walk": "Хочу прогуляться. Какой маршрут выбрать?",
    "photo": "Хочу сделать фото. Где найти интересный ракурс?",
    "meet": "Хочу встретиться. Где удобный ориентир?",
    "culture_event": "Хочу на выставку. Что посмотреть?",
    "with_child": "Я с ребёнком. Куда заглянуть?",
    "other": "Другое",
}
PLACES = {
    "reading": ("Читальный зал", "Тихая самостоятельная работа с книгами.", "Найдите Библиотеку на официальном плане. Внутри обратитесь к столу библиотекаря, если все места заняты. Верхнюю одежду сдайте в гардероб.", "library", "5abe1dd2e29a35064caa7acae37bd875"),
    "accessible": ("Рабочее место для незрячих гостей", "Компьютер с программами экранного доступа и дисплеем Брайля.", "Место находится внутри Библиотеки. Заранее выберите дату и время по ссылке в разделе доступности, затем обратитесь к библиотекарю.", "accessibility", "bcea3739797c558bcd7060735ebb885a"),
    "grove": ("Берёзовая роща", "Прогулка к смотровой площадке.", "Найдите Рощу на плане территории. Тропа между деревьями ведёт на Бельведер вдоль Патриаршего моста.", "floor-plan", ""),
    "cafe": ("Кафе «Остановка»", "Ориентир для встречи с друзьями или коллегами.", "Откройте на плане подпись «Кафе „Остановка“». Отправьте другу ссылку на точку встречи.", "floor-plan", ""),
    "calendar": ("Программа на день", "Выберите выставку или событие.", "Откройте календарь, выберите дату и карточку события. В ней указаны площадка и условия посещения.", "calendar", ""),
    "atelier": ("Ателье", "Творческие занятия для детей и взрослых.", "Найдите Ателье на плане здания. Перед посещением проверьте возраст и регистрацию выбранного занятия.", "atelier/visit-options", ""),
    "info": ("Стойка информации", "Задайте свой вопрос сотруднику.", "Пройдите к Проспекту на первом этаже. Здесь находится стойка информации. Напротив расположены тактильные модели здания.", "accessibility", ""),
}
PLACES.update({
    "stairs": ("Лестница к Библиотеке", "Внутри · портрет с линиями пролётов.", "На первом этаже найдите стойку информации. Справа от неё, возле гардероба, начинается лестница к Библиотеке на втором этаже. Для портрета встаньте сбоку от прохода и оставьте ступени свободными.", "accessibility/typhlo-routes-inside-ges-2", ""),
    "view": ("Бельведер", "На улице · панорама Дома культуры.", "Пройдите через Рощу по тропе к смотровой площадке вдоль Патриаршего моста. Попробуйте горизонтальный кадр со зданием и городом на дальнем плане.", "around", ""),
    "square": ("Площадь перед фасадом", "На улице · архитектура крупным планом.", "Найдите Площадь перед главным фасадом со стороны Болотной набережной. Отойдите от входного потока и соберите в кадре ритм больших окон.", "around", ""),
    "water": ("Спуск у канала", "На улице · прогулка у воды.", "От Площади направляйтесь к Водоотводному каналу. На Спуске можно остановиться у воды и посмотреть на набережную.", "around", ""),
    "avenue": ("Проспект", "Внутри · прогулка по центральному пространству.", "Начните у стойки информации на первом этаже. Пройдите вдоль Проспекта и посмотрите вверх на платформы. Вернуться можно тем же путём.", "floor-plan", ""),
})
OPTIONS = {
    "work_study": ("reading", "accessible"), "walk": ("avenue", "grove", "water", "view"),
    "photo": ("stairs", "square", "grove", "view"), "meet": ("cafe",),
    "culture_event": ("calendar",), "with_child": ("atelier",), "other": ("info",),
}
GALLERY = json.loads(Path(__file__).with_name("photos.json").read_text(encoding="utf8"))


def install(app, db, visit, check_form, today):
    @app.route("/guide/<channel>", methods=["GET", "POST"])
    def guide(channel):
        if channel not in ("foyer", "home"):
            abort(404)
        key = visit(channel)
        session.setdefault("csrf", secrets.token_urlsafe(24))
        goal = request.args.get("goal")
        if goal == "walk_photo":
            goal = "walk"
        place = request.args.get("place")
        if goal is not None and goal not in QUESTIONS:
            abort(404)
        if place and place not in OPTIONS.get(goal, ()):
            abort(404)
        if request.method == "POST":
            check_form()
            goal = request.form.get("goal")
            if goal not in QUESTIONS:
                abort(400)
            if channel == "foyer":
                with db():
                    db().execute("INSERT INTO answers VALUES (?, ?, NULL) ON CONFLICT(visit) DO UPDATE SET goal=excluded.goal,detail=NULL WHERE answers.goal<>excluded.goal", (key,goal))
            return redirect(url_for("guide", channel=channel, goal=goal), 303)
        if place:
            with db():
                db().execute("INSERT OR IGNORE INTO interactions VALUES (?, 'place', ?, ?, ?)", (key,goal,place,today()))
        return render_template("guide.html", channel=channel, questions=QUESTIONS, options=OPTIONS,
                               places=PLACES, gallery=GALLERY, goal=goal, place=place, csrf=session["csrf"])

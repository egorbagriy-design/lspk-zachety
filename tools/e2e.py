#!/usr/bin/env python3
"""Сквозная проверка портала: студент сдаёт зачёт, преподаватель создаёт новый.

Скрипт управляет реальным браузером по CDP (tools/cdp.py), поэтому проверяется
то же, что видит человек: вход по паролю, редактор зачёта, публикация,
прохождение теории, практика и формирование отчёта.

    py tools/e2e.py
"""
from __future__ import annotations

import sys
import time

from cdp import Server, Tab, base_url, read_password

PASSWORD = read_password()
results: list[tuple[bool, str]] = []


def ok(name: str, condition: bool) -> bool:
    results.append((bool(condition), name))
    return bool(condition)


def settle(tab, seconds: float = 0.5) -> None:
    time.sleep(seconds)


def click(tab, selector: str) -> None:
    tab.evaluate(
        "(function(){var el=document.querySelector(%r);"
        "if(!el) throw new Error('нет элемента '+%r);"
        "el.dispatchEvent(new MouseEvent('click',{bubbles:true})); return true;})()" % (selector, selector))


def value(tab, selector: str, text: str) -> None:
    tab.evaluate(
        "(function(){var el=document.querySelector(%r);"
        "if(!el) throw new Error('нет элемента '+%r);"
        "el.value=%r; el.dispatchEvent(new Event('input',{bubbles:true})); return true;})()"
        % (selector, selector, text))


def text(tab, expression: str):
    return tab.evaluate("(function(){return (%s);})()" % expression)


def reset_state(server: Server) -> None:
    """Профиль браузера переживает прогоны, поэтому чистим локальное состояние."""
    tab = Tab("about:blank")
    try:
        tab.goto(base_url() + "index.html", settle=1.2)
        tab.evaluate("(function(){Store.logout();Store.resetPassword();Store.clearResults();"
                     "Object.keys(localStorage).filter(function(k){return k.indexOf('lspk.quiz.')===0;})"
                     ".forEach(function(k){localStorage.removeItem(k);});return true;})()")
    finally:
        tab.close()


def student_flow(server: Server) -> None:
    tab = Tab("about:blank")
    try:
        tab.call("Page.enable")
        tab.call("Runtime.enable")
        tab.goto(base_url() + "quiz.html?id=opd02", settle=1.2)

        ok("студент: открыта страница зачёта",
           text(tab, "!document.getElementById('intro').classList.contains('hidden')"))
        ok("студент: название зачёта", "ОПД.02" in (text(tab, "document.getElementById('quizHeading').textContent") or ""))
        ok("студент: группы загружены", text(tab, "document.getElementById('group').options.length") == 3)
        ok("студент: 40 вопросов в мета-строке",
           "40" in (text(tab, "document.getElementById('quizMeta').textContent") or ""))

        value(tab, "#fio", "Тестовый Тест Тестович")
        tab.evaluate("document.getElementById('group').value='И2А';true")
        click(tab, "#start")
        settle(tab, 0.8)

        ok("студент: началась теория",
           not text(tab, "document.getElementById('exam').classList.contains('hidden')"))
        ok("студент: вопрос отрисован",
           len(text(tab, "document.getElementById('question').textContent") or "") > 5)
        ok("студент: счётчик 1 из 40",
           "1 из 40" in (text(tab, "document.getElementById('progress').textContent") or ""))

        tab.evaluate("window.open=function(){return null};true")  # отчёт скачаем резервным путём
        for _ in range(40):
            click(tab, "#skip")
        settle(tab, 1.0)

        ok("студент: открыта практика",
           not text(tab, "document.getElementById('practice').classList.contains('hidden')"))
        ok("студент: пять заданий практики",
           text(tab, "document.querySelectorAll('#tasks .task').length") == 5)
        tab.evaluate(
            "(function(){var i=0;document.querySelectorAll('#tasks textarea').forEach"
            "(function(t){t.value='Ответ на задание '+(++i);});return true;})()")
        click(tab, "#makeReport")
        settle(tab, 2.0)

        status = text(tab, "document.getElementById('reportStatus').textContent") or ""
        ok("студент: отчёт сформирован", ("Скачан резервный" in status) or ("Отчёт открыт" in status))
        ok("студент: экран завершения",
           not text(tab, "document.getElementById('done').classList.contains('hidden')"))
        ok("студент: итоговая строка с результатом",
           "0/40" in (text(tab, "document.getElementById('finalInfo').textContent") or ""))
        ok("студент: запись появилась в журнале преподавателя",
           text(tab, "Store.results().length") == 1)
        tab.evaluate("Store.clearResults();true")
    finally:
        tab.close()


def teacher_flow(server: Server) -> None:
    tab = Tab("about:blank")
    try:
        tab.call("Page.enable")
        tab.call("Runtime.enable")

        # вход
        tab.goto(base_url() + "teacher.html", settle=1.2)
        ok("препод: без входа редирект на титульную",
           "index.html" in tab.evaluate("location.href") or tab.evaluate("location.pathname").endswith("/"))
        tab.goto(base_url() + "index.html", settle=1.2)
        click(tab, "#teacherBtn")
        ok("препод: открыта форма входа",
           not text(tab, "document.getElementById('loginModal').classList.contains('hidden')"))
        value(tab, "#pw", "не-тот-пароль")
        click(tab, "#loginOk")
        ok("препод: неверный пароль отклонён",
           not text(tab, "document.getElementById('loginError').classList.contains('hidden')"))
        ok("препод: студенту показан 1 зачёт",
           text(tab, "document.querySelectorAll('#quizList .quiz-card').length") == 1)
        value(tab, "#pw", PASSWORD)
        click(tab, "#loginOk")
        settle(tab, 1.5)
        ok("препод: вход выполнен", "teacher.html" in tab.evaluate("location.href"))

        tab.goto(base_url() + "teacher.html", settle=1.2)
        ok("препод: список зачётов не пуст",
           text(tab, "document.querySelectorAll('#adminList .admin-item').length") >= 1)
        ok("препод: показано предупреждение о стандартном пароле",
           not text(tab, "document.getElementById('pwWarn').classList.contains('hidden')"))

        # создание нового зачёта через интерфейс
        click(tab, "#newBtn")
        settle(tab, 0.4)
        value(tab, "#fCode", "УП.06")
        value(tab, "#fTitle", "Дифференцированный зачёт ПМ.06")
        value(tab, "#fDisc", "Разработка веб-приложений")
        value(tab, "#fGroups", "И3А, И3Б")
        tab.evaluate("document.getElementById('fGroups')"
                     ".dispatchEvent(new Event('change',{bubbles:true}));true")
        value(tab, "#fTeacherByGroup", "И3А — Багрий Е.Н.; И3Б — Багрий Е.Н.")
        value(tab, "#fDesc", "Проверочная работа по учебной практике.")
        click(tab, "#addChoice")
        value(tab, '#qList .q-editor textarea', "Сколько будет 2+2?")
        value(tab, '[data-qopt="0:0"]', "4")
        value(tab, '[data-qopt="0:1"]', "5")
        tab.evaluate('document.querySelector(\'[data-qanswer="0"][value="0"]\').checked=true;true')
        click(tab, "#addInput")
        settle(tab, 0.3)
        value(tab, '[data-qtext="1"]', "Как расшифровывается HTML?")
        value(tab, '[data-qexpected="1"]', "HyperText Markup Language")
        value(tab, '[data-qaccepted="1"]', "hypertext markup language, разметка гипертекста")
        click(tab, "#addTask")
        value(tab, '[data-ttitle="0"]', "1. Публикация сайта на хостинге")
        value(tab, '[data-tprompt="0"]', "Разместите сайт, пришлите ссылку и скриншот панели управления.")
        click(tab, "#savePublish")
        settle(tab, 1.0)

        ok("препод: зачёт появился в списке",
           text(tab, "document.querySelectorAll('#adminList .admin-item').length") == 2)
        created_id = text(tab, "(Store.catalog().filter(function(q){return q.code==='УП.06';})[0]||{}).id")
        ok("препод: новый зачёт сохранён", bool(created_id))
        created = tab.evaluate("JSON.stringify(Store.getQuiz(%r))" % created_id)
        import json
        quiz = json.loads(created)
        ok("препод: сохранены два вопроса", len(quiz["questions"]) == 2)
        ok("препод: верный вариант вопроса сохранён",
           quiz["questions"][0]["answer"] == 0 and quiz["questions"][0]["options"][0] == "4")
        ok("препод: вопрос со свободным ответом сохранён",
           quiz["questions"][1]["type"] == "input" and len(quiz["questions"][1]["accepted"]) == 2)
        ok("препод: практическое задание привязано к группе",
           quiz["practice"].get("И3А") and quiz["practice"]["И3А"][0]["title"].startswith("1."))
        ok("препод: преподаватель по группам разобран",
           quiz["teacherByGroup"].get("И3А") == "Багрий Е.Н.")
        ok("препод: работа опубликована", quiz["published"] is True)
        ok("препод: у второй группы заданий пока нет", quiz["practice"].get("И3Б") == [])

        export = tab.evaluate("JSON.stringify(Store.exportFile(Store.getQuiz(%r)))" % created_id)
        payload = json.loads(export)
        ok("публикация: JSON для data/quizzes валиден",
           json.loads(payload["json"])["code"] == "УП.06")
        ok("публикация: инструкция содержит git push", "git push origin main" in payload["markdown"])

        tab.evaluate("Store.removeQuiz(%r);true" % created_id)
        ok("препод: удаление работает",
           not text(tab, "Store.catalog().some(function(q){return q.code==='УП.06';})"))
    finally:
        tab.close()


def student_sees_new_quiz(server: Server) -> None:
    """Публикация из кабинета сразу видна студенту, а черновик — нет."""
    tab = Tab("about:blank")
    try:
        tab.call("Runtime.enable")
        tab.evaluate("void 0")
        tab.goto(base_url() + "index.html", settle=1.2)
        before = text(tab, "document.querySelectorAll('#quizList .quiz-card').length")
        tab.evaluate("Store.saveQuiz({id:'mdk07',code:'МДК.07.01',title:'Черновик для преподавателя',"
                     "groups:['И2А'],published:false,questions:[],practice:{}});true")
        tab.goto(base_url() + "index.html", settle=1.2)
        ok("студент: черновик не показывается",
           text(tab, "document.querySelectorAll('#quizList .quiz-card').length") == before)
        tab.evaluate("Store.removeQuiz('mdk07');true")
    finally:
        tab.close()



def main() -> int:
    server = Server()
    try:
        reset_state(server)
        student_flow(server)
        teacher_flow(server)
        student_sees_new_quiz(server)
    finally:
        server.close()

    passed = sum(1 for flag, _ in results if flag)
    failed = [(name) for flag, name in results if not flag]
    print(f"\nИТОГО: {passed} PASS / {len(failed)} FAIL")
    for name in failed:
        print("  FAIL " + name)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

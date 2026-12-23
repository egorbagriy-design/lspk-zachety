#!/usr/bin/env python3
"""Сквозная проверка оболочки экзаменов ПМ.06.

Проверяет то же, что видит студент: список экзаменов, отказ на неверный пароль,
расшифровку верным паролем и работу экзамена внутри страницы.
Браузер управляется по CDP (tools/cdp.py).

    py tools/e2e_exams.py
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from cdp import Server, Tab, base_url, read_exam_passwords

results: list[tuple[bool, str]] = []


def ok(name: str, condition: bool) -> bool:
    results.append((bool(condition), name))
    return bool(condition)


def submit(tab: Tab, password: str) -> None:
    tab.evaluate("document.getElementById('password').value=%r;"
                 "document.getElementById('loginForm')"
                 ".dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));true" % password)


def frame_text(tab: Tab, expression: str):
    """Выражение внутри документа экзамена: доступны f, d и w."""
    return tab.evaluate("(function(){var f=document.getElementById('examFrame');"
                        "if(!f.contentDocument) return null;"
                        "var d=f.contentDocument, w=f.contentWindow;"
                        "return (%s);})()" % expression)


def exam_flow(server: Server, exam_id: str, password: str, index: int,
              other_password: str = "") -> None:
    tab = Tab("about:blank")
    try:
        tab.call("Runtime.enable")
        tab.call("Log.enable")
        tab.goto(base_url() + "exam.html", settle=2.0)

        ok(f"экзамен {index + 1}: список экзаменов загружен",
           tab.evaluate("document.querySelectorAll('#examList .exam-card').length") == 2)
        ok(f"экзамен {index + 1}: заголовок оболочки",
           "Экзамен по модулю ПМ.06" in (tab.evaluate("document.title") or ""))

        tab.evaluate(f"document.querySelectorAll('#examList button')[{index}].click();true")
        ok(f"экзамен {index + 1}: открыта форма входа",
           not tab.evaluate("document.getElementById('gate').classList.contains('hidden')"))
        ok(f"экзамен {index + 1}: в форме назван модуль",
           "ПМ.06" in (tab.evaluate("document.getElementById('gateExamTitle').textContent") or ""))

        submit(tab, "неверный-пароль")
        time.sleep(5)
        ok(f"экзамен {index + 1}: неверный пароль отклонён",
           "Неверный пароль" in (tab.evaluate("document.getElementById('gateError').textContent") or ""))
        ok(f"экзамен {index + 1}: экзамен не открылся",
           tab.evaluate("document.getElementById('examFrame').classList.contains('hidden')"))

        if other_password:
            # пароль от соседнего экзамена не должен открывать этот
            submit(tab, other_password)
            time.sleep(6)
            ok(f"экзамен {exam_id}: пароль другого экзамена отклонён",
               "Неверный пароль" in (tab.evaluate("document.getElementById('gateError').textContent") or "")
               and tab.evaluate("document.getElementById('examFrame').classList.contains('hidden')"))

        submit(tab, password)
        time.sleep(8)
        ok(f"экзамен {index + 1}: верный пароль открыл экзамен",
           not tab.evaluate("document.getElementById('examFrame').classList.contains('hidden')"))
        ok(f"экзамен {index + 1}: материалы загружены в iframe",
           bool(frame_text(tab, "f.contentDocument.title")))

        # в headless браузер отклоняет полноэкранный режим без жеста пользователя,
        # поэтому для проверки логики он подменяется
        tab.evaluate("(function(){var w=document.getElementById('examFrame').contentWindow;"
                     "w.Element.prototype.requestFullscreen=function(){return Promise.resolve()};"
                     "w.alert=function(m){w.__alerts=(w.__alerts||[]).concat(String(m))};return true;})()")
        tab.evaluate("(function(){var d=document.getElementById('examFrame').contentDocument;"
                     "d.getElementById('surname').value='Иванов';"
                     "d.getElementById('firstname').value='Иван';"
                     "d.getElementById('variant').value='1';"
                     "d.getElementById('ticket').value='7';"
                     "d.getElementById('start').click();return true;})()")
        time.sleep(2)
        ok(f"экзамен {index + 1}: экзамен начался",
           not frame_text(tab, "d.getElementById('exam').classList.contains('hidden')"))
        # таймер успевает тикнуть, поэтому проверяем формат 8x:xx / 90:00
        ok(f"экзамен {index + 1}: таймер запущен",
           re.match(r"^(90:00|[89]\d:\d\d)$", frame_text(tab, "d.getElementById('timer').textContent") or "") is not None)
        ok(f"экзамен {index + 1}: 60 заданий",
           "1 из 60" in (frame_text(tab, "d.getElementById('counter').textContent") or ""))
        ok(f"экзамен {index + 1}: вопрос отрисован",
           len(frame_text(tab, "d.getElementById('question').textContent") or "") > 20)

        errors = [e for e in tab.console_errors() if "Password field" not in e]
        ok(f"экзамен {index + 1}: без ошибок консоли", not errors)
    finally:
        tab.close()


def guard_flow(server: Server) -> None:
    """Файлы экзаменов отдаются только в зашифрованном виде."""
    tab = Tab("about:blank")
    try:
        tab.call("Runtime.enable")
        tab.goto(base_url() + "exam.html", settle=2.0)
        catalog = json.loads(tab.evaluate(
            "fetch('data/exams.json').then(function(r){return r.text()})"))
        ok("защита: каталог содержит оба экзамена", len(catalog["exams"]) == 2)
        salts = [exam.get("salt", "") for exam in catalog["exams"]]
        ok("защита: у каждого экзамена своя соль",
           all(salts) and len(set(salts)) == len(salts))
        for exam in catalog["exams"]:
            body = tab.evaluate("fetch(%r).then(function(r){return r.text()})" % exam["file"])
            ok(f"защита: {exam['id']} нечитаем без пароля",
               "<html" not in body and "<!doctype" not in body.lower())
        raw = tab.evaluate("fetch('data/exams/mdk06-01-02.bin').then(function(r){return r.status})")
        ok("защита: шифртекст отдаётся сервером (200)", raw == 200)
    finally:
        tab.close()


def main() -> int:
    passwords = read_exam_passwords()
    if len(passwords) < 2:
        print("Нет паролей обоих экзаменов в build/exam-credentials.txt — "
              "задайте: py tools/build_exams.py")
        return 1
    if len(set(passwords.values())) < 2:
        print("ВНИМАНИЕ: пароли экзаменов совпадают — каждый экзамен должен иметь свой пароль")
    first = passwords.get("mdk06-01-02", "")
    second = passwords.get("mdk06-03-04", "")
    if not first or not second:
        print("В build/exam-credentials.txt нет пароля одного из экзаменов:", ", ".join(passwords))
        return 1

    server = Server()
    try:
        guard_flow(server)
        exam_flow(server, "mdk06-01-02", first, 0, second)
        exam_flow(server, "mdk06-03-04", second, 1, first)
    finally:
        server.close()

    passed = sum(1 for flag, _ in results if flag)
    failed = [name for flag, name in results if not flag]
    print(f"\nИТОГО: {passed} PASS / {len(failed)} FAIL")
    for name in failed:
        print("  FAIL " + name)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Проверка опубликованного сайта: пароль нигде не виден, вход работает."""
import json
import re
import time
import urllib.request

from cdp import Server, Tab, read_password, read_exam_password, base_url

SITE = "https://egorbagriy-design.github.io/lspk-zachety/"
PASSWORD = read_password()
EXAM_PASSWORD = read_exam_password()
results = []


def ok(name, cond):
    results.append((bool(cond), name))


def get(path: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(SITE + path,
                                                       headers={"User-Agent": "ci"}),
                                timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


server = Server()
try:
    home = get("index.html")
    store = get("assets/js/store.js")
    access = get("data/access.js")
    teacher = get("teacher.html")

    ok("титульная: прежний пароль не опубликован", "lspk" + "2026" not in home)
    if PASSWORD:
        ok("титульная: текущий пароль не опубликован", PASSWORD not in home)
        ok("титульная: фрагмента пароля нет", PASSWORD[:4] not in home)
    ok("store.js: пароля нет", "lspk" + "2026" not in store and (PASSWORD or "zz") not in store)
    match = re.search(r"window\.QUIZ_ACCESS\s*=\s*(\{.*?\})", access, re.S)
    fields = set(json.loads(match.group(1)).keys()) if match else set()
    ok("access.js: объект — только соль, итерации и хэш",
       fields == {"salt", "iterations", "hash"})
    ok("teacher.html: подсказки с паролем нет", "lspk" + "2026" not in teacher)

    tab = Tab("about:blank")
    try:
        tab.call("Runtime.enable")
        tab.goto(SITE, settle=3.0)
        ok("на живом сайте неверный пароль отклонён", (lambda: (
            tab.evaluate("document.getElementById('teacherBtn').click();true"),
            tab.evaluate("document.getElementById('pw').value='неверный';"
                         "document.getElementById('loginOk').click();true"),
            time.sleep(1.2),
            not tab.evaluate("document.getElementById('loginError').classList.contains('hidden')"),
        )[-1])())
        tab.evaluate("document.getElementById('pw').value=%r;"
                     "document.getElementById('loginOk').click();true" % PASSWORD)
        time.sleep(2.5)
        ok("на живом сайте вход по новому паролю работает",
           "teacher.html" in tab.evaluate("location.href"))
        ok("в кабинете нет текста с паролем",
           "lspk" + "2026" not in tab.evaluate("document.body.innerText"))
        if PASSWORD:
            ok("в кабинете нет текущего пароля", PASSWORD not in tab.evaluate("document.body.innerText"))
    finally:
        tab.close()

    # оболочка экзаменов ПМ.06
    if EXAM_PASSWORD:
        exam_html = get("exam.html")
        exam_js = get("assets/js/exam.js")
        ok("exam.html: пароль экзаменов не опубликован", EXAM_PASSWORD not in exam_html)
        ok("exam.js: пароль экзаменов не опубликован", EXAM_PASSWORD not in exam_js)
        blob = urllib.request.urlopen(
            urllib.request.Request(SITE + "data/exams/mdk06-01-02.bin", headers={"User-Agent": "ci"}),
            timeout=30).read()
        ok("экзамен отдаётся только шифртекстом", b"<html" not in blob[:200].lower())

        gate = Tab("about:blank")
        try:
            gate.call("Runtime.enable")
            gate.goto(SITE + "exam.html", settle=4.0)
            ok("оболочка экзаменов: показаны оба экзамена",
               gate.evaluate("document.querySelectorAll('#examList .exam-card').length") == 2)
            ok("оболочка экзаменов: заголовок ПМ.06",
               "ПМ.06" in (gate.evaluate("document.querySelector('.hero h1').textContent") or ""))
            gate.evaluate("document.querySelectorAll('#examList button')[0].click();true")
            gate.evaluate("document.getElementById('password').value='неверный';"
                          "document.getElementById('loginForm')"
                          ".dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));true")
            time.sleep(6)
            ok("оболочка экзаменов: неверный пароль отклонён",
               "Неверный пароль" in (gate.evaluate("document.getElementById('gateError').textContent") or ""))
            gate.evaluate("document.getElementById('password').value=%r;"
                          "document.getElementById('loginForm')"
                          ".dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));true" % EXAM_PASSWORD)
            time.sleep(12)
            ok("оболочка экзаменов: вход по паролю открывает экзамен",
               not gate.evaluate("document.getElementById('examFrame').classList.contains('hidden')"))
            ok("оболочка экзаменов: материалы загружены", bool(gate.evaluate(
                "(function(){var f=document.getElementById('examFrame');"
                "try{return f.contentDocument.title}catch(e){return null}})()")))
        finally:
            gate.close()
    else:
        print("ВНИМАНИЕ: build/exam-credentials.txt нет — оболочка экзаменов не проверяется")
finally:
    server.close()

passed = sum(1 for flag, _ in results if flag)
print(f"ИТОГО: {passed} PASS / {len(results) - passed} FAIL")
for flag, name in results:
    if not flag:
        print("  FAIL " + name)

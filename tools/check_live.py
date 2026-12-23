"""Проверка опубликованного сайта: пароль нигде не виден, вход работает."""
import json
import re
import time
import urllib.request

from cdp import Server, Tab, read_password, read_exam_passwords, base_url

SITE = "https://egorbagriy-design.github.io/lspk-zachety/"
PASSWORD = read_password()
EXAM_PASSWORDS = read_exam_passwords()
results = []


def ok(name, cond):
    results.append((bool(cond), name))


def fetch(path: str) -> bytes:
    """GitHub Pages иногда рвёт соединение — повторяем запрос."""
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(SITE + path,
                                                               headers={"User-Agent": "ci"}),
                                        timeout=30) as resp:
                return resp.read()
        except OSError as exc:
            last = exc
            time.sleep(2 + attempt * 2)
    raise SystemExit(f"не удалось скачать {path}: {last}")


def get(path: str) -> str:
    return fetch(path).decode("utf-8", "replace")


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
        # профиль браузера общий, поэтому сессия кабинета сбрасывается: проверяем именно ввод пароля
        tab.evaluate("(function(){try{localStorage.removeItem('lspk.session')}catch(e){}"
                     "var b=document.getElementById('teacherBtn');if(b)b.click();return true})()")
        time.sleep(0.5)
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

    # оболочка экзаменов ПМ.06: пароли у экзаменов разные
    if len(EXAM_PASSWORDS) >= 2:
        exam_html = get("exam.html")
        exam_js = get("assets/js/exam.js")
        for exam_id, value in EXAM_PASSWORDS.items():
            ok(f"exam.html: пароль {exam_id} не опубликован", value not in exam_html)
            ok(f"exam.js: пароль {exam_id} не опубликован", value not in exam_js)
        ok("пароли экзаменов различаются", len(set(EXAM_PASSWORDS.values())) == len(EXAM_PASSWORDS))
        catalog = json.loads(get("data/exams.json"))
        salts = [item.get("salt", "") for item in catalog["exams"]]
        ok("data/exams.json: у каждого экзамена своя соль",
           all(salts) and len(set(salts)) == len(salts))
        for item in catalog["exams"]:
            blob = fetch(item["file"])
            ok(f"{item['id']}: отдаётся только шифртекст", b"<html" not in blob[:200].lower())

        first = EXAM_PASSWORDS.get("mdk06-01-02", "")
        second = EXAM_PASSWORDS.get("mdk06-03-04", "")

        def enter(password: str) -> None:
            gate.evaluate("document.getElementById('password').value=%r;"
                          "document.getElementById('loginForm')"
                          ".dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));true" % password)

        gate = Tab("about:blank")
        try:
            gate.call("Runtime.enable")
            gate.goto(SITE + "exam.html", settle=6.0)
            for _ in range(20):
                if gate.evaluate("document.querySelectorAll('#examList .exam-card').length") == 2:
                    break
                time.sleep(0.5)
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
            if second:
                enter(second)
                time.sleep(8)
                ok("оболочка экзаменов: пароль второго экзамена не открывает первый",
                   "Неверный пароль" in (gate.evaluate("document.getElementById('gateError').textContent") or "")
                   and gate.evaluate("document.getElementById('examFrame').classList.contains('hidden')"))
            enter(first)
            time.sleep(12)
            ok("оболочка экзаменов: вход по паролю открывает экзамен",
               not gate.evaluate("document.getElementById('examFrame').classList.contains('hidden')"))
            ok("оболочка экзаменов: материалы загружены", bool(gate.evaluate(
                "(function(){var f=document.getElementById('examFrame');"
                "try{return f.contentDocument.title}catch(e){return null}})()")))
        finally:
            gate.close()
    else:
        print("ВНИМАНИЕ: в build/exam-credentials.txt нет паролей обоих экзаменов — "
              "оболочка экзаменов не проверяется")
finally:
    server.close()

passed = sum(1 for flag, _ in results if flag)
print(f"ИТОГО: {passed} PASS / {len(results) - passed} FAIL")
for flag, name in results:
    if not flag:
        print("  FAIL " + name)

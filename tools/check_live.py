"""Проверка опубликованного сайта: пароль нигде не виден, вход работает."""
import json
import re
import time
import urllib.request

from cdp import Server, Tab, read_password, base_url

SITE = "https://egorbagriy-design.github.io/lspk-zachety/"
PASSWORD = read_password()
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
finally:
    server.close()

passed = sum(1 for flag, _ in results if flag)
print(f"ИТОГО: {passed} PASS / {len(results) - passed} FAIL")
for flag, name in results:
    if not flag:
        print("  FAIL " + name)

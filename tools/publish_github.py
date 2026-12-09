#!/usr/bin/env python3
"""Создание репозитория на GitHub и публикация портала.

Токен берётся из уже настроенного git-credential helper — в файлах и логах
он не сохраняется.

    py tools/publish_github.py [--repo ИМЯ] [--private]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com"


def token_and_user() -> tuple[str, str]:
    proc = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, cwd=ROOT, timeout=60)
    data = {}
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key] = value
    if not data.get("password"):
        raise SystemExit("Учётные данные GitHub не найдены. Настройте git credential "
                         "helper или создайте репозиторий вручную.")
    return data["password"], data.get("username", "")


def api(token: str, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=body, method=method, headers={
        "Authorization": "token " + token,
        "Accept": "application/vnd.github+json",
        "User-Agent": "lspk-zachety",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"message": raw[:300]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="lspk-zachety")
    parser.add_argument("--private", action="store_true")
    args = parser.parse_args()

    token, user = token_and_user()
    code, me = api(token, "GET", "/user")
    if code != 200:
        print(f"Токен не работает ({code}): {me.get('message')}")
        return 1
    login = me.get("login", user)
    print("Пользователь GitHub:", login)

    code, existing = api(token, "GET", f"/repos/{login}/{args.repo}")
    if code == 200:
        print(f"Репозиторий уже существует: {existing['html_url']}")
    else:
        code, created = api(token, "POST", "/user/repos", {
            "name": args.repo,
            "description": "Портал дифференцированных зачётов ГАПОУ КК «ЛСПК»",
            "private": args.private,
            "has_issues": False,
            "has_wiki": False,
            "auto_init": False,
        })
        if code not in (201, 422):
            print(f"Не удалось создать репозиторий ({code}): {created.get('message')}")
            return 1
        print("Создан репозиторий:", created.get("html_url"))

    # Токен в URL не подставляем: git сам возьмёт его из credential helper,
    # поэтому секрет не попадёт ни в .git/config, ни в историю коммитов.
    remote = f"https://github.com/{login}/{args.repo}.git"
    subprocess.run(["git", "remote", "remove", "origin"], cwd=ROOT,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["git", "remote", "add", "origin", remote], cwd=ROOT, check=True)

    for attempt in range(4):
        push = subprocess.run(["git", "push", "-u", "origin", "main"], cwd=ROOT,
                              capture_output=True, text=True, timeout=300)
        if push.returncode == 0:
            print("Изменения отправлены в main.")
            break
        text = (push.stderr or push.stdout or "")
        if attempt < 3 and ("empty" in text or "fetch first" in text or "non-fast-forward" in text):
            subprocess.run(["git", "pull", "--rebase", "origin", "main"], cwd=ROOT,
                           capture_output=True, timeout=300)
            continue
        print(text[-800:])
        return 1

    # включение GitHub Pages
    time.sleep(3)
    code, pages = api(token, "POST", f"/repos/{login}/{args.repo}/pages",
                      {"source": {"branch": "main", "directory": "/"}})
    if code in (201, 409):
        print("GitHub Pages включён.")
    else:
        print(f"Pages включить не удалось ({code}): {pages.get('message')}\n"
              "Включите вручную: Settings → Pages → Source: Deploy from a branch → main / (root)")
    print("\nСайт:", f"https://{login}.github.io/{args.repo}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

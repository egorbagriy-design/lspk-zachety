#!/usr/bin/env python3
"""Ожидание сборки GitHub Pages и проверка доступности страниц сайта.

Владелец и имя репозитория берутся из настроенного remote origin, токен —
из git credential helper. Скрипт ничего не сохраняет.

    py tools/check_deploy.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK_PATHS = ["", "quiz.html?id=opd02", "teacher.html", "exam.html",
               "data/catalog.json", "data/exams.json", "assets/js/exam.js"]


def repo_slug() -> tuple[str, str]:
    proc = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT,
                          capture_output=True, text=True, timeout=30)
    url = proc.stdout.strip()
    match = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", url)
    if not match:
        raise SystemExit("Не удалось определить владельца и имя репозитория из origin")
    return match.group(1), match.group(2)


def token() -> str:
    proc = subprocess.run(["git", "credential", "fill"],
                          input="protocol=https\nhost=github.com\n\n",
                          capture_output=True, text=True, cwd=ROOT, timeout=60)
    for line in proc.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def api(path: str, secret: str):
    headers = {"User-Agent": "lspk-zachety", "Accept": "application/vnd.github+json"}
    if secret:
        headers["Authorization"] = "token " + secret
    try:
        with urllib.request.urlopen(urllib.request.Request("https://api.github.com" + path,
                                                           headers=headers), timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"GitHub API {exc.code}: {exc.read().decode()[:200]}")


def main() -> int:
    owner, repo = repo_slug()
    secret = token()
    site = f"https://{owner}.github.io/{repo}/"
    print("Репозиторий:", f"{owner}/{repo}", "| сайт:", site)

    if secret:
        status = "queued"
        for attempt in range(40):
            try:
                runs = api(f"/repos/{owner}/{repo}/actions/runs?per_page=1", secret)
            except SystemExit as exc:
                print(exc)
                break
            items = runs.get("workflow_runs", [])
            if items:
                run = items[0]
                status = run.get("status")
                print(f"[{attempt}] {run.get('name')}: {status} / {run.get('conclusion')}")
                if status == "completed":
                    if run.get("conclusion") != "success":
                        jobs = api(f"/repos/{owner}/{repo}/actions/runs/{run['id']}/jobs", secret)
                        for job in jobs.get("jobs", []):
                            if job.get("conclusion") != "success":
                                print("  упал:", job.get("name"))
                        return 1
                    break
            else:
                print(f"[{attempt}] запусков нет")
            time.sleep(15)
    else:
        print("Токена нет — проверку сборки пропускаю, жду 90 секунд.")
        time.sleep(90)

    failed = 0
    for path in CHECK_PATHS:
        url = site + path
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ci"}),
                                        timeout=30) as resp:
                size = len(resp.read())
                print(f"  {resp.status} {size:>7} байт  {path or '(титульная)'}")
        except urllib.error.HTTPError as exc:
            print(f"  {exc.code}  {path}  <-- ОШИБКА")
            failed += 1
        except Exception as exc:
            print(f"  ERR {type(exc).__name__} {path}  <-- ОШИБКА")
            failed += 1
    print("Сайт опубликован." if not failed else f"Проблем ссылок: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

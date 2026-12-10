#!/usr/bin/env python3
"""Назначение пароля преподавателя портала.

Никогда не пишет сам пароль в файлы репозитория: в `data/access.js` попадает
только верификатор (случайная соль, число итераций и результат многократного
SHA-256). Пароль выводится в консоль и сохраняется в `build/`, который не
публикуется.

    py tools/set_access.py                 # сгенерировать надёжный пароль
    py tools/set_access.py --password "..."  # задать свой
    py tools/set_access.py --show          # показать сохранённый ранее
"""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACCESS = ROOT / "data" / "access.js"
CREDENTIALS = ROOT / "build" / "admin-credentials.txt"
ITERATIONS = 3000
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # без похожих 1 l i o 0


def derive(password: str, salt: str, iterations: int) -> str:
    digest = hashlib.sha256((salt + "|" + password).encode("utf-8")).hexdigest()
    for round_index in range(1, iterations):
        digest = hashlib.sha256(
            f"{digest}|{salt}|{round_index}".encode("utf-8")).hexdigest()
    return digest


def generate() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(16))
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def write_access(verifier: dict) -> None:
    ACCESS.write_text(
        "/* Доступ в кабинет преподавателя.\n"
        "   Здесь только проверочный хэш: восстановить из него пароль нельзя.\n"
        "   Смена пароля: py tools/set_access.py --password \"новый\"\n"
        "   Сам пароль нигде в репозитории не хранится. */\n"
        "window.QUIZ_ACCESS = " + json.dumps(verifier, ensure_ascii=False, indent=1) + ";\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", help="заданный пароль вместо генерации")
    parser.add_argument("--show", action="store_true", help="показать сохранённый пароль")
    args = parser.parse_args()

    if args.show:
        if not CREDENTIALS.is_file():
            print(f"Файл с паролем не найден: {CREDENTIALS}")
            print("Задайте новый: py tools/set_access.py")
            return 1
        print(CREDENTIALS.read_text(encoding="utf-8"))
        return 0

    password = args.password or generate()
    if args.password and len(password) < 8:
        print("Пароль короче 8 символов — выберите более длинный.")
        return 1

    salt = secrets.token_hex(16)
    verifier = {"salt": salt, "iterations": ITERATIONS, "hash": derive(password, salt, ITERATIONS)}
    write_access(verifier)

    CREDENTIALS.parent.mkdir(parents=True, exist_ok=True)
    CREDENTIALS.write_text(
        "Пароль преподавателя портала зачётов ЛСПК\n"
        "Сайт: https://egorbagriy-design.github.io/lspk-zachety/teacher.html\n\n"
        f"Пароль: {password}\n\n"
        "Передajte его преподавателю лично (устно, мессенджером или на бумаге).\n"
        "После первого входа преподаватель может сменить его в «Настройки» —\n"
        "тогда новый пароль будет храниться только в его браузере.\n",
        encoding="utf-8",
    )

    print("Записано в репозиторий (открытая часть):", ACCESS.relative_to(ROOT))
    print("Пароль сохранён приватно:", CREDENTIALS.relative_to(ROOT))
    print("\nПароль (передать преподавателю лично):")
    print("   " + password)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Шифрование экзаменов ПМ.06 для оболочки exam.html.

Исходные HTML-файлы экзаменов лежат в родительской папке репозитория. Скрипт
шифрует каждый экзамен своим паролем (AES-256-GCM, ключ — PBKDF2-HMAC-SHA256)
и кладёт в `data/exams/` только шифртекст: без пароля содержимое не открыть
даже по прямой ссылке на файл. У экзаменов разные пароли, поэтому пароль от
одного экзамена не даёт доступа к вопросам другого.

    py tools/build_exams.py                      # пароли из build/exam-credentials.txt или новые
    py tools/build_exams.py --password "..."     # один пароль на все экзамены
    py tools/build_exams.py --password 1:"..."   # пароль для экзамена №1
    py tools/build_exams.py --password 2:"..."   # пароль для экзамена №2
    py tools/build_exams.py --show               # показать сохранённые пароли

Нужен пакет `cryptography` (py -m pip install cryptography).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT.parent
EXAMS_DIR = ROOT / "data" / "exams"
CATALOG = ROOT / "data" / "exams.json"
CREDENTIALS = ROOT / "build" / "exam-credentials.txt"
ITERATIONS = 210000
IV_BYTES = 12
MIN_LENGTH = 8
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # без похожих 1 l i o 0

SOURCES = [
    {
        "id": "mdk06-01-02",
        "source": "Экзамен_МДК06_01-02.html",
        "subtitle": "Внедрение ИС · сопровождение и поддержка",
    },
    {
        "id": "mdk06-03-04",
        "source": "Экзамен_МДК06_03-04.html",
        "subtitle": "Устройство ИС · интеллектуальные системы",
    },
]


def derive_key(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS, dklen=32)


def generate() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(16))
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def exam_label(exam_id: str) -> str:
    """mdk06-01-02 -> МДК 06.01–06.02."""
    parts = exam_id.split("-")
    if len(parts) == 3:
        return f"МДК 06.{parts[1]}–06.{parts[2]}"
    return exam_id


def load_passwords() -> dict[str, str]:
    """Пароль каждого экзамена по его id из приватного build/exam-credentials.txt."""
    found: dict[str, str] = {}
    if not CREDENTIALS.is_file():
        return found
    current = ""
    for line in CREDENTIALS.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*Пароль\s+([^:]+?)\s*:\s*(\S+)\s*$", line)
        if match:
            for item in SOURCES:
                if item["id"] == match.group(1) or exam_label(item["id"]) == match.group(1):
                    found[item["id"]] = match.group(2)
            continue
        if line.startswith("Пароль:"):
            current = line.split(":", 1)[1].strip()
    if current:
        for item in SOURCES:
            found.setdefault(item["id"], current)
    return found


def save_credentials(passwords: dict[str, str]) -> None:
    CREDENTIALS.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Пароли для входа на экзамены ПМ.06",
        "Сайт: https://egorbagriy-design.github.io/lspk-zachety/exam.html",
        "",
        "У каждого экзамена свой пароль: пароль от одного экзамена не открывает",
        "вопросы другого. Передавайте студенту только тот пароль, который нужен",
        "ему на этом экзамене.",
        "",
    ]
    for item in SOURCES:
        lines.append(f"{exam_label(item['id'])} ({item['id']}):")
        lines.append(f"Пароль {item['id']}: {passwords[item['id']]}")
        lines.append("")
    lines += [
        "Это отдельные пароли: пароль кабинета преподавателя студентам сообщать нельзя.",
        'Сменить один пароль: py tools/build_exams.py --password 1:"новый"',
        'Сменить все: py tools/build_exams.py --password "новый"',
        "",
    ]
    CREDENTIALS.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def parse_exam(text: str) -> tuple[str, str, str, int, int]:
    """Название, номер экзамена, длительность и число заданий — для карточки на оболочке."""
    title_match = re.search(r"<title>(.*?)</title>", text, re.S)
    title = title_match.group(1).strip() if title_match else "Экзамен ПМ.06"
    number = ""
    number_match = re.search(r"Экзамен\s*[№#]\s*(\d+)", title)
    if number_match:
        number = number_match.group(1)
    module_match = re.search(r"МДК\s*(\d+\.\d+)\s*[–-]\s*(\d+\.\d+)", title)
    module = "МДК " + module_match.group(1) + "–" + module_match.group(2) if module_match else "МДК ПМ.06"
    minutes_match = re.search(r"(\d+)\s*минут", text)
    minutes = int(minutes_match.group(1)) if minutes_match else 90
    tasks = 0
    start = text.find("const QUESTIONS=")
    if start >= 0:
        end = text.find("];", start)
        if end > start:
            try:
                tasks = len(json.loads(text[start + len("const QUESTIONS="):end + 1]))
            except json.JSONDecodeError:
                tasks = 0
    return title, number, module, minutes, tasks


def parse_overrides(values: list[str]) -> dict[str, str]:
    """--password 1:"abc" -> {"1": "abc"}; --password "abc" -> {"": "abc"}."""
    overrides: dict[str, str] = {}
    for value in values:
        key, _, password = value.partition(":")
        if key.isdigit():
            overrides[key] = password
        else:
            overrides[""] = value
    return overrides


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", action="append", default=[],
                        help='пароль: "свой" для всех или 1:"свой" для экзамена №1')
    parser.add_argument("--show", action="store_true", help="показать сохранённые пароли")
    parser.add_argument("--source-dir", help="папка с исходными HTML-файлами экзаменов")
    args = parser.parse_args()

    if args.show:
        passwords = load_passwords()
        if not passwords:
            print("Сохранённых паролей нет. Задайте: py tools/build_exams.py")
            return 1
        print(CREDENTIALS.read_text(encoding="utf-8"))
        return 0

    source_dir = Path(args.source_dir) if args.source_dir else SOURCE_DIR
    missing = [s["source"] for s in SOURCES if not (source_dir / s["source"]).is_file()]
    if missing:
        print("Не найдены исходные файлы экзаменов в", source_dir)
        for name in missing:
            print("  " + name)
        print("Укажите папку: py tools/build_exams.py --source-dir \"путь\"")
        return 1

    overrides = parse_overrides(args.password)
    shared = overrides.get("")
    if shared is not None and len(shared) < MIN_LENGTH:
        print(f"Пароль короче {MIN_LENGTH} символов — выберите более длинный.")
        return 1

    saved = load_passwords()
    passwords: dict[str, str] = {}
    for position, item in enumerate(SOURCES, start=1):
        password = overrides.get(str(position)) or shared or saved.get(item["id"]) or generate()
        if len(password) < MIN_LENGTH:
            print(f"Пароль экзамена {item['id']} короче {MIN_LENGTH} символов.")
            return 1
        passwords[item["id"]] = password

    EXAMS_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    for item in SOURCES:
        source = source_dir / item["source"]
        html = source.read_bytes()
        title, number, module, minutes, tasks = parse_exam(html.decode("utf-8"))
        salt = secrets.token_bytes(16)
        key = derive_key(passwords[item["id"]], salt)
        iv = secrets.token_bytes(IV_BYTES)
        blob = iv + AESGCM(key).encrypt(iv, html, item["id"].encode("utf-8"))
        target = EXAMS_DIR / (item["id"] + ".bin")
        target.write_bytes(blob)
        entries.append({
            "id": item["id"],
            "title": title,
            "number": number,
            "module": module,
            "subtitle": item["subtitle"],
            "minutes": minutes,
            "tasks": tasks,
            "file": target.relative_to(ROOT).as_posix(),
            "salt": salt.hex(),
        })
        print(f"  {item['source']} -> {target.relative_to(ROOT).as_posix()} "
              f"({len(html)} -> {len(blob)} байт, заданий: {tasks})")

    catalog = {
        "module": "ПМ.06",
        "kdf": {"name": "PBKDF2", "hash": "SHA-256", "iterations": ITERATIONS},
        "exams": entries,
    }
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
    save_credentials(passwords)
    print("Каталог:", CATALOG.relative_to(ROOT).as_posix())
    print("Пароли сохранены приватно:", CREDENTIALS.relative_to(ROOT).as_posix())
    print("\nПароли экзаменов (передать студенту только нужный):")
    for item in SOURCES:
        print(f"   {item['id']}: {passwords[item['id']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

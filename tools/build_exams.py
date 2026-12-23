#!/usr/bin/env python3
"""Шифрование экзаменов ПМ.06 для оболочки exam.html.

Исходные HTML-файлы экзаменов лежат в родительской папке репозитория. Скрипт
шифрует их паролем (AES-256-GCM, ключ — PBKDF2-HMAC-SHA256) и кладёт в
`data/exams/` только шифртекст: без пароля содержимое не открыть даже по прямой
ссылке на файл. В `data/exams.json` остаются лишь названия и параметры ключа.

    py tools/build_exams.py                    # пароль из build/exam-credentials.txt или новый
    py tools/build_exams.py --password "..."   # задать свой пароль (не короче 8 символов)
    py tools/build_exams.py --show             # показать сохранённый пароль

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


def load_password() -> str:
    if not CREDENTIALS.is_file():
        return ""
    for line in CREDENTIALS.read_text(encoding="utf-8").splitlines():
        if line.startswith("Пароль:"):
            return line.split(":", 1)[1].strip()
    return ""


def save_credentials(password: str) -> None:
    CREDENTIALS.parent.mkdir(parents=True, exist_ok=True)
    CREDENTIALS.write_text(
        "Пароль для входа на экзамены ПМ.06\n"
        "Сайт: https://egorbagriy-design.github.io/lspk-zachety/exam.html\n\n"
        f"Пароль: {password}\n\n"
        "Пароль действует на оба экзамена (МДК 06.01–06.02 и МДК 06.03–06.04).\n"
        "Передайте его преподавателю лично. Это отдельный пароль: пароль кабинета\n"
        "преподавателя студентам сообщать нельзя.\n"
        "Сменить пароль: py tools/build_exams.py --password \"новый\"\n",
        encoding="utf-8",
    )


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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", help="заданный пароль вместо сохранённого или генерации")
    parser.add_argument("--show", action="store_true", help="показать сохранённый пароль")
    parser.add_argument("--source-dir", help="папка с исходными HTML-файлами экзаменов")
    args = parser.parse_args()

    if args.show:
        password = load_password()
        if not password:
            print("Сохранённого пароля нет. Задайте: py tools/build_exams.py")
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

    password = args.password or load_password() or generate()
    if len(password) < 8:
        print("Пароль короче 8 символов — выберите более длинный.")
        return 1

    salt = secrets.token_bytes(16)
    key = derive_key(password, salt)
    EXAMS_DIR.mkdir(parents=True, exist_ok=True)

    entries = []
    for item in SOURCES:
        source = source_dir / item["source"]
        html = source.read_bytes()
        title, number, module, minutes, tasks = parse_exam(html.decode("utf-8"))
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
        })
        print(f"  {item['source']} -> {target.relative_to(ROOT).as_posix()} "
              f"({len(html)} -> {len(blob)} байт, заданий: {tasks})")

    catalog = {
        "module": "ПМ.06",
        "kdf": {"name": "PBKDF2", "hash": "SHA-256", "iterations": ITERATIONS},
        "salt": salt.hex(),
        "exams": entries,
    }
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
    save_credentials(password)
    print("Каталог:", CATALOG.relative_to(ROOT).as_posix())
    print("Пароль сохранён приватно:", CREDENTIALS.relative_to(ROOT).as_posix())
    print("\nПароль экзаменов (передать преподавателю лично):")
    print("   " + password)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

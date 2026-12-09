#!/usr/bin/env python3
"""Сборка assets/js/seed.js из всех файлов data/quizzes/*.json.

Запускается локально (`py tools/build_seed.py`) и в GitHub Actions перед
публикацией на GitHub Pages. Каждый файл каталога = один зачёт,
добавленный преподавателем и опубликованный в репозиторий.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUIZ_DIR = ROOT / "data" / "quizzes"
CATALOG = ROOT / "data" / "catalog.json"
SEED = ROOT / "assets" / "js" / "seed.js"


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not data.get("id"):
        raise ValueError(f"{path.name}: нет поля id")
    data.setdefault("title", data.get("code") or data["id"])
    data.setdefault("questions", [])
    data.setdefault("practice", {})
    data.setdefault("groups", [])
    data.setdefault("published", True)
    return data


def validate(quiz: dict) -> list[str]:
    errors: list[str] = []
    if not quiz.get("title"):
        errors.append("пустое название")
    if not quiz.get("groups"):
        errors.append("не указаны группы")
    for index, q in enumerate(quiz["questions"], start=1):
        if not q.get("q"):
            errors.append(f"вопрос {index}: пустой текст")
            continue
        if q.get("type") == "input":
            if not q.get("expected") and not q.get("accepted"):
                errors.append(f"вопрос {index}: нет правильного ответа")
        else:
            options = [o for o in q.get("options", []) if o]
            if len(options) < 2:
                errors.append(f"вопрос {index}: меньше двух вариантов")
            elif not (0 <= int(q.get("answer", -1)) < len(q.get("options", []))):
                errors.append(f"вопрос {index}: не отмечен правильный вариант")
    for group, tasks in quiz.get("practice", {}).items():
        for index, task in enumerate(tasks, start=1):
            if not task.get("title") and not task.get("prompt"):
                errors.append(f"практика {group}, задание {index}: пустое")
    return errors


def main() -> int:
    files = sorted(QUIZ_DIR.glob("*.json")) if QUIZ_DIR.is_dir() else []
    if not files:
        print("В data/quizzes нет файлов — seed.js не собран.", file=sys.stderr)
        return 1

    quizzes, broken = [], False
    for path in files:
        try:
            quiz = load(path)
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"ОШИБКА {path.name}: {exc}", file=sys.stderr)
            broken = True
            continue
        errors = validate(quiz)
        if errors:
            broken = True
            print(f"ПРЕДУПРЕЖДЕНИЕ {path.name}:", file=sys.stderr)
            for error in errors:
                print(f"  - {error}", file=sys.stderr)
        quizzes.append(quiz)

    order = {item["id"]: n for n, item in enumerate(read_catalog())}
    quizzes.sort(key=lambda q: (order.get(q["id"], 999), q.get("code", "")))

    body = json.dumps(quizzes, ensure_ascii=False, indent=1)
    SEED.write_text(
        "/* Автосборка из data/quizzes/*.json — не редактируйте вручную.\n"
        "   Обновление: py tools/build_seed.py (или GitHub Actions). */\n"
        f"window.SEED_QUIZZES = {body};\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Собрано зачётов: {len(quizzes)} -> {SEED.relative_to(ROOT)}")
    return 1 if broken and not quizzes else 0


def read_catalog() -> list[dict]:
    if not CATALOG.is_file():
        return []
    try:
        data = json.loads(CATALOG.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else data.get("quizzes", [])


if __name__ == "__main__":
    raise SystemExit(main())

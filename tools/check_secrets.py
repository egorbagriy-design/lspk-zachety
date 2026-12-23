"""Проверка, что пароль преподавателя нигде не публикуется.

Ищет текущий пароль и старый демонстрационный в файлах, которые попадут
в репозиторий и на GitHub Pages. Ничего не меняет.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_SUFFIXES = {".js", ".html", ".json", ".md", ".css", ".yml", ".py", ".txt"}
SKIP_DIRS = {".git", "build", "__pycache__", "node_modules"}
OLD = "lspk" + "2026"  # прежний демонстрационный пароль; собран из частей,
                       # чтобы сам скрипт не считался его хранителем


def read_password(path: Path) -> str:
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("Пароль:"):
            return line.split(":", 1)[1].strip()
    return ""


def current_password() -> str:
    return read_password(ROOT / "build" / "admin-credentials.txt")


def exam_password() -> str:
    """Пароль оболочки экзаменов ПМ.06 — отдельный от пароля кабинета."""
    return read_password(ROOT / "build" / "exam-credentials.txt")


def tracked_or_new() -> list[Path]:
    import subprocess
    proc = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)
    files = []
    for line in proc.stdout.splitlines():
        path = ROOT / line.replace("\\", "/")
        if path.suffix in PUBLIC_SUFFIXES and not any(p in SKIP_DIRS for p in path.parts):
            files.append(path)
    return files


def main() -> int:
    password = current_password()
    exam = exam_password()
    needles = {"прежний демонстрационный пароль": OLD}
    if password:
        needles["текущий пароль"] = password
        needles["фрагмент текущего пароля"] = password[:4]
    else:
        print("ВНИМАНИЕ: build/admin-credentials.txt не найден — текущий пароль не проверяется")
    if exam:
        needles["пароль экзаменов ПМ.06"] = exam
        needles["фрагмент пароля экзаменов"] = exam[:4]
    else:
        print("ВНИМАНИЕ: build/exam-credentials.txt не найден — пароль экзаменов не проверяется")

    hits: list[str] = []
    files = tracked_or_new()
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for label, needle in needles.items():
            if needle and needle in text:
                rel = path.relative_to(ROOT).as_posix()
                lines = [n for n, line in enumerate(text.splitlines(), 1) if needle in line]
                hits.append(f"{label} найден в {rel} (строки {lines})")

    # отдельная проверка: в data/access.js нет ничего, кроме верификатора
    access = ROOT / "data" / "access.js"
    if access.is_file():
        body = access.read_text(encoding="utf-8")
        keys = set(re.findall(r'"(\w+)":', body))
        if not keys <= {"salt", "iterations", "hash"}:
            hits.append(f"data/access.js содержит лишние поля: {keys}")
        else:
            print("data/access.js: только", ", ".join(sorted(keys)))

    # экзаменационные файлы должны быть зашифрованы, а не лежать открытым HTML
    for path in sorted((ROOT / "data" / "exams").glob("*.bin")):
        head = path.read_bytes()[:200].lower()
        if b"<html" in head or b"<!doctype" in head or b"quest" in head:
            hits.append(f"{path.relative_to(ROOT).as_posix()} похож на открытый HTML — нужен шифртекст")

    print(f"Проверено файлов: {len(files)}")
    if hits:
        print("\nНАЙДЕНО:")
        for hit in hits:
            print("  " + hit)
        return 1
    print("Пароль нигде в публичных файлах не встречается.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

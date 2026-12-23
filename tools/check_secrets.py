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
PROJECT_WORDS = {"lspk", "заче", "exam", "пм06"}


def read_password(path: Path) -> str:
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("Пароль:"):
            return line.split(":", 1)[1].strip()
    return ""


def current_password() -> str:
    return read_password(ROOT / "build" / "admin-credentials.txt")


def exam_passwords() -> dict[str, str]:
    """Пароли экзаменов ПМ.06: у каждого свой, отдельный от пароля кабинета."""
    path = ROOT / "build" / "exam-credentials.txt"
    if not path.is_file():
        return {}
    found: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*Пароль\s+(\S+?)\s*:\s*(\S+)\s*$", line)
        if match:
            found[match.group(1)] = match.group(2)
    return found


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


def fragment_of(value: str) -> str:
    """Первые 4 символа пароля; совпадающие с названием проекта не годятся как примета."""
    head = value[:4]
    if head.lower() in PROJECT_WORDS or len(head) < 4:
        return ""
    return head


def main() -> int:
    hits: list[str] = []
    password = current_password()
    exams = exam_passwords()
    needles = {"прежний демонстрационный пароль": OLD}
    if password:
        needles["текущий пароль"] = password
        needles["фрагмент текущего пароля"] = fragment_of(password)
    else:
        print("ВНИМАНИЕ: build/admin-credentials.txt не найден — текущий пароль не проверяется")
    if exams:
        for exam_id, value in exams.items():
            needles[f"пароль экзамена {exam_id}"] = value
            needles[f"фрагмент пароля {exam_id}"] = fragment_of(value)
        if len(set(exams.values())) < len(exams):
            hits.append("пароли экзаменов совпадают — у каждого экзамена должен быть свой пароль")
    else:
        print("ВНИМАНИЕ: build/exam-credentials.txt не найден — пароли экзаменов не проверяются")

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

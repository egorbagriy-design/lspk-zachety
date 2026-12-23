#!/usr/bin/env python3
"""Минимальный клиент Chrome DevTools Protocol для проверки портала.

Внешних зависимостей нет: WebSocket собран на стандартном socket, поэтому
скрипт работает на любом Python 3.10+ там, где установлен Chrome или Edge.

    py tools/cdp.py check      # прогон smoke.html и e2e.html, вывод PASS/FAIL
    py tools/cdp.py shots      # скриншоты всех страниц в build/shots/
    py tools/cdp.py console    # ошибки консоли на всех страницах
"""
from __future__ import annotations

import base64
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PORT = 9333
HTTP_PORT = 8901
PAGES = ["index.html", "quiz.html?id=opd02", "teacher.html", "exam.html", "test/smoke.html"]


def browser_path() -> str:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if Path(path).is_file():
            return path
    raise SystemExit("Chrome/Edge не найден")


class Server:
    """Локальный HTTP-сервер + процесс браузера с открытым отладочным портом."""

    def __init__(self) -> None:
        self.http = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(HTTP_PORT), "--bind", "127.0.0.1"],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        profile = ROOT / "build" / "chrome-profile"
        profile.mkdir(parents=True, exist_ok=True)
        self.chrome = subprocess.Popen([
            browser_path(), f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}",
            "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
            "--window-size=1280,1000", "--hide-scrollbars", "about:blank",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._wait()

    def _wait(self, timeout: float = 30.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=1):
                    return
            except Exception:
                time.sleep(0.3)
        raise SystemExit("Браузер не поднял отладочный порт")

    def close(self) -> None:
        for proc in (self.chrome, self.http):
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except Exception:
                proc.kill()


class Tab:
    """Одна вкладка браузера поверх CDP."""

    def __init__(self, url: str = "about:blank") -> None:
        data = self._open(f"http://127.0.0.1:{PORT}/json/new?{url}", "PUT")
        self.target_id = data["id"]
        self.ws_url = data["webSocketDebuggerUrl"]
        self.sock = self._connect()
        self.buffer = b""
        self._id = 0
        self.events: list[dict] = []

    @staticmethod
    def _open(url: str, method: str = "GET") -> dict:
        req = urllib.request.Request(url, method=method)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _connect(self) -> socket.socket:
        parsed = urlparse(self.ws_url)
        sock = socket.create_connection((parsed.hostname, parsed.port or 80), timeout=30)
        key = base64.b64encode(uuid.uuid4().bytes).decode()
        request = (
            f"GET {parsed.path} HTTP/1.1\r\nHost: {parsed.netloc}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        sock.sendall(request.encode())
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = sock.recv(4096)
            if not chunk:
                raise SystemExit("WebSocket handshake failed")
            response += chunk
        self.buffer = response.split(b"\r\n\r\n", 1)[1]
        return sock

    def _send(self, payload: bytes) -> None:
        header = bytearray([0x81])
        length = len(payload)
        mask = uuid.uuid4().bytes[:4]
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", length)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", length)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _frame(self) -> bytes:
        while True:
            frame = self._read_frame()
            if frame is not None:
                return frame

    def _read_frame(self) -> bytes | None:
        head = self._recv(2)
        opcode = head[0] & 0x0F
        length = head[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._recv(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._recv(8))[0]
        payload = self._recv(length)
        if opcode == 0x8:
            raise ConnectionError("closed by browser")
        if opcode in (0x9, 0xA):
            return None
        return payload

    def _recv(self, count: int) -> bytes:
        while len(self.buffer) < count:
            chunk = self.sock.recv(max(65536, count))
            if not chunk:
                raise ConnectionError("socket closed")
            self.buffer += chunk
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def call(self, method: str, params: dict | None = None, timeout: float = 60.0) -> dict:
        self._id += 1
        mine = self._id
        self._send(json.dumps({"id": mine, "method": method, "params": params or {}}).encode())
        self.sock.settimeout(timeout)
        deadline = time.time() + timeout
        while time.time() < deadline:
            message = json.loads(self._frame())
            if message.get("id") == mine:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error'].get('message')}")
                return message.get("result", {})
            if message.get("method"):
                self._on_event(message)
        raise TimeoutError(method)

    def _on_event(self, message: dict) -> None:
        """alert/confirm в headless иначе вешают страницу: отвечаем автоматически."""
        if message["method"] == "Page.javascriptDialogOpening":
            self._id += 1
            self._send(json.dumps({
                "id": self._id,
                "method": "Page.handleJavaScriptDialog",
                "params": {"accept": message["params"].get("type") != "prompt"},
            }).encode())
        else:
            self.events.append(message)

    def evaluate(self, expression: str, await_result: bool = True, timeout: float = 90.0):
        result = self.call("Runtime.evaluate", {
            "expression": expression,
            "awaitPromise": await_result,
            "returnByValue": True,
        }, timeout=timeout)
        detail = result.get("exceptionDetails")
        if detail:
            text = detail.get("exception", {}).get("description") or str(detail)
            raise RuntimeError(text.splitlines()[0])
        return result.get("result", {}).get("value")

    def goto(self, url: str, settle: float = 0.8) -> None:
        self.call("Page.enable")
        self.call("Page.navigate", {"url": url})
        time.sleep(settle)

    def screenshot(self, path: Path) -> None:
        result = self.call("Page.captureScreenshot", {"format": "png"})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(result["data"]))

    def console_errors(self) -> list[str]:
        errors = []
        for event in self.events:
            if event["method"] == "Runtime.exceptionThrown":
                params = event["params"]["exceptionDetails"]
                errors.append(params.get("exception", {}).get("description")
                              or params.get("text", "exception"))
            elif event["method"] == "Log.entryAdded":
                entry = event["params"]["entry"]
                if entry.get("level") == "error":
                    errors.append(entry.get("text", ""))
        return errors

    def close(self) -> None:
        try:
            self._send(b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass
        try:
            Tab._open(f"http://127.0.0.1:{PORT}/json/close/{self.target_id}")
        except Exception:
            pass


def base_url() -> str:
    return f"http://127.0.0.1:{HTTP_PORT}/"


def read_password(path: str = "admin-credentials.txt") -> str:
    """Пароль берётся из приватного файла build/, а не из кода сайта."""
    creds = ROOT / "build" / path
    if not creds.is_file():
        return ""
    for line in creds.read_text(encoding="utf-8").splitlines():
        if line.startswith("Пароль:"):
            return line.split(":", 1)[1].strip()
    return ""


def read_exam_passwords() -> dict[str, str]:
    """Пароль каждого экзамена ПМ.06 по его id (у экзаменов разные пароли)."""
    creds = ROOT / "build" / "exam-credentials.txt"
    if not creds.is_file():
        return {}
    found: dict[str, str] = {}
    fallback = ""
    for line in creds.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*Пароль\s+(\S+?)\s*:\s*(\S+)\s*$", line)
        if match:
            found[match.group(1)] = match.group(2)
        elif line.startswith("Пароль:"):
            fallback = line.split(":", 1)[1].strip()
    return found or ({"mdk06-01-02": fallback} if fallback else {})


def inject_password(tab: Tab, password: str) -> None:
    """Задаёт window.TEST_PASSWORD до загрузки скриптов страницы."""
    if not password:
        return
    tab.call("Page.enable")
    tab.call("Page.addScriptToEvaluateOnNewDocument", {
        "source": "window.TEST_PASSWORD = " + json.dumps(password) + ";"})


def cmd_check(server: Server) -> int:
    """Юнит-проверки хранилища в браузере; сквозной сценарий — в e2e.py."""
    code = 0
    password = read_password()
    if password:
        print(f"Пароль для проверок загружен из build/admin-credentials.txt ({len(password)} симв.)")
    else:
        print("ВНИМАНИЕ: build/admin-credentials.txt нет — проверки выданного пароля пропущены")
    for page in ("test/smoke.html",):
        tab = Tab("about:blank")
        try:
            tab.call("Runtime.enable")
            inject_password(tab, password)
            tab.goto(base_url() + page, settle=1.0)
            text = tab.evaluate(
                "(function(){var el=document.getElementById('out');"
                "return el?el.textContent:'(no #out)';})()")
            lines = [line for line in (text or "").splitlines() if line.strip()]
            failed = [line for line in lines if line.startswith("FAIL")]
            print(f"\n--- {page}: {len(lines) - len(failed)} PASS / {len(failed)} FAIL")
            for line in lines:
                if line.startswith("FAIL"):
                    print("   " + line)
            if failed:
                code = 1
        except Exception as exc:
            print(f"\n--- {page}: ОШИБКА {exc}")
            code = 1
        finally:
            tab.close()
    return code


def cmd_shots(server: Server) -> int:
    out_dir = ROOT / "build" / "shots"
    password = read_password()
    for page in ("index.html", "quiz.html?id=opd02", "teacher.html", "exam.html"):
        tab = Tab("about:blank")
        try:
            tab.call("Page.enable")
            if page == "teacher.html":
                auth = Tab("about:blank")
                auth.goto(base_url() + "index.html", settle=1.0)
                auth.evaluate("Store.login(%r); true" % password)
                auth.close()
            if page == "exam.html":
                exam = Tab("about:blank")
                exam.goto(base_url() + "exam.html", settle=1.5)
                exam.evaluate("localStorage.setItem('lspk.exam.session',"
                              "JSON.stringify({at:Date.now(),exam:'mdk06-01-02'})); true")
                exam.close()
            tab.goto(base_url() + page, settle=1.6)
            name = page.split("?")[0].replace("/", "_").replace(".html", "")
            tab.screenshot(out_dir / f"{name}.png")
            print(f"скриншот: {out_dir / (name + '.png')}")
        except Exception as exc:
            print(f"{page}: ОШИБКА {exc}")
        finally:
            tab.close()
    return 0


def cmd_console(server: Server) -> int:
    code = 0
    for page in PAGES:
        tab = Tab("about:blank")
        try:
            tab.call("Runtime.enable")
            tab.call("Log.enable")
            tab.goto(base_url() + page, settle=2.0)
            errors = [e for e in tab.console_errors()
                      if "Password field" not in e and "favicon" not in e]
            print(f"{page}: {'OK' if not errors else errors}")
            if errors:
                code = 1
        finally:
            tab.close()
    return code


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    server = Server()
    try:
        return {"check": cmd_check, "shots": cmd_shots, "console": cmd_console}[command](server)
    finally:
        server.close()


if __name__ == "__main__":
    raise SystemExit(main())

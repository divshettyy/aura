"""Aura Remote. Visible, session-only Windows companion with optional tray controls."""

import ctypes as c
import hashlib
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parent))
from tasks import Tasks

KEYS = {
    "louder": 0xAF,
    "quieter": 0xAE,
    "mute": 0xAD,
    "play": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
}
APPS = {"calculator": "calc.exe", "notepad": "notepad.exe"}
ACTIONS = set(KEYS) | set(APPS) | {"lock", "status", "idea", "remind", "updates"}


class Power(c.Structure):
    _fields_ = [
        ("ac", c.c_ubyte),
        ("flags", c.c_ubyte),
        ("level", c.c_ubyte),
        ("saving", c.c_ubyte),
        ("left", c.c_uint32),
        ("full", c.c_uint32),
    ]


def perform(action, note):
    user = c.windll.user32
    if action == "status":
        p = Power()
        if not c.windll.kernel32.GetSystemPowerStatus(c.byref(p)):
            return "Laptop online. Battery unavailable."
        battery = f"Battery {p.level}%" if p.level <= 100 else "Battery unavailable"
        return battery + {0: " · On battery", 1: " · Plugged in"}.get(p.ac, "")
    if action == "idea":
        home = Path(os.environ.get("AURA_HOME") or Path(os.environ["APPDATA"]) / "Aura")
        folder = home / "ideas"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / (hashlib.sha256(note.encode()).hexdigest() + ".txt")
        try:
            with target.open("x", encoding="utf-8") as out:
                out.write(note)
        except FileExistsError:
            return "Already in your idea inbox."
        return "Saved to your Aura idea inbox."
    user.OpenInputDesktop.restype = c.c_void_p
    desk = user.OpenInputDesktop(0, False, 0x0100)
    if not desk:
        raise ValueError("Unlock Windows locally for this action.")
    user.CloseDesktop(c.c_void_p(desk))
    if action == "lock":
        if not user.LockWorkStation():
            raise ValueError("Windows declined the lock request.")
        return "Lock requested."
    if action in APPS:
        subprocess.Popen([str(Path(os.environ["SystemRoot"]) / "System32" / APPS[action])])
        return action.capitalize() + " launch requested."
    key = KEYS[action]
    for _ in range(5 if action in ("louder", "quieter") else 1):
        user.keybd_event(key, 0, 0, 0)
        user.keybd_event(key, 0, 2, 0)
    return "Media key sent to Windows."


class Session:
    def __init__(self, owner, execute=perform, tasks=None):
        self.tasks = tasks
        self.changed = False
        self.paused = False
        self.owner, self.execute = owner, execute
        self.code = f"{secrets.randbelow(10**10):010d}"
        self.deadline = time.monotonic() + 300
        self.remaining, self.token = 5, None
        self.seen, self.calls = {}, deque()

    def request(self, owner, auth, data):
        if owner != self.owner or not self.owner or not isinstance(data, dict):
            return 403, {"message": "Check your Tailscale account."}
        if self.paused:
            return 503, {"message": "Paused from Windows."}
        action = data.get("action")
        if action == "pair":
            if self.token or time.monotonic() >= self.deadline or not self.remaining:
                return 403, {"message": "Restart the laptop companion for a new code."}
            self.remaining -= 1
            code = data.get("code")
            if (
                not isinstance(code, str)
                or not code.isascii()
                or not secrets.compare_digest(code, self.code)
            ):
                return 403, {"message": "Incorrect code. Check the laptop."}
            self.token = secrets.token_urlsafe(32)
            self.code = None
            return 200, {"token": self.token, "message": "Laptop paired."}
        if not self.token or not secrets.compare_digest(
            auth.encode(), ("Bearer " + self.token).encode()
        ):
            return 401, {"message": "Session ended. Pair again."}
        rid, note = data.get("id"), data.get("note", "")
        if (
            not isinstance(action, str)
            or action not in ACTIONS
            or not isinstance(rid, str)
            or not re.fullmatch("[0-9a-f]{32}", rid)
            or not isinstance(note, str)
            or set(data) - {"action", "id", "note"}
        ):
            return 400, {"message": "Unsupported command."}
        if (
            action in ("idea", "remind")
            and (not note.strip() or len(note) > 1000 or not note.isprintable())
            or action not in ("idea", "remind")
            and "note" in data
        ):
            return 400, {"message": "Use a plain note with 1 to 1000 characters."}
        if rid in self.seen:
            return self.seen[rid]
        now = time.monotonic()
        while self.calls and self.calls[0] < now - 10:
            self.calls.popleft()
        if len(self.calls) >= 20 or len(self.seen) >= 20000:
            return 429, {"message": "Too many actions. Wait before trying again."}
        self.calls.append(now)
        try:
            if action == "updates":
                return 200, {
                    "message": self.execute("status", ""),
                    "done": self.tasks.completed(),
                }
            if action == "remind":
                result = 200, {"message": self.tasks.add(rid, note)}
                self.changed = True
            else:
                result = 200, {"message": self.execute(action, note.strip())}
        except ValueError as err:
            result = 409, {"message": str(err)}
        except (OSError, sqlite3.Error, RuntimeError):
            result = 500, {"message": "Could not complete action. Check the laptop."}
        self.seen[rid] = result
        return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if (
                self.path != "/v1"
                or not 0 < n <= 8192
                or self.headers.get("Origin")
                or self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding")
            ):
                raise ValueError
            data = json.loads(self.rfile.read(n).decode())
            status, body = self.server.session.request(
                self.headers.get("Tailscale-User-Login"),
                self.headers.get("Authorization", ""),
                data,
            )
            if status == 200 and sys.stdout is not None:
                print(time.strftime("%H:%M:%S"), data["action"], flush=True)
        except (ValueError, RecursionError):
            status, body = 400, {"message": "Invalid request."}
        output = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(output)))
        self.end_headers()
        self.wfile.write(output)


class Server(HTTPServer):
    allow_reuse_address = False

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(5)
        return sock, addr


def main(tray=False):
    if sys.platform != "win32":
        raise SystemExit("Run Start Aura.cmd on Windows 10 or 11.")
    ts = str(Path(os.environ["ProgramFiles"]) / "Tailscale" / "tailscale.exe")
    if not Path(ts).is_file():
        raise SystemExit("Install Tailscale for Windows in Program Files and sign in.")
    flags = subprocess.CREATE_NO_WINDOW if tray else 0
    info = json.loads(
        subprocess.check_output([ts, "status", "--json"], timeout=15, creationflags=flags)
    )
    if info.get("BackendState") != "Running":
        raise SystemExit("Connect Tailscale first.")
    me = info["Self"]
    owner = info["User"][str(me["UserID"])]["LoginName"]
    host = me["DNSName"].rstrip(".")
    if not owner or not host.endswith(".ts.net"):
        raise SystemExit("Use a personal Tailscale device with MagicDNS enabled.")
    with Server(("127.0.0.1", 0), Handler) as server:
        tasks = Tasks()
        server.session = Session(owner, tasks=tasks)
        server.timeout = 0.5
        stop = threading.Event()
        icon = None
        if not tray:
            print("Aura Remote | Ctrl+C ends access. Keep this window open.")
            print("Laptop address:", host)
            print("Pairing code:", server.session.code, "(5 minutes)")
        proxy = subprocess.Popen(
            [ts, "serve", "--https=8443", f"http://127.0.0.1:{server.server_port}"],
            creationflags=flags,
        )
        try:
            if tray:
                icon = start_tray(server, host, tasks, stop)
            next_tick = 0
            while not stop.is_set() and proxy.poll() is None:
                server.handle_request()
                if icon and icon.visible and server.session.changed:
                    server.session.changed = False
                    icon.update_menu()
                if (not icon or icon.visible) and time.monotonic() >= next_tick:
                    tasks.tick(
                        lambda title: (
                            icon.notify(title, "Aura reminder")
                            if icon
                            else print("REMINDER:", title, flush=True)
                        )
                    )
                    next_tick = time.monotonic() + 3
            if not stop.is_set():
                raise SystemExit(
                    "Tailscale Serve stopped. Run Start Aura.cmd to check HTTPS and port 8443."
                )
        except KeyboardInterrupt:
            pass
        finally:
            if proxy.poll() is None:
                proxy.terminate()
                proxy.wait(timeout=5)
            if icon:
                icon.stop()


def start_tray(server, host, tasks, stop):
    import pystray
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (64, 64), "#102032")
    draw = ImageDraw.Draw(image)
    for i, h in enumerate([7, 15, 25, 12, 7]):
        draw.line((10 + i * 11, 32 - h, 10 + i * 11, 32 + h), fill="#77ebcc", width=6)

    def show(icon, item=None):
        session = server.session
        if session.token:
            state = "Phone paired"
        elif time.monotonic() < session.deadline and session.remaining:
            state = "Pairing code: " + session.code
        else:
            state = "Choose New pairing in the tray."
        c.windll.user32.MessageBoxW(
            0,
            host + "\n" + state + "\n" + ("Paused" if session.paused else "Available"),
            "Aura Remote",
            0x40040,
        )

    def toggle(icon, item):
        server.session.paused = not server.session.paused
        icon.title = "Aura paused" if server.session.paused else "Aura Remote"
        icon.update_menu()

    def replace(icon, item):
        server.session = Session(server.session.owner, tasks=tasks)
        icon.title = "Aura Remote"
        icon.update_menu()
        show(icon)

    def task_item(row):
        rid, title, due = row

        def finish(icon, item):
            if c.windll.user32.MessageBoxW(0, title, "Mark this task done?", 0x40024) == 6:
                tasks.complete(rid)

        return pystray.MenuItem(
            time.strftime("%d %b %H:%M ", time.localtime(due)) + title[:45], finish
        )

    def entries():
        pending = tasks.pending()
        return [task_item(r) for r in pending] or [
            pystray.MenuItem("No tasks", None, enabled=False)
        ]

    M = pystray.MenuItem
    icon = pystray.Icon(
        "Aura",
        image,
        "Aura Remote",
        pystray.Menu(
            M("Pairing details", show, default=True),
            M(
                lambda item: "Resume" if server.session.paused else "Pause remote control",
                toggle,
            ),
            M("Mark task done", pystray.Menu(entries)),
            M("New pairing (revoke phone)", replace),
            M("Quit and revoke", lambda icon, item: stop.set()),
        ),
    )

    def run():
        try:
            icon.run()
        finally:
            stop.set()

    threading.Thread(target=run, daemon=True).start()
    return icon


if __name__ == "__main__":
    if "--tray" in sys.argv:
        try:
            main(True)
        except (
            SystemExit,
            OSError,
            ImportError,
            KeyError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
            sqlite3.Error,
        ) as exc:
            c.windll.user32.MessageBoxW(0, str(exc), "Aura Remote stopped", 16)
    else:
        main()

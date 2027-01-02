"""One-shot laptop reminders with a durable completion list."""

import os
import sqlite3
import time
from pathlib import Path


class Tasks:
    def __init__(self, path=None):
        if path is None:
            home = Path(os.environ.get("AURA_HOME") or Path(os.environ["APPDATA"]) / "Aura")
            home.mkdir(exist_ok=True, parents=True)
            path = home / "remote-reminders.db"
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tasks(
                id TEXT PRIMARY KEY, title TEXT, due INTEGER, fired INTEGER DEFAULT 0,
                done INTEGER DEFAULT 0)""")

    def add(self, rid, payload):
        seconds, _, title = payload.partition("|")
        if not seconds.isascii() or not seconds.isdigit() or not 0 < len(title.strip()) <= 160:
            raise ValueError("Invalid reminder.")
        due = int(seconds)
        if not time.time() < due <= time.time() + 31 * 86400:
            raise ValueError("Choose a future time within 30 days.")
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT OR IGNORE INTO tasks(id,title,due) VALUES(?,?,?)",
                (rid, title.strip(), due),
            )
        return "Reminder added on Windows."

    def tick(self, alert):
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT id,title FROM tasks WHERE due<=? AND fired=0 AND done=0 ORDER BY due LIMIT 1",
                (time.time(),),
            ).fetchone()
            if row:
                alert(row[1])
                db.execute("UPDATE tasks SET fired=1 WHERE id=?", (row[0],))

    def pending(self):
        with sqlite3.connect(self.path) as db:
            return db.execute(
                "SELECT id,title,due FROM tasks WHERE done=0 ORDER BY due LIMIT 10"
            ).fetchall()

    def complete(self, rid):
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE tasks SET done=? WHERE id=? AND done=0", (int(time.time()), rid))

    def completed(self):
        with sqlite3.connect(self.path) as db:
            return [
                r[0]
                for r in db.execute(
                    "SELECT id FROM tasks WHERE done>0 ORDER BY done DESC,rowid DESC LIMIT 40"
                )
            ]

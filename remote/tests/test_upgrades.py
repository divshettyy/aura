import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows"))
from tasks import Tasks

import remote


class Upgrades(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "db"
        self.t = Tasks(self.path)
        self.s = remote.Session("me", lambda a, n: "Battery 15% · On battery", self.t)
        token = self.s.request("me", "", {"action": "pair", "code": self.s.code})[1]["token"]
        self.auth = "Bearer " + token
        self.rid = "a" * 32
        self.note = str(int(time.time()) + 600) + "|Review plan"

    def request(self, action="remind", note=None):
        data = {"action": action, "id": self.rid}
        if note is not None:
            data["note"] = note
        return self.s.request("me", self.auth, data)

    def test_restart_and_due(self):
        self.assertEqual(200, self.request(note=self.note)[0])
        db = Tasks(self.path)
        self.assertEqual("Review plan", db.pending()[0][1])
        alerts = []
        db.tick(alerts.append)
        self.assertFalse(alerts)
        with patch("tasks.time.time", return_value=time.time() + 800):
            db.tick(alerts.append)
            db.tick(alerts.append)
        self.assertEqual(["Review plan"], alerts)

    def test_idempotent_reconnect(self):
        self.t.add(self.rid, self.note)
        Tasks(self.path).add(self.rid, self.note)
        self.assertEqual(1, len(self.t.pending()))

    def test_pause(self):
        self.s.paused = True
        self.assertEqual(503, self.request(note=self.note)[0])
        self.assertFalse(self.t.pending())
        self.s.paused = False
        self.assertEqual(200, self.request(note=self.note)[0])

    def test_reject_malformed(self):
        for i, v in enumerate(
            ["1|past", "no time", "1|", "999999999999|future", self.note + "x" * 160]
        ):
            self.rid = f"{i:032x}"
            self.assertEqual(409, self.request(note=v)[0])
        self.assertFalse(self.t.pending())

    def test_completed_tasks_and_battery(self):
        self.request(note=self.note)
        self.t.complete(self.rid)
        self.rid = "b" * 32
        status, body = self.request("updates")
        self.assertEqual(200, status)
        self.assertEqual(["a" * 32], body["done"])
        self.assertIn("15%", body["message"])
        self.assertFalse(self.t.pending())

    def test_early_completion(self):
        self.request(note=self.note)
        self.t.complete(self.rid)
        with patch("tasks.time.time", return_value=time.time() + 800):
            self.t.tick(lambda text: self.fail("unexpected notification"))

    def test_tray_menu(self):
        os.environ["PYSTRAY_BACKEND"] = "dummy"
        try:
            import pystray
        except ImportError:
            self.skipTest("Optional pystray required for menu checks")
        icon = Mock()
        stop = threading.Event()
        server = Mock(session=self.s)
        with (
            patch.object(pystray, "Icon", return_value=icon) as create,
            patch.object(remote.c, "windll", Mock(), create=True),
        ):
            remote.start_tray(server, "host", self.t, stop)
            menu = create.call_args.args[3].items
            menu[1](icon)
            self.assertTrue(self.s.paused)
            menu[1](icon)
            self.assertFalse(self.s.paused)
            self.request(note=self.note)
            task = menu[2].submenu.items[0]
            self.assertIn("Review plan", task.text)
            remote.c.windll.user32.MessageBoxW.return_value = 6
            task(icon)
            self.assertEqual([self.rid], self.t.completed())
            menu[3](icon)
            self.assertIsNone(server.session.token)
            menu[4](icon)
            self.assertTrue(stop.is_set())


if __name__ == "__main__":
    unittest.main()

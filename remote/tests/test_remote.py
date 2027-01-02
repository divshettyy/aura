import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows"))
import remote


class Check(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.s = remote.Session("owner", lambda a, n: self.calls.append((a, n)) or "done")
        self.pair = {"action": "pair", "code": self.s.code}
        self.body = {"action": "status", "id": "a" * 32}

    def auth(self):
        status, data = self.s.request("owner", "", self.pair)
        self.assertEqual(status, 200)
        return "Bearer " + data["token"]

    def test_pair(self):
        self.assertEqual(self.s.request("other", "", self.pair)[0], 403)
        self.auth()
        self.assertEqual(self.s.request("owner", "", self.pair)[0], 403)

    def test_expiry(self):
        self.s.deadline = 0
        self.assertEqual(self.s.request("owner", "", self.pair)[0], 403)

    def test_attempts(self):
        for i in range(5):
            self.s.request("owner", "", {"action": "pair", "code": "invalid"})
        self.assertEqual(self.s.request("owner", "", self.pair)[0], 403)

    def test_revocation(self):
        token = self.auth()
        self.assertEqual(remote.Session("owner").request("owner", token, self.body)[0], 401)
        self.assertEqual(self.s.request("owner", "", self.body)[0], 401)
        self.assertEqual(self.s.request("other", token, self.body)[0], 403)

    def test_duplicate(self):
        token = self.auth()
        for i in range(2):
            self.assertEqual(self.s.request("owner", token, self.body)[0], 200)
        self.assertEqual(len(self.calls), 1)

    def test_allowlist(self):
        token = self.auth()
        for args in (
            {"action": "run"},
            {"action": []},
            {"note": "unexpected"},
            {"path": "other"},
            {"action": "idea", "note": " "},
            {"action": "idea", "note": "x" * 1001},
        ):
            self.assertEqual(self.s.request("owner", token, self.body | args)[0], 400)
        self.assertEqual(self.calls, [])

    def test_every_action(self):
        token = self.auth()
        for i, action in enumerate(remote.ACTIONS - {"remind", "updates"}):
            body = {"id": f"{i:032x}", "action": action}
            if action == "idea":
                body["note"] = "lock laptop"
            self.assertEqual(self.s.request("owner", token, body)[0], 200)
        self.assertIn(("idea", "lock laptop"), self.calls)

    def test_note_file(self):
        with (
            tempfile.TemporaryDirectory() as home,
            patch.dict(os.environ, {"AURA_HOME": home}),
            patch.object(remote.c, "windll", Mock(), create=True),
        ):
            for _ in range(2):
                remote.perform("idea", "open calculator")
            files = list((Path(home) / "ideas").glob("*.txt"))
            self.assertEqual(len(files), 1)
            self.assertEqual(files[0].read_text(), "open calculator")

    def test_loopback(self):
        with remote.Server(("127.0.0.1", 0), remote.Handler) as server:
            server.session = self.s
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            headers = {
                "Content-Type": "application/json",
                "Tailscale-User-Login": "owner",
            }

            def post(data):
                conn = http.client.HTTPConnection(*server.server_address, timeout=3)
                conn.request("POST", "/v1", json.dumps(data), headers)
                reply = conn.getresponse()
                result = reply.status, json.loads(reply.read())
                conn.close()
                return result

            try:
                headers["Authorization"] = "Bearer " + post(self.pair)[1]["token"]
                self.assertEqual(post(self.body), (200, {"message": "done"}))
                headers["Origin"] = "https://example.org"
                self.assertEqual(post(self.body)[0], 400)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()

import datetime as dt
import http.client
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/features/lab-directory"))
import picker

A = "485aa5ef-7a57-4fd8-8a22-4a44c8019866"
B = "9a143024-8e06-430f-9850-b0806c832bed"
HOST = "dev-test.invalid"


def record(key, address):
    return {"id": key, "name": "Demo", "status": "current", "address": address,
            "lastSync": dt.datetime.now(dt.timezone.utc).isoformat(),
            "applications": [{"name": "Studio", "hostname": HOST, "hasLogin": True}]}


class PickerTests(unittest.TestCase):
    def setUp(self):
        self.rows = [record(A, "192.0.2.1"), record(B, "192.0.2.2")]
        self.s = picker.Session("/dev/null", urlsplit("https://example.invalid"), "127.0.0.1:1080", 54321)
        self.addCleanup(self.s.stop)
        self.feed = patch.object(picker, "read_feed", side_effect=lambda *_: self.parsed()).start()
        self.addCleanup(patch.stopall)
        self.s.action({"action": "connect", "token": secrets.token_urlsafe(32)})

    def parsed(self):
        return picker.inventory({"version": 1, "labs": self.rows}, dt.datetime.now(dt.timezone.utc).timestamp())

    def test_project_only_reader_fields_and_handle_empty_stale_awaiting(self):
        self.rows[0]["applications"][0]["login"] = {"password": "must never be exposed"}
        self.rows[0]["lastSync"] = "2020-01-01T00:00:00Z"
        self.rows[1].update(address=None, status="awaiting", lastSync=None, applications=[])
        status = self.s.action({"action": "refresh"})
        self.assertNotIn("password", json.dumps(status))
        self.assertEqual([lab["status"] for lab in status["labs"]], ["stale", "awaiting"])
        with self.assertRaises(picker.PickerError):
            self.s.action({"action": "open", "lab": A, "host": HOST})
        self.rows.clear()
        self.assertEqual(self.s.action({"action": "refresh"})["labs"], [])

    def test_switch_removal_and_credential_expiry(self):
        start = subprocess.Popen
        with patch.object(picker.subprocess, "Popen", side_effect=lambda *args, **kw: start(["sleep", "90"], start_new_session=True)):
            self.s.action({"action": "open", "lab": A, "host": HOST})
            first = Path(self.s.profile.name)
            self.assertIn(HOST + "=192.0.2.1", (first / "user.js").read_text())
            self.assertNotIn(self.s.token, (first / "user.js").read_text())
            self.assertIn('user_pref("cambrian.directory.managed", true)', (first / "user.js").read_text())
            self.s.action({"action": "select"})
            self.assertFalse(first.exists())
            self.s.action({"action": "open", "lab": B, "host": HOST})
            second = Path(self.s.profile.name)
            self.assertNotEqual(first, second)
            self.assertIn(HOST + "=192.0.2.2", (second / "user.js").read_text())
            pac = (second / "lab.pac").read_text()
            self.assertIn("SOCKS5 127.0.0.1:1080", pac)
            self.assertNotIn("DIRECT", pac)
            self.rows[1]["applications"] = []
            self.s.action({"action": "refresh"})
            self.assertFalse(second.exists())
            self.feed.side_effect = PermissionError
            self.assertFalse(self.s.action({"action": "refresh"})["connected"])
            self.assertFalse(self.s.labs)

    def test_malformed_feed_and_duplicate_hosts_within_one_lab(self):
        for bad in ["foo|insecure.example", "a.example=127.0.0.1", "127.0.0.1"]:
            self.rows[0]["applications"][0]["hostname"] = bad
            with self.assertRaises(ValueError):
                self.parsed()
        self.rows[0] = record(A, "192.0.2.1")
        self.rows[0]["applications"] *= 2
        self.assertFalse(self.s.action({"action": "refresh"})["labs"])

    def test_local_control_origin_host_and_session(self):
        with picker.ThreadingHTTPServer(("127.0.0.1", 0), picker.Handler) as srv:
            srv.capability = secrets.token_urlsafe(32)
            srv.authority = f"127.0.0.1:{srv.server_port}"
            srv.session = self.s
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            headers = {"Host": srv.authority, "Origin": "http://" + srv.authority,
                       "Authorization": srv.capability, "Content-Type": "application/json"}
            for override, code in [({}, 200), ({"Origin": "https://wrong.invalid"}, 403),
                                   ({"Host": "wrong.invalid"}, 403), ({"Authorization": ""}, 403)]:
                conn = http.client.HTTPConnection("127.0.0.1", srv.server_port)
                conn.request("POST", "/session", json.dumps({"action": "status"}), headers | override)
                response = conn.getresponse()
                response.read()
                conn.close()
                self.assertEqual(response.status, code)
            srv.shutdown()
            thread.join()


if __name__ == "__main__":
    unittest.main()

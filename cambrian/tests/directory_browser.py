"""Exercise the packaged lab launch path against two isolated localhost TLS apps."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from host_overrides_browser import make_certs
from socks_proxy import SocksProxy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "directory"))
import picker


def serve(stack, authority, handler, certificate, names):
    server = ThreadingHTTPServer(authority, handler)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate / "server.crt", certificate / "server.key")
    tls.set_servername_callback(lambda sock, name, ctx: names.append(name))
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.server_close)
    stack.callback(server.shutdown)
    return server


def wait(check):
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(.2)
    raise AssertionError("Timed out waiting for expected browser traffic")


def run(binary):
    host = "dev-test.invalid"
    token = secrets.token_urlsafe(32)
    keys = ["485aa5ef-7a57-4fd8-8a22-4a44c8019866", "9a143024-8e06-430f-9850-b0806c832bed"]
    rows, received, names, ordinary = [], [], [], []
    class Site(BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def do_GET(self):
            if self.path == "/ordinary":
                ordinary.append((self.headers["Host"], self.client_address[0]))
            if self.path == "/":
                received.append((self.server.server_address[0], self.client_address[0],
                                 self.headers["Host"], self.headers.get("Cookie"), self.headers.get("Authorization")))
            self.send_response(200)
            self.send_header("Set-Cookie", "lab=isolated; Secure; SameSite=Strict")
            self.end_headers()
            self.wfile.write(b"Lab")

    class Directory(BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def do_GET(self):
            assert self.path == "/api/v1/labs"
            assert self.headers["Authorization"] == "Bearer " + token
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"version": 1, "labs": rows}).encode())

    with ExitStack() as stack:
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        make_certs(root)
        for key, address in zip(keys, ["127.0.0.1", "127.0.0.2"]):
            rows.append(dict(id=key, name="Lab", address=address, status="current",
                             lastSync=dt.datetime.now(dt.timezone.utc).isoformat(),
                             applications=[dict(name="App", hostname=host)]))
            serve(stack, (address, 443), Site, root, names)
        directory = serve(stack, ("127.0.0.1", 0), Directory, root, [])
        proxy = SocksProxy([443])
        stack.callback(proxy.close)
        refused = stack.enter_context(socket.socket())
        refused.bind(("127.0.0.1", 0))
        session = picker.Session(binary, urlsplit(f"https://localhost:{directory.server_port}"),
                                 f"127.0.0.1:{proxy.port}", refused.getsockname()[1], root / "ca.crt")
        stack.callback(session.stop)
        assert session.action({"action":"connect", "token":token})["connected"]
        for i, key in enumerate(keys):
            session.action({"action":"select"})
            session.action({"action":"open", "lab":key, "host":host})
            wait(lambda: len(received) >= i+1)
        assert received[:2] == [(row["address"], "127.0.0.3", host, None, None) for row in rows]
        assert host in names
        for row in rows:
            assert any(r.get("connected") and r["version"] == 5 and not r["domain"]
                       and r["host"] == row["address"] and r["port"] == 443 for r in proxy.records)
        ordinary_profile = root / "ordinary"
        ordinary_profile.mkdir()
        db = "sql:" + str(ordinary_profile)
        subprocess.run(["certutil", "-N", "--empty-password", "-d", db], check=True)
        subprocess.run(["certutil", "-A", "-d", db, "-n", "Fixture CA", "-t", "C,,",
                        "-i", str(root / "ca.crt")], check=True)
        normal = subprocess.Popen([binary, "--no-remote", "--profile", str(ordinary_profile), "https://localhost/ordinary"])
        try:
            wait(lambda: bool(ordinary))
            assert ordinary[0] == ("localhost", "127.0.0.1")
        finally:
            normal.terminate()
            normal.wait(timeout=15)
        rows[1]["applications"] = []
        session.refresh()
        assert session.child is None
        proxy.allowed_ports.clear()
        before = len(received)
        previous = len(proxy.records)
        session.action({"action":"open", "lab":keys[0], "host":host})
        wait(lambda: any(r.get("rejected") and r["host"] == rows[0]["address"]
                         for r in proxy.records[previous:]))
        time.sleep(2)
        assert len(received) == before, "Proxy refusal allowed a direct request"
        session.action({"action":"disconnect"})
    print("Passed TLS hostname, SOCKS5 numeric destinations, isolated cookies, app removal and proxy outage.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--firefox", type=Path, required=True)
    args = parser.parse_args()
    os.environ.setdefault("MOZ_HEADLESS", "1")
    run(args.firefox.resolve())

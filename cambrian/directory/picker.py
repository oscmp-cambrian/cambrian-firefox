"""Local control window for the CambrianFirefox portable launcher."""
import argparse
import datetime as dt
import hmac
import http.client
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import secrets
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from uuid import UUID

import tunnel

ASSETS = Path(__file__).resolve().parent
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
MAX_FEED = 4 * 1024 * 1024


class PickerError(ValueError):
    pass


def hostname(value):
    if not isinstance(value, str) or len(value) > 253:
        return False
    labels = value.split(".")
    return len(labels) > 1 and all(LABEL.fullmatch(x) for x in labels) and re.search("[a-z]", labels[-1])


def inventory(data, now):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1 or not isinstance(data.get("labs"), list):
        raise ValueError("Unsupported inventory")
    result = {}
    for lab in data["labs"]:
        key = str(UUID(lab["id"]))
        state = lab["status"]
        if key in result or state not in ("awaiting", "stale", "current") or not isinstance(lab["name"], str):
            raise ValueError("Invalid lab")
        address = lab["address"]
        if address is not None:
            if not isinstance(address, str):
                raise ValueError("Expected an IPv4 address")
            address = str(ipaddress.IPv4Address(address))
        expires = 0
        if state == "current":
            stamp = dt.datetime.fromisoformat(lab["lastSync"].replace("Z", "+00:00"))
            if not address or stamp.tzinfo is None:
                raise ValueError("Incomplete inventory")
            expires = min(now, stamp.timestamp()) + 900
            if expires <= now:
                state = "stale"
        apps = {}
        if not isinstance(lab["applications"], list):
            raise ValueError("Invalid application list")
        for item in lab["applications"]:
            host = item["hostname"]
            if not hostname(host) or host in apps or not isinstance(item["name"], str):
                raise ValueError("Invalid application")
            apps[host] = item["name"]
        result[key] = dict(id=key, name=lab["name"], address=address, status=state, expires=expires, apps=apps)
    return result


def read_feed(origin, token, context):
    conn = http.client.HTTPSConnection(origin.hostname, origin.port or 443, timeout=8,
                                       context=context)
    try:
        conn.request("GET", "/api/v1/labs", headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
        resp = conn.getresponse()
        if resp.status in (401, 403):
            raise PermissionError
        if resp.status != 200:
            raise ValueError("Unexpected Directory response")
        body = resp.read(MAX_FEED + 1)
        if len(body) > MAX_FEED:
            raise ValueError("Oversized inventory")
        return inventory(json.loads(body), time.time())
    finally:
        conn.close()


def write_prefs(profile, prefs):
    (profile / "user.js").write_text("".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n"
                                             for k, v in prefs.items()), encoding="utf-8")


def routes(profile, lab, proxy, refused_port, endpoint=None):
    hosts = sorted(lab["apps"])
    pac = profile / "lab.pac"
    pac.write_text("function FindProxyForURL(url, host) {\n"
                   f"  if (url.indexOf('https://') === 0 && {json.dumps(hosts)}.indexOf(host) >= 0) "
                   f"return {json.dumps('SOCKS5 ' + proxy)};\n"
                   f"  return 'PROXY 127.0.0.1:{refused_port}';\n}}\n", encoding="utf-8")
    write_prefs(profile, {
        "cambrian.directory.managed": True,
        "cambrian.socks.enabled": bool(endpoint),
        "cambrian.socks.socket": endpoint or "",
        "network.host_overrides": ",".join(f"{host}={lab['address']}" for host in hosts),
        "network.proxy.type": 2, "network.proxy.autoconfig_url": pac.as_uri(),
        "network.proxy.failover_direct": False, "network.proxy.allow_bypass": False,
        "network.proxy.no_proxies_on": "",
        "network.proxy.allow_hijacking_localhost": True, "network.dns.disablePrefetch": True,
        "network.prefetch-next": False, "network.http.speculative-parallel-limit": 0,
        "media.peerconnection.enabled": False, "browser.shell.checkDefaultBrowser": False,
        "browser.startup.page": 0, "browser.aboutwelcome.enabled": False,
        "browser.sessionstore.resume_from_crash": False,
    })


class Session:
    def __init__(self, binary, origin, proxy, refused_port, ca_file=None):
        self.binary, self.origin, self.proxy, self.refused_port = binary, origin, proxy, refused_port
        self.ca_file = ca_file
        self.selected = None
        self.ask = None
        self.tunnel = None
        self.context = ssl.create_default_context()
        if ca_file:
            self.context.load_verify_locations(cafile=ca_file)
        self.token = ""
        self.labs = {}
        self.active = None
        self.child = self.profile = None
        self.lock = threading.Lock()
        self.message = ""

    def stop(self):
        if self.child:
            try:
                os.killpg(self.child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                self.child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(self.child.pid, signal.SIGKILL)
                self.child.wait()
        self.child = self.active = None
        if self.tunnel:
            self.tunnel.close()
            self.tunnel = None
        if self.profile:
            self.profile.cleanup()
            self.profile = None

    def refresh(self):
        if not self.token:
            return
        try:
            labs = read_feed(self.origin, self.token, self.context)
            self.message = ""
        except PermissionError:
            self.token = ""
            labs = {}
            self.message = "The reader token has expired or was rejected. Connect again."
        except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
            labs = {}
            self.message = "Directory is unavailable or returned an invalid inventory."
        if self.active:
            key, address, hosts = self.active
            lab = labs.get(key)
            if not lab or lab["status"] != "current" or lab["address"] != address or set(lab["apps"]) != hosts:
                self.stop()
        self.labs = labs

    def action(self, data):
        with self.lock:
            action = data.get("action")
            try:
                rows = tunnel.connections()
            except (OSError, tunnel.TunnelError):
                rows = []
                self.message = "Cannot read saved connections. Check ssh.json."
            if action == "proxy":
                key = data.get("id")
                row = next((item for item in rows if item["id"] == key), None)
                if key != "" and not row:
                    raise PickerError("Connection unavailable. Choose another proxy.")
                self.stop()
                self.selected = row
                self.message = ""
            elif self.selected and self.selected not in rows:
                self.stop()
                self.message = "Connection changed. Select a proxy again."
                if action == "open":
                    raise PickerError(self.message)
            if action == "connect":
                token = data.get("token", "")
                if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
                    raise PickerError("Enter a Directory reader token from the Account page.")
                self.stop()
                self.token = token
            elif action == "disconnect":
                self.stop()
                self.token, self.labs, self.message = "", {}, ""
            elif action == "select":
                self.stop()
            elif action not in ("refresh", "open", "status", "proxy"):
                raise PickerError("Unknown action")
            if action in ("connect", "refresh", "open"):
                self.refresh()
            if action == "open":
                lab = self.labs.get(data.get("lab"))
                host = data.get("host")
                if not lab or lab["status"] != "current" or host not in lab["apps"]:
                    raise PickerError(self.message or "This application is no longer available. Refresh the inventory.")
                self.stop()
                self.profile = tempfile.TemporaryDirectory(prefix="cambrian-lab-")
                path = Path(self.profile.name)
                try:
                    if self.selected:
                        self.tunnel = tunnel.ManagedTunnel(
                            self.selected, self.ask, lab["address"] + ":443")
                        self.refresh()
                        current = self.labs.get(lab["id"])
                        if (not current or current["status"] != "current" or current["address"] != lab["address"]
                                or current["apps"] != lab["apps"] or self.selected not in tunnel.connections()):
                            raise PickerError("Inventory changed. Refresh before opening.")
                    routes(path, lab, self.proxy, self.refused_port,
                           self.tunnel.uri if self.tunnel else None)
                    if self.ca_file:
                        db = "sql:" + str(path)
                        subprocess.run(["certutil", "-N", "--empty-password", "-d", db], check=True)
                        subprocess.run(["certutil", "-A", "-d", db, "-n", "Cambrian lab", "-t", "C,,",
                                        "-i", self.ca_file], check=True)
                    self.child = subprocess.Popen(
                        [self.binary, "--no-remote", "--profile", str(path), "https://" + host + "/"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, start_new_session=True)
                    self.active = (lab["id"], lab["address"], set(lab["apps"]))
                except (tunnel.TunnelError, PickerError, TimeoutError) as error:
                    self.stop()
                    raise PickerError(str(error))
                except (OSError, subprocess.CalledProcessError):
                    self.stop()
                    raise PickerError("Firefox could not open the application.")
            return dict(connected=bool(self.token), message=self.message, labs=list(self.labs.values()),
                        origin=self.origin.geturl(), proxy=self.selected["name"] if self.selected else self.proxy,
                        external=self.proxy, selected=self.selected["id"] if self.selected else "",
                        choices=[dict(name=row["name"], id=row["id"]) for row in rows])

    def monitor(self, done):
        next_update = time.monotonic() + 30
        while not done.wait(1):
            with self.lock:
                if self.tunnel and not self.tunnel.alive():
                    self.message = self.tunnel.error
                    self.stop()
                if self.active and (self.child.poll() is not None or self.labs[self.active[0]]["expires"] <= time.time()):
                    self.stop()
                if time.monotonic() >= next_update:
                    self.refresh()
                    next_update = time.monotonic() + 30


class InteractiveOpen:
    """Let the standalone picker answer one prompt at a time during an open."""

    def __init__(self, session, data):
        self.responses = queue.Queue()
        self.answers = queue.Queue()
        self.session = session
        self.data = data
        self.challenge = None

    def ask(self, request):
        self.challenge = secrets.token_urlsafe(32)
        self.responses.put(dict(request, challenge=self.challenge))
        try:
            return self.answers.get(timeout=110)
        except queue.Empty:
            return None

    def run(self):
        self.session.ask = self.ask
        try:
            result = self.session.action(self.data)
        except PickerError as error:
            result = dict(error=str(error))
        except (OSError, ValueError, TypeError):
            result = dict(error="Unable to open this app. Refresh the Directory and retry.")
        finally:
            self.session.ask = None
        self.responses.put(result)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *args):
        pass

    def send(self, status, kind, content):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        assets = {"/": ("picker.html", "text/html; charset=utf-8"), "/picker.js": ("picker.js", "text/javascript"), "/picker.css": ("picker.css", "text/css")}
        if self.headers.get("Host") != self.server.authority or self.path not in assets:
            return self.send(404, "text/plain", b"")
        name, kind = assets[self.path]
        self.send(200, kind, (ASSETS / name).read_bytes())

    def do_POST(self):
        if (self.path != "/session" or self.headers.get("Host") != self.server.authority
                or self.headers.get("Origin") != "http://" + self.server.authority
                or not hmac.compare_digest(self.headers.get("Authorization", "").encode(), self.server.capability.encode())):
            return self.send(403, "text/plain", b"")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192 or self.headers.get("Content-Type") != "application/json":
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            if data.get("action") in ("open", "password"):
                with self.server.control:
                    task = self.server.opening
                    if data["action"] == "open":
                        if task:
                            raise PickerError("An application is already opening.")
                        task = self.server.opening = InteractiveOpen(self.server.session, data)
                        threading.Thread(target=task.run, daemon=True).start()
                    elif task and task.challenge and data.get("challenge") == task.challenge:
                        task.challenge = None
                        task.answers.put(data.get("password"))
                    else:
                        raise PickerError("Password request expired. Open the app again.")
                    out = task.responses.get()
                    if "prompt" not in out:
                        self.server.opening = None
            else:
                out = self.server.session.action(data)
        except PickerError as err:
            return self.send(400, "application/json", json.dumps({"error": str(err)}).encode())
        except (TypeError, ValueError):
            return self.send(400, "application/json", b'{"error":"Invalid request"}')
        self.send(200, "application/json", json.dumps(out).encode())


def prompt(request):
    tunnel.reply(**request)
    return json.loads(sys.stdin.readline() or "{}").get("password")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory-origin", default="https://lab-directory.oscmp.com")
    parser.add_argument("--socks5", default="127.0.0.1:1080", metavar="HOST:PORT")
    parser.add_argument("--lab-ca", type=Path, help="Additional public PEM CA for this temporary lab session (requires certutil)")
    parser.add_argument("--stdio", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    origin = urlsplit(args.directory_origin)
    proxy = urlsplit("//" + args.socks5)
    if origin.scheme != "https" or not origin.hostname or origin.username is not None or origin.path not in ("", "/") or origin.query or origin.fragment:
        parser.error("Directory must be an HTTPS origin")
    if not re.fullmatch(r"(?:[a-zA-Z0-9.-]+|\[[a-fA-F0-9:]+\]):[0-9]+", args.socks5) or not proxy.port:
        parser.error("Supply a SOCKS5 host and port")
    binary = ASSETS.parent / "app/firefox"
    os.umask(0o077)
    if args.stdio:
        with socket.socket() as refused:
            refused.bind(("127.0.0.1", 0))
            session = Session(binary, origin, args.socks5, refused.getsockname()[1], args.lab_ca)
            session.ask = prompt
            done = threading.Event()
            worker = threading.Thread(target=session.monitor, args=(done,), daemon=True)
            worker.start()
            try:
                for line in sys.stdin:
                    try:
                        tunnel.reply(**session.action(json.loads(line)))
                    except PickerError as error:
                        tunnel.reply(error=str(error))
            finally:
                done.set()
                worker.join()
                session.stop()
        return
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, socket.socket() as refused, tempfile.TemporaryDirectory(prefix="cambrian-picker-") as tmp:
        refused.bind(("127.0.0.1", 0))
        server.control = threading.Lock()
        server.opening = None
        server.authority = f"127.0.0.1:{server.server_port}"
        server.capability = secrets.token_urlsafe(32)
        server.session = Session(binary, origin, args.socks5, refused.getsockname()[1], args.lab_ca)
        done = threading.Event()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        worker = threading.Thread(target=server.session.monitor, args=(done,), daemon=True)
        worker.start()
        profile = Path(tmp)
        write_prefs(profile, {"cambrian.directory.picker": True, "network.proxy.type": 0, "browser.shell.checkDefaultBrowser": False,
                              "browser.aboutwelcome.enabled": False, "signon.rememberSignons": False})
        start = profile / "picker.html"
        start.write_text(f'<meta name="referrer" content="no-referrer"><meta http-equiv="refresh" content="0;url=http://{server.authority}/#{server.capability}">', encoding="utf-8")
        try:
            return subprocess.call([binary, "--no-remote", "--profile", str(profile), start.as_uri()])
        finally:
            done.set()
            if server.opening:
                server.opening.answers.put(None)
            server.shutdown()
            worker.join()
            with server.session.lock:
                server.session.stop()


if __name__ == "__main__":
    sys.exit(main())

"""Private per-session OpenSSH transport and per-user connection definitions."""
import contextlib
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "cambrian-firefox"
STORE = STATE / "ssh.json"
FIELDS = {"id", "name", "host", "user", "port", "identity"}


class TunnelError(ValueError):
    pass


def validate(rows):
    if not isinstance(rows, list) or len(rows) > 100:
        raise TunnelError("Save up to 100 connections.")
    names, ids = set(), set()
    for row in rows:
        if (not isinstance(row, dict) or set(row) != FIELDS or
                any(not isinstance(s, str) or (s and not s.isprintable()) or s != s.strip()
                    for s in row.values())):
            raise TunnelError("Check the connection fields for invalid characters.")
        name = row["name"].casefold()
        if not name or len(name) > 64 or name in names:
            raise TunnelError("Choose a unique name of 1–64 characters.")
        if not re.fullmatch(r"[a-f0-9-]{36}", row["id"]) or row["id"] in ids:
            raise TunnelError("Invalid connection ID.")
        if (len(row["host"]) > 253 or
                not all(re.fullmatch(r"[a-zA-Z0-9_](?:[a-zA-Z0-9_-]{0,61}[a-zA-Z0-9_])?", part)
                        for part in row["host"].split("."))):
            raise TunnelError("Enter the final SSH hostname or alias without a scheme, user or port.")
        if re.fullmatch(r"[.0-9]+", row["host"]):
            try:
                ipaddress.IPv4Address(row["host"])
            except ValueError:
                raise TunnelError("Enter a valid IPv4 address or host alias.")
        if row["user"] and not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}", row["user"]):
            raise TunnelError("Check the SSH username.")
        port = row["port"]
        if port and (not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535):
            raise TunnelError("SSH port must be between 1 and 65535.")
        identity = row["identity"]
        if identity and (len(identity) > 1024 or not identity.startswith(("/", "~/")) or
                         any(c in identity for c in "%$")):
            raise TunnelError("Use an absolute key file path or ~/ path, never a key or password.")
        names.add(name)
        ids.add(row["id"])
    return rows


def connections():
    try:
        return validate(json.loads(STORE.read_text("utf-8")))
    except FileNotFoundError:
        return []
    except (UnicodeError, json.JSONDecodeError):
        raise TunnelError("Saved SSH connections are unreadable. Check ssh.json.")


def save(rows, previous):
    validate(rows)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "ssh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if connections() != previous:
            raise TunnelError("Connections changed elsewhere. Reopen the editor.")
        with tempfile.NamedTemporaryFile(mode="w", dir=STATE, delete=False) as out:
            json.dump(rows, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(out.name, STORE)


def arguments(row):
    validate([row])
    args = []
    for key, option in [("user", "-l"), ("port", "-p"), ("identity", "-i")]:
        if row[key]:
            args.extend([option, row[key]])
    args.append(row["host"])
    return args


def environment():
    env = {k: os.environ[k] for k in ("HOME", "SSH_AUTH_SOCK", "USER", "LOGNAME") if k in os.environ}
    env.update(PATH=f"{HERE}:/usr/bin:/bin", LC_ALL="C")
    return env


def describe(row):
    process = subprocess.run([HERE / "ssh", "-G", *arguments(row)], env=environment(),
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=12)
    if process.returncode:
        raise TunnelError("Invalid SSH configuration. Check the host or alias.")
    info = {}
    for line in process.stdout.decode(errors="replace").splitlines():
        key, _, value = line.partition(" ")
        if key in ("user", "hostname", "port"):
            info[key] = value
    return dict(role="endpoint", host=info["hostname"], user=info["user"], port=info["port"])


def password_prompt(row, hop):
    reply(prompt=hop, id=row["id"])
    if not select.select([sys.stdin], [], [], 115)[0]:
        raise TunnelError("SSH password prompt timed out. Retry.")
    return json.loads(sys.stdin.buffer.readline() or "{}").get("password")


def target_address(target):
    host, _, port = target.rpartition(":")
    if not host or not host.isascii() or len(host) > 253 or not re.fullmatch(
        r"[a-zA-Z0-9_.-]+", host
    ) or not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise TunnelError("Enter a test destination as hostname:port or IPv4:port.")
    try:
        address = b"\x01" + ipaddress.IPv4Address(host).packed
    except ValueError:
        address = bytes((3, len(host))) + host.encode()
    return address + int(port).to_bytes(2, "big")


def probe(path, target=""):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(10)
        client.connect(str(path))
        client.sendall(b"\x05\x01\x00")
        if client.recv(2, socket.MSG_WAITALL) != b"\x05\x00":
            raise TunnelError("SOCKS5 handshake failed.")
        if target:
            client.sendall(b"\x05\x01\x00" + target_address(target))
            if client.recv(2, socket.MSG_WAITALL) != b"\x05\x00":
                raise TunnelError("SSH connected, but the destination refused the connection or forwarding is denied.")


class Tunnel:
    def __init__(self, row, target=""):
        args = ["ssh", "-N", "-T", "-D"]
        self.error = "SSH disconnected. Check the endpoint and relay, then retry."
        self.process = self.reader = None
        self.folder = tempfile.TemporaryDirectory(prefix="cambrian-ssh-", dir="/tmp")
        self.path = Path(self.folder.name) / "socks"
        self.failed = threading.Event()
        self.role = "endpoint"
        try:
            with socket.socket(socket.AF_UNIX) as listener:
                control = str(self.path.parent / "auth")
                listener.bind(control)
                listener.listen(1)
                env = environment()
                env["CAMBRIAN_PROMPT_SOCKET"] = control
                self.process = subprocess.Popen([*args, str(self.path), *arguments(row)],
                                                executable=HERE / "ssh", env=env,
                                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                stderr=subprocess.PIPE, start_new_session=True)
                self.reader = threading.Thread(target=self._watch, daemon=True)
                self.reader.start()
                deadline = time.monotonic() + 30
                while self.process.poll() is None:
                    if self.path.is_socket():
                        probe(self.path, target)
                        if self.alive():
                            return
                        break
                    if time.monotonic() > deadline:
                        raise TunnelError("SSH connection timed out. Check the endpoint and relay.")
                    ready = select.select([listener, sys.stdin], [], [], 0.05)[0]
                    if sys.stdin in ready:
                        raise TunnelError("SSH cancelled.")
                    if listener in ready:
                        with listener.accept()[0] as prompt:
                            prompt.settimeout(5)
                            hop = json.loads(prompt.makefile("rb").readline(8192))
                            self.role = hop["role"]
                            password = password_prompt(row, hop)
                            if not password or any(c in password for c in ("\r", "\n", "\0")):
                                raise TunnelError("SSH password cancelled or invalid.")
                            prompt.sendall(json.dumps(password).encode() + b"\n")
                            del password
                            deadline = time.monotonic() + 30
                self.reader.join(0.3)
                raise TunnelError(self.error)
        except BaseException as exc:
            self.close()
            if self.failed.is_set():
                raise TunnelError(self.error) from exc
            if isinstance(exc, TimeoutError):
                raise TunnelError("Connection timed out. Check the SSH route and destination.") from exc
            raise

    def _watch(self):
        for line in self.process.stderr:
            if b"HOST IDENTIFICATION HAS CHANGED" in line:
                self.error = "SSH host key changed. Stop and verify it with the administrator."
            elif b"host key is known" in line:
                self.error = "Unknown SSH host. Verify and enroll the endpoint and relay keys in known_hosts."
            elif b"Bad owner or permissions" in line:
                self.error = "SSH configuration has unsafe ownership or permissions."
            elif b"Could not resolve hostname" in line:
                self.error = "Unknown SSH endpoint or relay. Check the hostname and network."
            elif b"timed out" in line.lower() or b"timeout" in line.lower():
                self.error = "SSH connection timed out. Check the endpoint and relay."
            elif b"Permission denied (publickey)" in line:
                self.error = "SSH authentication failed. Check the user and unlock an authorized key in your agent."
            elif b"Permission denied" in line:
                self.error = f"SSH authentication failed at the {self.role}. Check the username, password or unlocked key."
            elif b"cannot listen" in line or b"Address already in use" in line:
                self.error = "Cannot bind the local SOCKS socket. Check permissions and retry."
            elif b"Connection refused" in line:
                self.error = "Connection refused. Check the SSH host, port and destination."
            elif b"administratively prohibited" in line:
                self.error = "SSH forwarding denied. Check the endpoint forwarding policy."
                self.failed.set()

    def alive(self):
        return self.process.poll() is None and self.path.is_socket() and not self.failed.is_set()

    def close(self):
        if self.process:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.process.pid, signal.SIGTERM)
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()
            if self.reader:
                self.reader.join(timeout=1)
            self.process.stderr.close()
            self.process = None
        self.folder.cleanup()


class ManagedTunnel:
    """Give the picker a per-app control pipe. EOF also retires SSH on picker death."""
    def __init__(self, row, ask=None, target=""):
        self.process = subprocess.Popen([sys.executable, "-B", str(HERE / "tunnel.py")],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.process.stdin.write(json.dumps(dict(action="connect", row=row, target=target)) + "\n")
            self.process.stdin.flush()
            response = json.loads(self.process.stdout.readline() or "{}")
            while "prompt" in response:
                answer = ask(response) if ask else None
                self.process.stdin.write(json.dumps(dict(password=answer)) + "\n")
                self.process.stdin.flush()
                response = json.loads(self.process.stdout.readline() or "{}")
            if "socket" not in response:
                raise TunnelError(response.get("error", "SSH could not start. Check the saved connection."))
            self.uri = response["socket"]
        except BaseException:
            self.close()
            raise

    def alive(self):
        return self.process.poll() is None

    @property
    def error(self):
        return json.loads(self.process.stdout.readline() or "{}").get("error", "SSH disconnected.")

    def close(self):
        self.process.stdin.close()
        self.process.wait()
        self.process.stdout.close()


def reply(**fields):
    print(json.dumps(fields), flush=True)


def main():
    os.umask(0o077)
    request = json.loads(sys.stdin.buffer.readline())
    rows = connections()
    if request["action"] == "list":
        reply(rows=rows)
    elif request["action"] == "save":
        save(request["rows"], request["previous"])
        reply(rows=request["rows"])
    elif request["action"] == "describe":
        reply(endpoint=describe(request["row"]))
    elif request["action"] in ("connect", "test"):
        row = request["row"]
        testing = request["action"] == "test"
        target = request.get("target", "")
        if target:
            target_address(target)
        if not testing and row not in rows:
            raise TunnelError("Connection changed. Select it again.")
        with contextlib.closing(Tunnel(row, target)) as tunnel:
            if testing:
                reply(tested=True)
                return
            reply(socket=tunnel.path.as_uri())
            while tunnel.alive():
                if select.select([sys.stdin], [], [], 0.25)[0]:
                    return
            raise TunnelError(tunnel.error)


if __name__ == "__main__":
    try:
        main()
    except TunnelError as error:
        reply(error=str(error))
    except (OSError, subprocess.SubprocessError):
        reply(error="Check your local SSH installation, connection settings and file permissions.")

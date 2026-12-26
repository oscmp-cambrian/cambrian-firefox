"""End-to-end portable SSH test. Only run as the disposable native builder."""
import argparse
from contextlib import contextmanager, ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import signal
import socket
from pathlib import Path
import subprocess
import tempfile
import threading

from site_mute_browser import browser, check, content, reserve_port
from directory_browser import wait


@contextmanager
def endpoints():
    ssh = Path.home() / ".ssh"
    if Path.home() != Path("/home/builder") or os.getuid() != 10001:
        raise RuntimeError("Use a disposable Firefox builder container")
    ssh.mkdir(mode=0o700, exist_ok=True)
    with ExitStack() as stack:
        config = ssh / "config"
        if config.exists() or config.is_symlink():
            raise RuntimeError("Refusing to overwrite existing SSH configuration")
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=ssh)))
        def key(name):
            path = folder / name
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", path], check=True)
            return path
        client = key("client")
        client.with_suffix(".pub").chmod(0o600)
        bad = key("bad")
        known = folder / "known"
        logs, configs, hosts, processes = {}, [], [], {}
        for name in ("relay", "office", "workshop"):
            port = reserve_port()
            host = key(name)
            hosts.append(f"[127.0.0.1]:{port} " + host.with_suffix(".pub").read_text())
            daemon = folder / (name + ".conf")
            logs[name] = folder / (name + ".log")
            daemon.write_text(f"""Port {port}
ListenAddress 127.0.0.1
HostKey {host}
PidFile {folder}/{name}.pid
AuthorizedKeysFile {client}.pub
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM yes
LogLevel DEBUG
""")
            proc = subprocess.Popen(["/usr/sbin/sshd", "-D", "-f", daemon, "-E", logs[name]],
                                    start_new_session=True)
            processes[name] = proc
            stack.callback(proc.wait, timeout=10)
            stack.callback(proc.terminate)
            wait(lambda: logs[name].exists() and "Server listening" in logs[name].read_text())
            configs.append(f"""Host {name}
    HostName 127.0.0.1
    Port {port}
    UserKnownHostsFile {known}
    IdentitiesOnly yes
    IdentityFile {client}
""" + ("    ProxyJump relay\n" if name != "relay" else ""))
        known.write_text("".join(hosts))
        with config.open("x") as out:
            stack.callback(config.unlink)
            config.chmod(0o600)
            out.write("".join(configs))
        yield logs, config, known, client, bad, processes


MODULE = """
 const { SocksProxy:s } = ChromeUtils.importESModule(
   "moz-src:///browser/components/customizableui/SocksProxy.sys.mjs");
 const prefs = Services.prefs;
 const socket = () => prefs.getStringPref("cambrian.socks.socket", "");
 const doc = window.document;
 const id = name => doc.getElementById(name);
 async function menu() {
   let panel = window.PanelUI;
   await panel.show();
   await wait(() => id("appMenu-more-button2"));
   await sleep(450);
   id("appMenu-more-button2").doCommand();
   await wait(() => id("appmenu-socks-button"));
   await sleep(350);
   id("appmenu-socks-button").doCommand();
   await wait(() => id("socks-edit"));
 }
"""


def run(binary):
    received = []
    hanging = threading.Event()
    class Site(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            received.append((self.path, self.headers["Host"]))
            if self.path == "/hold":
                hanging.wait(12)
                return
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"OK")

    with ExitStack() as stack:
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        logs, config, known, client, bad, processes = stack.enter_context(endpoints())
        server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Site))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        stack.callback(hanging.set)
        port = server.server_port
        marker = f"target localhost port {port}"
        mapped = f"target 127.0.0.1 port {port}"
        def launch():
            return browser(binary, root, XDG_STATE_HOME=str(root))
        with launch() as c:
            check(c, MODULE + """
              await menu();
              if ((await s.list()).length) return "expected empty menu";
              id("socks-edit").doCommand();
              await wait(() => Services.wm.getMostRecentWindow(null).document.getElementById("add"));
              const win = Services.wm.getMostRecentWindow(null);
              const el = name => win.document.getElementById(name);
              await wait(() => !el("add").disabled);
              for (let name of ["Office","Workshop"]) {
                el("add").click();
                for (let [key, value] of [["name",name],["host",name.toLowerCase()]]) {
                  el(key).value = value;
                  el(key).dispatchEvent(new win.Event("input",{bubbles:true}));
                }
              }
              prefs.setBoolPref("signon.rememberSignons", true);
              let sample = " " + Services.uuid.generateUUID() + " ";
              for (let [key,value] of [["target","127.0.0.1:" + arguments[0]],["password",sample]]) {
                el(key).value = value;
                el(key).dispatchEvent(new win.Event("input", { bubbles: true }));
              }
              el("remember").click();
              el("test").click();
              await wait(() => !el("save").disabled);
              if (!el("message").hasAttribute("data-success")) return el("message").textContent;
              if ((await s.list()).length || (await Services.logins.getAllLogins()).length ||
                  s.status !== "Off") return "draft test changed saved settings";
              el("save").click();
              await wait(() => win.closed);
              let rows = await s.list();
              let logins = await Services.logins.getAllLogins();
              if (logins.length !== 1 || logins[0].password !== sample ||
                  !logins[0].origin.startsWith("cambrian-ssh://") ||
                  !logins[0].httpRealm.includes(rows[1].id)) return "login isolation";
              return rows.length === 2 && !JSON.stringify(rows).includes(sample) && s.status === "Off";
            """, port)
        with launch() as c:
            check(c, MODULE + """
              let rows = await s.list();
              const { LoginHelper } = ChromeUtils.importESModule("resource://gre/modules/LoginHelper.sys.mjs");
              let logins = await LoginHelper.getAllUserFacingLogins();
              if (logins.length !== 1 || !logins[0].displayOrigin.includes("SSH endpoint")) return "Passwords entry";
              const forget = new Map([[rows[1].id, {forget: true}]]);
              await s.save(window, rows, rows, forget);
              if ((await Services.logins.getAllLogins()).length) return "forget password";
              prefs.setIntPref("network.proxy.type", 0);
              prefs.setStringPref("network.proxy.socks", "previous.invalid");
              prefs.setStringPref("network.host_overrides","dev-test.invalid=127.0.0.1");
              prefs.lockPref("network.proxy.type");
              await s.connect(rows[0], window);
              prefs.unlockPref("network.proxy.type");
              if (s.id) return "ignored locked setting";
              await menu();
              id("socks-" + rows[0].id).doCommand();
              await wait(() => s.status === "Connected" || s.status.startsWith("Failed"));
              return s.status === "Connected" || s.status;
            """)
            with socket.socket() as silent:
                silent.bind(("127.0.0.1", 0))
                silent.listen(2)
                check(c, MODULE + """
                  const active = socket();
                  const draft = {...(await s.list())[0], host:"127.0.0.1", port:arguments[0]};
                  for (let cancel of [true, false]) {
                    const stop = new AbortController();
                    if (cancel) window.setTimeout(() => stop.abort(), 500);
                    try {
                      await s.test(draft, window, {}, "", stop.signal);
                      return "silent server passed";
                    } catch (error) {
                      if (!error.message.includes(cancel ? "cancelled" : "timed out")) return error.message;
                    }
                    if (s.status !== "Connected" || socket() !== active) return "draft interrupted active tunnel";
                  }
                  return true;
                """, str(silent.getsockname()[1]))
            for index, name in enumerate(("office", "workshop")):
                check(c, MODULE + """
                  if (arguments[0]) {
                    s.connect((await s.list())[1], {confirm:()=>true});
                    await wait(() => s.status === "Connected" || s.status.startsWith("Failed"));
                  }
                  if (s.status !== "Connected") return s.status;
                  for (let host of ["localhost", "dev-test.invalid"]) {
                    let response = await window.fetch("http://" + host + ":" + arguments[1] + "/proof",
                      {cache:"no-store"});
                    if (await response.text() !== "OK") return "unexpected body";
                  }
                  return true;
                """, index, port)
                trace = logs[name].read_text()
                assert marker in trace and mapped in trace, "Wrong exit, DNS or mapping"
                assert marker not in logs["relay"].read_text()
                assert mapped not in logs["relay"].read_text()
                assert received[-2:] == [("/proof", f"{host}:{port}") for host in ("localhost","dev-test.invalid")]
                print(name, "verified remote hostname and mapped IPv4 through fixed relay")
            check(c, MODULE + """
              window.fetch("http://localhost:" + arguments[0] + "/hold").catch(() => {});
              return true;
            """, port)
            wait(lambda: any(path == "/hold" for path, _ in received))
            path = Path(content(c, MODULE + "return socket().slice(7);"))
            # Locate just this disposable SSH child by its unique private socket.
            for command in Path("/proc").glob("[0-9]*/cmdline"):
                try:
                    argv = command.read_bytes().split(b"\0")
                except (PermissionError, FileNotFoundError, ProcessLookupError):
                    continue
                if b"-D" in argv and os.fsencode(path) in argv:
                    os.kill(int(command.parent.name), signal.SIGTERM)
                    break
            else:
                raise AssertionError("Private SSH process missing")
            wait(lambda: not path.exists())
            check(c, MODULE + """
              await wait(() => s.status.startsWith("Failed"));
              try {
                await window.fetch("http://127.0.0.1:" + arguments[0] + "/leak");
                return "fallback after disconnect";
              } catch {}
              return true;
            """, port)
            hanging.set()
            original = known.read_text()
            known.write_text(original.replace(original.splitlines()[-1].split(" ", 1)[1],
                                             bad.with_suffix(".pub").read_text().strip()))
            check(c, MODULE + """
              await s.connect((await s.list())[1], window);
              return s.status.includes("key changed") || s.status;
            """)
            known.write_text(original)
            original = config.read_text()
            config.write_text(original.replace(str(client), str(bad)))
            check(c, MODULE + """
              await s.connect((await s.list())[0], {confirm:()=>true});
              return s.status.includes("authentication failed") || s.status;
            """)
            config.write_text(original)
            check(c, MODULE + """
              s.connect((await s.list())[0], window);
              await wait(() => s.status === "Connected");
              return true;
            """)
            path = Path(content(c, MODULE + "return socket().slice(7);"))
            assert path.is_socket() and path.parent.stat().st_mode & 0o777 == 0o700
        wait(lambda: not path.exists())
        with launch() as c:
            check(c, MODULE + """
              if (!s.id || !s.status.startsWith("Disconnected")) return "startup";
              try {
                await window.fetch("http://127.0.0.1:" + arguments[0] + "/leak");
                return "direct fallback";
              } catch {}
              s.off();
              return prefs.getIntPref("network.proxy.type") === 0 &&
                prefs.getStringPref("network.proxy.socks") === "previous.invalid";
            """, port)
        assert not any(path == "/leak" for path, _ in received)
        print("Passed unsaved draft test, Firefox Passwords, forget, restart, two exits, key rejection, auth failure, Off and cleanup.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--firefox", required=True)
    run(parser.parse_args().firefox)

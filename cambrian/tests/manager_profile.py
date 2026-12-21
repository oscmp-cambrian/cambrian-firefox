#!/usr/bin/env python3
"""Exercise the chrome manager across real restarts of two disposable profiles."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from host_overrides_browser import Marionette, content, reserve_port, wait_port


def visit(binary, profile, change=False):
    port = reserve_port()
    (profile / "user.js").write_text(f'user_pref("marionette.port", {port});\n')
    with subprocess.Popen([
        binary, "--headless", "--no-remote", "--profile", str(profile),
        "--marionette", "--remote-allow-system-access", "about:blank",
    ], env={**os.environ, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"}) as browser:
        try:
            wait_port(port, browser)
            client = Marionette("127.0.0.1", port)
            try:
                client.command("WebDriver:NewSession", {
                    "capabilities": {"alwaysMatch": {"acceptInsecureCerts": False}}
                })
                client.command("Marionette:SetContext", {"value": "chrome"})
                if change:
                    result = content(client, """
                      const manager = window.openDialog(
                        "chrome://browser/content/hostOverrides.xhtml", "_blank",
                        "chrome,resizable,width=740,height=540"
                      );
                      return new Promise(resolve => {
                        manager.addEventListener("load", () => {
                          const doc = manager.document;
                          doc.getElementById("add").click();
                          for (const [field, value] of [
                            [".host", "Shop.Example."], [".address", "192.0.2.10"]
                          ]) {
                            const input = doc.querySelector(field);
                            input.value = value;
                            input.dispatchEvent(new manager.Event("input", { bubbles: true }));
                          }
                          doc.getElementById("apply").click();
                          resolve(true);
                        }, { once: true });
                      });
                    """)
                    if not result:
                        raise RuntimeError("Manager did not finish")
                return content(client, """
                    const dns = Components.classes["@mozilla.org/network/dns-service;1"]
                      .getService(Components.interfaces.nsIDNSService);
                    return dns.getHostOverride("shop.example");
                """)
            finally:
                client.command("Marionette:Quit", {"flags": ["eAttemptQuit"]})
                client.sock.close()
                browser.wait(timeout=20)
        finally:
            if browser.poll() is None:
                browser.terminate()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--firefox", required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="manager-profile-") as temp:
        first = Path(temp) / "first"
        second = Path(temp) / "second"
        first.mkdir()
        second.mkdir()
        result = {
            "applied": visit(args.firefox, first, True),
            "restarted": visit(args.firefox, first),
            "unrelated": visit(args.firefox, second),
        }
        print(json.dumps(result))
        if result != {"applied": "192.0.2.10", "restarted": "192.0.2.10", "unrelated": ""}:
            raise SystemExit("Unexpected persisted or cross-profile mapping")


if __name__ == "__main__":
    main()

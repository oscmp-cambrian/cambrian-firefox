"""Exercise creation-time inheritance in a packaged browser and real profiles."""
import argparse
from contextlib import contextmanager, ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import tempfile
import threading

from host_overrides_browser import Marionette, content, reserve_port, wait_port


@contextmanager
def browser(binary, profile, **env):
    port = reserve_port()
    (profile / "user.js").write_text(
        f'user_pref("marionette.port", {port});\n'
        'user_pref("dom.disable_open_during_load", false);\n'
        'user_pref("browser.shell.checkDefaultBrowser", false);\n'
        'user_pref("browser.aboutwelcome.enabled", false);\n'
        'user_pref("media.autoplay.default", 0);\n'
        'user_pref("media.useAudioChannelService.testing", true);\n')
    with subprocess.Popen([binary, "--headless", "--no-remote", "--profile", str(profile),
                           "--marionette", "about:blank"],
                          env={**os.environ, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1", **env}) as proc:
        try:
            wait_port(port, proc)
            client = Marionette("127.0.0.1", port)
            client.command("WebDriver:NewSession", {
                "capabilities": {"alwaysMatch": {"acceptInsecureCerts": False}}
            })
            client.command("Marionette:SetContext", {"value": "chrome"})
            try:
                yield client
            finally:
                client.command("Marionette:Quit", {"flags": ["eAttemptQuit"]})
                client.sock.close()
                proc.wait(timeout=20)
        finally:
            if proc.poll() is None:
                proc.terminate()


def check(c, script, *args):
    value = content(c, """
      const g = window.gBrowser;
      const sleep = ms => new Promise(r => window.setTimeout(r, ms));
      async function wait(predicate) {
        for (let i = 0; i < 120; i++) {
          if (predicate()) return;
          await sleep(60);
        }
        throw new Error("Timeout waiting for " + predicate);
      }
      return (async () => {""" + script + "})();", list(args))
    if value is not True:
        raise AssertionError(value)


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/child")
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write((
            '<!doctype html><title>Audio fixture</title>'
            f'<a style="position:fixed;inset:0" rel="noreferrer" '
            f'href="http://127.0.0.2:{self.server.server_port}/child">Link</a>'
        ).encode())


def link_menu(c, action):
    c.command("Marionette:SetContext", {"value": "content"})
    c.command("WebDriver:PerformActions", {"actions": [{
        "id": "mouse", "type": "pointer", "parameters": {"pointerType": "mouse"},
        "actions": [{"type": "pointerMove", "x": 48, "y": 48},
                    {"type": "pointerDown", "button": 2},
                    {"type": "pointerUp", "button": 2}],
    }]})
    c.command("Marionette:SetContext", {"value": "chrome"})
    check(c, """
      const menu = window.document.getElementById("contentAreaContextMenu");
      await wait(() => menu.state === "open");
      const item = window.document.getElementById(arguments[0]);
      if (!item || item.hidden) return "missing link action";
      item.doCommand();
      menu.hidePopup();
      return true;
    """, action)


def descendants(binary, root, urls):
    with browser(binary, root) as c:
        c.command("Marionette:SetContext", {"value": "content"})
        c.command("WebDriver:Navigate", {"url": urls[0]})
        c.command("Marionette:SetContext", {"value": "chrome"})
        check(c, """
          g.selectedTab.toggleMuteAudio();
          return g.selectedBrowser.audioMuted;
        """)
        link_menu(c, "context-openlinkintab")
        check(c, """
          await wait(() => g.tabs[1]?.linkedBrowser.contentTitle === "Audio fixture");
          if (!g.tabs[1].linkedBrowser.audioMuted) return "Open Link in New Tab lost manual mute";
          g.selectedTab = g.tabs[0];
          return true;
        """)
        link_menu(c, "context-openlink")
        check(c, """
          const win = () => Array.from(Services.wm.getEnumerator("navigator:browser"))
            .find(w => w !== window && w.gBrowserInit?.delayedStartupFinished);
          await wait(win);
          const other = win();
          await wait(() => other.gBrowser.selectedBrowser.contentTitle === "Audio fixture");
          if (!other.gBrowser.selectedBrowser.audioMuted) return "New Window lost manual mute";
          other.close();
          const a = g.tabs[0];
          await wait(() => g.tabs[1]?.linkedBrowser.contentTitle === "Audio fixture");
          const b = g.tabs[1];
          const child = parent => g.addTrustedTab(arguments[0], {openerBrowser:parent.linkedBrowser});
          const c = child(b), d = child(c);
          b.toggleMuteAudio();
          if (b.muted || !a.muted || !c.muted || !d.muted) return "local unmute";
          g.siteMute.toggle(a);
          const sibling = g.addTrustedTab(a.linkedBrowser.currentURI.spec);
          a.toggleMuteAudio();
          if (a.muted || a.linkedBrowser.audioMuted || !sibling.muted) return "dual unmute";
          a.linkedBrowser.reload();
          await wait(() => !a.linkedBrowser.webProgress.isLoadingDocument);
          if (a.muted) return "exception lost on reload";
          const e = child(a);
          if (!e.muted || !d.muted) return "exception leaked";
          g.siteMute.toggle(a);
          if (e.muted || sibling.muted || !d.muted) return "explicit site release";
          g.siteMute.toggle(a);
          if (!a.muted) return "old exception survived new rule";
          g.siteMute.toggle(a);
          return !a.muted;
        """, urls[2])


def run(binary):
    with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
        port = reserve_port()
        urls = []
        for i in range(1, 5):
            host = f"127.0.0.{i}"
            server = stack.enter_context(ThreadingHTTPServer((host, port), Page))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            urls.append(f"http://{host}:{port}/")
        with tempfile.TemporaryDirectory() as isolated:
            descendants(binary, Path(isolated), urls)
        with browser(binary, Path(temp)) as c:
            c.command("Marionette:SetContext", {"value": "content"})
            c.command("WebDriver:Navigate", {"url": urls[0]})
            c.command("Marionette:SetContext", {"value": "chrome"})
            check(c, """
              const [a,b] = arguments;
              let first = g.selectedTab;
              let second = g.addTrustedTab(a + "pinned");
              g.pinTab(second);
              let other = g.addTrustedTab(b);
              g.selectedTab = first;
              await wait(() => [first,second,other].every(t => t.linkedBrowser.contentTitle === "Audio fixture"));
              second.toggleMuteAudio();
              let menu = window.document.getElementById("tabContextMenu");
              menu.openPopup(first, {triggerEvent:new window.MouseEvent("contextmenu", {button:2})});
              await wait(() => menu.state === "open");
              let item = window.document.getElementById("context_toggleMuteSite");
              if (item.hidden || !item.label.includes("Mute Site")) return "menu";
              item.doCommand();
              menu.hidePopup();
              let future = g.addTrustedTab(a);
              return first.linkedBrowser.audioMuted && second.linkedBrowser.audioMuted &&
                future.linkedBrowser.audioMuted && !other.linkedBrowser.audioMuted;
            """, *urls)
            for i in (1, 2):
                c.command("Marionette:SetContext", {"value": "content"})
                handles = set(c.command("WebDriver:GetWindowHandles", {}))
                content(c, 'window.open(arguments[0], "_blank", "noopener");',
                        [urls[i] + ("redirect" if i == 1 else "child")])
                c.command("Marionette:SetContext", {"value": "chrome"})
                check(c, """
                  let child = () => g.tabs.find(t => t.linkedBrowser.currentURI.spec === arguments[0] + "child");
                  await wait(child);
                  g.selectedTab = child();
                  return child().linkedBrowser.audioMuted || [child().label,child().siteMuteReasons];
                """, urls[i])
                c.command("Marionette:SetContext", {"value": "content"})
                new = set(c.command("WebDriver:GetWindowHandles", {})) - handles
                c.command("WebDriver:SwitchToWindow", {"handle": new.pop()})
                c.command("Marionette:SetContext", {"value": "chrome"})
            check(c, """
              let [a,b,c,d] = arguments;
              let find = url => g.tabs.find(t => t.linkedBrowser.currentURI.spec === url);
              let last = find(c+"child");
              g.removeTab(find(b+"child"), {animate:false});
              g.removeTab(last, {animate:false});
              await wait(() => !last.isConnected);
              await sleep(300);
              ChromeUtils.importESModule("moz-src:///browser/components/sessionstore/SessionStore.sys.mjs").SessionStore.undoCloseTab(window, 0);
              await wait(() => find(c+"child"));
              last = find(c+"child");
              await wait(() => last.linkedBrowser.contentTitle === "Audio fixture");
              if (!last.linkedBrowser.audioMuted || last.manualMuted) return "undo close";
              let win = window.OpenBrowserWindow();
              await wait(() => win.gBrowserInit?.delayedStartupFinished);
              let moved = win.gBrowser.adoptTab(last, {selectTab:true});
              if (!moved?.linkedBrowser.audioMuted) return "adoption";
              last = g.adoptTab(moved, {selectTab:true});
              win.close();
              if (!last?.linkedBrowser.audioMuted) return "move back";
              g.siteMute.toggle(last);
              let leaf = g.addTrustedTab(d, {openerBrowser:last.linkedBrowser});
              g.siteMute.updateMenu(last);
              let sources = window.document.getElementById("context_unmuteInherited");
              if (sources.hidden || !g.getTabTooltip(last).includes("127.0.0.1")) return "source";
              sources.firstElementChild.firstElementChild.doCommand();
              if (!leaf.linkedBrowser.audioMuted || !find(a+"pinned").manualMuted ||
                  find(a).muted || find(b).muted) return "independent";
              g.siteMute.toggle(last);
              if (leaf.muted || last.muted) return "release";
              g.siteMute.toggle(find(a));
              return !leaf.muted;
            """, *urls)
        with browser(binary, Path(temp)) as c:
            check(c, """
              let tab = g.addTrustedTab(arguments[0]);
              await wait(() => tab.linkedBrowser.contentTitle === "Audio fixture");
              if (!tab.linkedBrowser.audioMuted || tab.manualMuted) return "restart";
              let win = window.OpenBrowserWindow({private:true});
              await wait(() => win.gBrowserInit?.delayedStartupFinished);
              let other = win.gBrowser.addTrustedTab(arguments[0]);
              await wait(() => other.linkedBrowser.contentTitle === "Audio fixture");
              if (other.muted) return "private isolation";
              win.gBrowser.siteMute.toggle(other);
              win.close();
              g.siteMute.toggle(tab);
              return !tab.muted;
            """, *urls)
    print("Passed link menu tab/window, dual unmute, site mute, pinned/manual, two noopener generations, redirect, release and restart.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--firefox", required=True)
    run(parser.parse_args().firefox)

/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

import { Subprocess } from "resource://gre/modules/Subprocess.sys.mjs";

const prefs = Services.prefs;
const ENABLED = "cambrian.socks.enabled";
const SOCKET = "cambrian.socks.socket";
const SAVED = "cambrian.socks.saved";
const BLOCK = "file:///dev/null";
const changes = {
  "network.proxy.socks": BLOCK,
  "network.proxy.socks_port": 0,
  "network.proxy.socks_version": 5,
  "network.proxy.socks5_remote_dns": true,
  "network.proxy.http": "",
  "network.proxy.ssl": "",
  "network.proxy.no_proxies_on": "",
  "network.proxy.allow_hijacking_localhost": true,
  "network.proxy.failover_direct": false,
  "network.proxy.allow_bypass": false,
  "network.dns.disablePrefetch": true,
  "network.prefetch-next": false,
  "network.http.speculative-parallel-limit": 0,
  "media.peerconnection.enabled": false,
  "network.proxy.type": 1,
};
const types = { string: "String", boolean: "Bool", number: "Int" };

function setPref(key, value) {
  if (value === null) {
    prefs.clearUserPref(key);
  } else {
    prefs["set" + types[typeof value] + "Pref"](key, value);
  }
}

function route(path = BLOCK) {
  prefs.getDefaultBranch("").setStringPref(SOCKET, path);
  Services.obs.notifyObservers(null, "net:cancel-all-connections");
  Services.obs.notifyObservers(null, "net:prune-all-connections");
  Services.dns.clearCache(true);
}

async function launch(data) {
  let root = Services.dirsvc.get("GreD", Ci.nsIFile).parent;
  root.append("directory");
  root.append("tunnel.py");
  if (!root.exists()) {
    throw new Error("Install the complete CambrianFirefox package.");
  }
  let proc = await Subprocess.call({
    command: "/usr/bin/python3",
    arguments: ["-B", root.path],
  });
  await proc.stdin.write(JSON.stringify(data) + "\n");
  let buffer = "";
  async function read() {
    while (!buffer.includes("\n")) {
      let chunk = await proc.stdout.readString();
      if (!chunk) {
        throw new Error("SSH stopped. Check the connection and retry.");
      }
      buffer += chunk;
    }
    let end = buffer.indexOf("\n");
    let response = JSON.parse(buffer.slice(0, end));
    buffer = buffer.slice(end + 1);
    if (response.error) {
      throw new Error(response.error);
    }
    return response;
  }
  return { proc, read };
}

async function request(data) {
  let { proc, read } = await launch(data);
  try {
    return (await read()).rows;
  } finally {
    await proc.wait();
  }
}

let saved = JSON.parse(prefs.getStringPref(SAVED, "null"));
let state = saved ? "Disconnected · choose Retry or Off" : "Off";
let current;
let serial = 0;
const views = new Map();

function announce(message) {
  state = message;
  for (let view of views.keys()) {
    SocksProxy.render(view);
  }
}

function stop() {
  ++serial;
  if (current) {
    current.stdin.close().catch(() => {});
    current = null;
  }
}

Services.obs.addObserver(stop, "quit-application-granted");

export const SocksProxy = {
  get status() {
    return state;
  },

  get id() {
    return saved?.id;
  },

  list() {
    return request({ action: "list" });
  },

  async save(win, rows, previous) {
    let edited = saved && !rows.some(row =>
      row.id === saved.id && JSON.stringify(row) ===
        JSON.stringify(previous.find(item => item.id === row.id))
    );
    if (edited && !win.confirm("Disconnect and restore Firefox settings to change the selected connection?")) {
      return false;
    }
    await request({ action: "save", rows, previous });
    if (edited) {
      this.off();
    }
    return true;
  },

  off() {
    if (!saved) {
      return;
    }
    stop();
    route();
    for (let [key, value] of Object.entries(saved.previous)) {
      setPref(key, value);
    }
    saved = null;
    prefs.clearUserPref(ENABLED);
    prefs.clearUserPref(SAVED);
    prefs.savePrefFile(null);
    announce("Off");
  },

  async connect(row, win) {
    if (prefs.getBoolPref("cambrian.directory.managed", false) ||
        prefs.getBoolPref("cambrian.directory.picker", false) ||
        [...Object.keys(changes), ENABLED, SAVED, SOCKET].some(k => prefs.prefIsLocked(k)) ||
        prefs.prefIsLocked("network.proxy.autoconfig_url")) {
      announce("Proxy settings are managed. No change made.");
      return;
    }
    if (saved && saved.id !== row.id && !win.confirm("Switch to " + row.name + " and close current connections?")) {
      return;
    }
    stop();
    let ticket = serial;
    let previous = saved?.previous ?? {};
    if (!saved) {
      for (let [key, value] of Object.entries(changes)) {
        previous[key] = prefs.prefHasUserValue(key)
          ? prefs["get" + types[typeof value] + "Pref"](key)
          : null;
      }
    }
    saved = { id: row.id, name: row.name, previous };
    prefs.setStringPref(SAVED, JSON.stringify(saved));
    prefs.clearUserPref(SOCKET);
    prefs.setBoolPref(ENABLED, true);
    route();
    for (let [key, value] of Object.entries(changes)) {
      setPref(key, value);
    }
    prefs.savePrefFile(null);
    announce("Connecting…");
    try {
      let { proc, read } = await launch({ action: "connect", row });
      if (serial !== ticket) {
        await proc.stdin.close();
        return;
      }
      current = proc;
      let response = await read();
      if (ticket !== serial) {
        return;
      }
      if (!/^file:\/\/\/tmp\/cambrian-ssh-[a-z0-9_]+\/socks$/.test(response.socket)) {
        throw new Error("Invalid SSH socket.");
      }
      route(response.socket);
      announce("Connected");
      await read();
    } catch (error) {
      if (ticket === serial) {
        stop();
        route();
        announce("Failed · " + error.message);
      }
    }
  },

  show(view, win) {
    views.set(view, win);
    view.addEventListener("ViewHiding", () => views.delete(view), { once: true });
    win.addEventListener("unload", () => views.delete(view), { once: true });
    win.document.getElementById("appMenu-popup").addEventListener(
      "popuphidden", () => views.delete(view), { once: true }
    );
    this.render(view);
  },

  async render(view) {
    const doc = views.get(view).document;
    const win = doc.defaultView;
    let body = view.querySelector("#appmenu-socks-body");
    let message = doc.createXULElement("description");
    message.setAttribute("role", "status");
    message.style.cssText = "max-width: 19em; margin: 8px 16px; overflow-wrap:anywhere;";
    message.textContent = saved ? saved.name + " · " + state : state;
    body.replaceChildren(message);
    function button(id, label, action, checked) {
      let item = doc.createXULElement("toolbarbutton");
      item.className = "subviewbutton";
      item.id = id;
      item.setAttribute("label", label);
      if (checked) {
        item.setAttribute("checked", "true");
      }
      item.addEventListener("command", action);
      body.append(item);
    }
    button("socks-off", "Off — use Firefox settings", () => this.off(), !saved);
    let rows = [];
    try {
      rows = await this.list();
    } catch (error) {
      message.textContent = error.message;
    }
    if (!views.has(view) || win.closed || body.firstChild !== message) {
      return;
    }
    for (let row of rows) {
      let active = this.id === row.id;
      let connected = active && state === "Connected";
      let label = active && !connected ? "Retry · " + row.name : row.name;
      button("socks-" + row.id, label, () => {
        if (!connected) {
          this.connect(row, win);
        }
      }, connected);
    }
    body.append(doc.createXULElement("toolbarseparator"));
    button("socks-edit", "Edit…", () => win.openDialog(
      "chrome://browser/content/socksProxy.xhtml", "cambrian-socks",
      "chrome,resizable,width=690,height=540"
    ));
  },
};

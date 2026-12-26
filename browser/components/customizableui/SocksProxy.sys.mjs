/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

import { Subprocess } from "resource://gre/modules/Subprocess.sys.mjs";

import { PrivateBrowsingUtils } from "resource://gre/modules/PrivateBrowsingUtils.sys.mjs";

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

async function launch(data, options) {
  let root = Services.dirsvc.get("GreD", Ci.nsIFile).parent;
  root.append("directory");
  root.append(options ? "picker.py" : "tunnel.py");
  if (!root.exists()) {
    throw new Error("Install the complete CambrianFirefox package.");
  }
  let proc = await Subprocess.call({
    command: "/usr/bin/python3",
    arguments: ["-B", root.path, ...(options || [])],
  });
  if (data) {
    await proc.stdin.write(JSON.stringify(data) + "\n");
  }
  let buffer = "";
  async function read() {
    while (!buffer.includes("\n")) {
      let chunk = await proc.stdout.readString();
      if (!chunk) {
        throw new Error(options ? "Directory helper stopped. Check the package, Python and Directory settings, then reopen." :
          "SSH stopped. Check the connection and retry.");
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
    return await read();
  } finally {
    await proc.wait();
  }
}

const once = new Map();
const rejected = new Set();

function realm(id, role) {
  return "SSH " + role + " · " + id;
}

function identity(id, hop) {
  let host = hop.host.toLowerCase();
  if (host.includes(":") && !host.startsWith("[")) {
    host = "[" + host + "]";
  }
  return {
    origin: "cambrian-ssh://" + host + ":" + hop.port,
    httpRealm: realm(id, hop.role),
    username: hop.user,
  };
}

async function lookup(key) {
  let { origin, httpRealm, username } = key;
  let logins = await Services.logins.searchLoginsAsync({ origin, httpRealm });
  return logins.find(login => login.origin === origin && login.httpRealm === httpRealm &&
    login.username === username && login.formActionOrigin === null);
}

function canSave(key) {
  return Services.logins.getLoginSavingEnabled(key.origin);
}

async function storePassword(key, password) {
  if (!canSave(key)) {
    throw new Error("Password saving is disabled. Use a one-time password.");
  }
  let existing = await lookup(key);
  if (existing) {
    let replacement = existing.clone();
    replacement.password = password;
    await Services.logins.modifyLoginAsync(existing, replacement);
  } else {
    let login = Cc["@mozilla.org/login-manager/loginInfo;1"].createInstance(Ci.nsILoginInfo);
    login.init(key.origin, null, key.httpRealm, key.username, password, "", "");
    await Services.logins.addLoginAsync(login);
  }
  rejected.delete(JSON.stringify(key));
}

async function forget(id) {
  once.delete(id);
  for (let role of ["endpoint", "relay"]) {
    let httpRealm = realm(id, role);
    let logins = await Services.logins.searchLoginsAsync({ httpRealm });
    for (let login of logins) {
      if (login.origin.startsWith("cambrian-ssh://") && login.httpRealm === httpRealm) {
        await Services.logins.removeLoginAsync(login);
      }
    }
  }
}

async function updatePasswords(rows, previous, edits) {
  for (let old of previous) {
    let row = rows.find(item => item.id === old.id);
    if (!row || ["host", "user", "port"].some(k => old[k] !== row[k]) ||
        edits.get(old.id)?.forget) {
      await forget(old.id);
    }
  }
  for (let row of rows) {
    let edit = edits.get(row.id);
    if (!edit?.password) {
      continue;
    }
    let { endpoint } = await request({ action: "describe", row });
    let key = identity(row.id, endpoint);
    once.delete(row.id);
    if (edit.remember) {
      await storePassword(key, edit.password);
    } else {
      once.set(row.id, { key: JSON.stringify(key), password: edit.password });
    }
  }
}

// The bundled client asks only after OpenSSH has verified this hop's host key.
async function authenticate(channel, win, options = {}) {
  let pending = [];
  let last;
  let expectingReply = false;
  let privateWindow = win?.docShell && PrivateBrowsingUtils.isWindowPrivate(win);
  try {
    while (true) {
      let response = await channel.read();
      if (!response.prompt) {
        for (let [key, password] of pending) {
          await storePassword(key, password);
        }
        return response;
      }
      expectingReply = true;
      let { prompt: hop, id } = response;
      let key = identity(id, hop);
      last = JSON.stringify(key);
      let oneTime = once.get(id);
      let password;
      if (hop.role === "endpoint" && options.password) {
        password = options.password;
      } else if (!privateWindow && oneTime?.key === last && !options.test) {
        password = oneTime.password;
        once.delete(id);
      } else if (!privateWindow && !rejected.has(last) && !options.forget) {
        password = (await lookup(key))?.password;
      }
      if (!password) {
        let value = {};
        let remember = { value: false };
        let offer = !options.test && !privateWindow && canSave(key);
        if (!Services.prompt.promptPassword(win, "SSH " + hop.role,
          "Password for " + hop.role + " " + hop.user + "@" + hop.host + ":" + hop.port,
          value, offer ? "Save in Firefox Passwords on this computer" : null, remember) ||
          !value.value) {
          throw new Error("SSH password cancelled.");
        }
        password = value.value;
        if (offer && remember.value) {
          pending.push([key, password]);
        }
      }
      await channel.proc.stdin.write(JSON.stringify({ password }) + "\n");
      expectingReply = false;
    }
  } catch (error) {
    if (options.directory && expectingReply) {
      // Finish the outstanding request before reusing the picker channel.
      await channel.proc.stdin.write('{"password":null}\n');
      await channel.read().catch(() => {});
    }
    if (last && error.message.includes("authentication failed")) {
      rejected.add(last);
    }
    throw error;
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
let picker;
function closePicker() {
  if (picker && !picker.closed) {
    picker.close();
  }
}
Services.obs.addObserver(closePicker, "browser-lastwindow-close-granted");
Services.obs.addObserver(closePicker, "quit-application-granted");

export const SocksProxy = {
  openDirectory(win) {
    if (prefs.getBoolPref("cambrian.directory.managed", false) ||
        prefs.getBoolPref("cambrian.directory.picker", false) ||
        PrivateBrowsingUtils.isWindowPrivate(win)) {
      return;
    }
    picker = Services.wm.getMostRecentWindow("cambrian:labDirectory") || picker;
    if (picker && !picker.closed) {
      picker.focus();
      return;
    }
    picker = win.openDialog("chrome://browser/content/labDirectory.xhtml",
      "cambrian-lab-directory", "chrome,resizable,width=740,height=620");
  },

  async directorySession(win) {
    let options = ["--stdio"];
    for (let [name, flag] of [["origin", "--directory-origin"], ["ca", "--lab-ca"],
                               ["socks5", "--socks5"]]) {
      let value = prefs.getStringPref("cambrian.directory." + name, "");
      if (value) {
        options.push(flag, value);
      }
    }
    let channel = await launch(null, options);
    let close = () => channel.proc.stdin.close().catch(() => {});
    if (win.closed) {
      close();
      throw new Error("Picker closed.");
    }
    win.addEventListener("unload", close, { once: true });
    return async data => {
      await channel.proc.stdin.write(JSON.stringify(data) + "\n");
      return authenticate(channel, win, { directory: true });
    };
  },

  get status() {
    return state;
  },

  get id() {
    return saved?.id;
  },

  list() {
    return request({ action: "list" }).then(result => result.rows);
  },

  async test(row, win, options, target, signal) {
    let channel = await launch({ action: "test", row, target });
    let cancel = () => channel.proc.stdin.close().catch(() => {});
    if (signal.aborted) {
      cancel();
      return;
    }
    signal.addEventListener("abort", cancel, { once: true });
    try {
      let result = await authenticate(channel, win, { ...options, test: true });
      if (!result.tested) {
        throw new Error("SSH test did not finish.");
      }
    } finally {
      signal.removeEventListener("abort", cancel);
      cancel();
      await channel.proc.wait();
    }
  },

  async save(win, rows, previous, edits = new Map()) {
    if (win?.opener?.docShell && PrivateBrowsingUtils.isWindowPrivate(win.opener)) {
      throw new Error("Use a normal window to edit saved connections.");
    }
    let edited = saved && !rows.some(row =>
      row.id === saved.id && JSON.stringify(row) ===
        JSON.stringify(previous.find(item => item.id === row.id))
    );
    if (edited && !win.confirm("Disconnect and restore Firefox settings to change the selected connection?")) {
      return false;
    }
    await request({ action: "save", rows, previous });
    try {
      await updatePasswords(rows, previous, edits);
    } catch (error) {
      await request({ action: "save", rows: previous, previous: rows });
      throw error;
    }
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
      let channel = await launch({ action: "connect", row });
      let { proc, read } = channel;
      if (serial !== ticket) {
        await proc.stdin.close();
        return;
      }
      current = proc;
      let response = await authenticate(channel, win);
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
    if (PrivateBrowsingUtils.isWindowPrivate(win)) {
      return;
    }
    body.append(doc.createXULElement("toolbarseparator"));
    button("socks-edit", "Edit…", () => win.openDialog(
      "chrome://browser/content/socksProxy.xhtml", "cambrian-socks",
      "chrome,resizable,width=750,height=745"
    ));
  },
};

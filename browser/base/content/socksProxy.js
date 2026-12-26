/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

"use strict";

const { SocksProxy } = ChromeUtils.importESModule(
  "moz-src:///browser/components/customizableui/SocksProxy.sys.mjs"
);
const el = id => document.getElementById(id);
const list = el("connections");
const inputs = ["name", "host", "user", "port", "identity"].map(el);
const edits = new Map();
let testing;

function draft() {
  let id = rows[list.selectedIndex].id;
  if (!edits.has(id)) {
    edits.set(id, {});
  }
  return edits.get(id);
}

function status(text, success = false) {
  el("message").textContent = text;
  el("message").toggleAttribute("data-success", success);
}

for (let field of ["password", "remember", "forget", "target"]) {
  let input = el(field);
  input.oninput = () => {
    draft()[field] = input.type === "checkbox" ? input.checked : input.value;
    status("");
  };
}

el("test").onclick = async () => {
  if (testing) {
    testing.abort();
    return;
  }
  testing = new AbortController();
  let target = el("target").value.trim();
  for (let id of ["connections", "add", "remove", "save", "fields"]) {
    el(id).disabled = true;
  }
  el("test").textContent = "Stop test";
  status("Testing SSH and SOCKS5…", true);
  try {
    await SocksProxy.test(rows[list.selectedIndex], window, draft(), target, testing.signal);
    status(target ? "SSH and SOCKS5 connected to " + target :
      "SSH and SOCKS5 handshake passed. No destination tested.", true);
  } catch (error) {
    status(error.message);
  } finally {
    if (testing.signal.aborted) {
      status("Test cancelled.");
    }
    testing = null;
    el("test").textContent = "Test";
    for (let id of ["connections", "add", "remove", "save", "fields"]) {
      el(id).disabled = false;
    }
  }
};

window.addEventListener("unload", () => {
  testing?.abort();
  edits.clear();
});
let rows;
let previous;

function select(index) {
  list.replaceChildren();
  for (let row of rows) {
    list.add(new Option(row.name || "New connection", row.id));
  }
  list.selectedIndex = index;
  el("test").disabled = el("fields").disabled = el("remove").disabled = index < 0;
  let edit = edits.get(rows[index]?.id);
  el("password").value = edit?.password || "";
  el("target").value = edit?.target || "";
  el("remember").checked = !!edit?.remember;
  el("forget").checked = !!edit?.forget;
  status("");
  for (let input of inputs) {
    input.value = rows[index]?.[input.id] ?? "";
  }
}

for (let input of inputs) {
  input.addEventListener("input", () => {
    let index = list.selectedIndex;
    status("");
    if (["host", "user", "port"].includes(input.id) && draft().password) {
      el("password").value = draft().password = "";
      status("Re-enter the password for the changed endpoint.");
    }
    rows[index][input.id] = input.value.trim();
    list.options[index].text = rows[index].name || "New connection";
  });
}

list.onchange = () => select(list.selectedIndex);
el("cancel").onclick = () => window.close();
window.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    window.close();
  }
});

el("add").disabled = el("remove").disabled = true;
el("add").onclick = () => {
  let id = Services.uuid.generateUUID().toString().slice(1, -1);
  rows.push({ id, name: "", host: "", user: "", port: "", identity: "" });
  select(rows.length - 1);
  el("name").focus();
};
el("remove").onclick = () => {
  let index = list.selectedIndex;
  rows.splice(index, 1);
  select(Math.min(index, rows.length - 1));
};
el("save").onclick = async () => {
  el("save").disabled = true;
  try {
    if (await SocksProxy.save(window, rows, previous, edits)) {
      window.close();
    }
  } catch (error) {
    el("message").textContent = error.message;
  } finally {
    el("save").disabled = false;
  }
};

SocksProxy.list().then(
  data => {
    previous = data;
    rows = structuredClone(data);
    select(rows.length ? 0 : -1);
    el("save").disabled = el("add").disabled = false;
  },
  error => {
    el("message").textContent = error.message;
  }
);

/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

"use strict";

const { SocksProxy } = ChromeUtils.importESModule(
  "moz-src:///browser/components/customizableui/SocksProxy.sys.mjs"
);
const el = id => document.getElementById(id);
const list = el("connections");
const inputs = document.querySelectorAll("input");
let rows;
let previous;

function select(index) {
  list.replaceChildren();
  for (let row of rows) {
    list.add(new Option(row.name || "New connection", row.id));
  }
  list.selectedIndex = index;
  el("fields").disabled = el("remove").disabled = index < 0;
  for (let input of inputs) {
    input.value = rows[index]?.[input.id] ?? "";
  }
}

for (let input of inputs) {
  input.addEventListener("input", () => {
    let index = list.selectedIndex;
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
    if (await SocksProxy.save(window, rows, previous)) {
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

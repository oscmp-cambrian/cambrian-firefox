/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

"use strict";

const pref = "network.host_overrides";
const read = () => Services.prefs.getStringPref(pref, "");
const saved = read();
const byId = id => document.getElementById(id);
const rows = byId("rows");
const statusMessage = byId("status");
const clearDialog = byId("clear");

function addRow(entry = "") {
  const row = byId("entry").content.firstElementChild.cloneNode(true);
  const host = row.querySelector(".host");
  const address = row.querySelector(".address");
  const insecure = row.querySelector("[type=checkbox]");
  const warning = row.querySelector(".warning");
  const separator = entry.indexOf("=");
  host.value = separator < 0 ? entry : entry.slice(0, separator);
  const value = separator < 0 ? "" : entry.slice(separator + 1);
  insecure.checked = value.endsWith("|insecure");
  address.value = insecure.checked
    ? value.slice(0, -"|insecure".length)
    : value;
  warning.hidden = !insecure.checked;

  row.addEventListener("input", event => {
    if (event.target !== insecure) {
      insecure.checked = false;
    }
    warning.hidden = !insecure.checked;
    validate();
  });
  row.querySelector(".remove").addEventListener("click", () => {
    if (rows.childElementCount === 1) {
      clearDialog.showModal();
      return;
    }
    const next = row.nextElementSibling || row.previousElementSibling;
    row.remove();
    validate();
    next.querySelector(".host").focus();
  });
  rows.append(row);
  return host;
}

function validate() {
  const entries = new Map();
  let invalid = false;
  statusMessage.textContent = "";
  byId("empty").hidden = !!rows.childElementCount;
  byId("reset").disabled = !rows.childElementCount;
  for (const [index, row] of Array.from(rows.children).entries()) {
    const number = index + 1;
    const host = row.querySelector(".host");
    const address = row.querySelector(".address");
    const insecure = row.querySelector("[type=checkbox]").checked;
    const error = row.querySelector(".error");
    row.querySelector("legend").textContent = "Mapping " + number;
    error.id = "error-" + number;
    error.textContent = "";
    const entry =
      host.value + "=" + address.value + (insecure ? "|insecure" : "");
    let normalized;
    if (!entry.includes(",") && !address.value.includes("|")) {
      try {
        normalized = Services.dns.normalizeHostOverrides(entry);
      } catch (e) {
        if (e.result !== Cr.NS_ERROR_INVALID_ARG) {
          throw e;
        }
      }
    }
    if (!normalized) {
      error.textContent =
        "Enter an exact ASCII hostname and a dotted IPv4 address without leading zeros.";
    } else {
      const key = normalized.split("=")[0];
      if (entries.has(key)) {
        error.textContent =
          "Duplicate hostname. See mapping " + entries.get(key).number + ".";
      } else {
        entries.set(key, { number, entry: normalized });
      }
    }
    for (const input of [host, address]) {
      input.setAttribute("aria-describedby", error.id);
      input.setAttribute("aria-invalid", String(!!error.textContent));
    }
    invalid ||= !!error.textContent;
  }
  if (Services.prefs.getBoolPref("cambrian.directory.managed", false)) {
    statusMessage.textContent = "The Lab Directory manages these mappings.";
  } else if (Services.prefs.prefIsLocked(pref)) {
    statusMessage.textContent = "This profile’s host overrides are locked.";
  } else if (read() !== saved) {
    statusMessage.textContent =
      "Mappings changed elsewhere. Cancel and reopen to see the new list.";
  } else if (invalid) {
    statusMessage.textContent = "Fix the marked mappings before applying.";
  }
  byId("apply").disabled = !!statusMessage.textContent;
  if (byId("apply").disabled) {
    return null;
  }
  return Services.dns.normalizeHostOverrides(
    Array.from(entries.values(), item => item.entry).join(",")
  );
}

byId("add").addEventListener("click", () => {
  const host = addRow();
  validate();
  host.focus();
});
byId("reset").addEventListener("click", () => clearDialog.showModal());
byId("keep").addEventListener("click", () => clearDialog.close());
byId("removeAll").addEventListener("click", () => {
  clearDialog.close();
  rows.replaceChildren();
  validate();
  byId("add").focus();
});
byId("cancel").addEventListener("click", () => window.close());
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !clearDialog.open) {
    window.close();
  }
});
byId("apply").addEventListener("click", () => {
  const draft = validate();
  if (draft === null) {
    return;
  }
  try {
    if (draft !== initial) {
      Services.prefs.setStringPref(pref, draft);
    }
    window.close();
  } catch {
    statusMessage.textContent =
      "Could not save the list. Check this profile’s settings.";
  }
});

let initial = saved;
try {
  initial = Services.dns.normalizeHostOverrides(saved);
} catch {
  // Preserve malformed rows for repair. Never write during initialization.
}
if (initial) {
  for (const entry of initial.split(",")) {
    addRow(entry);
  }
}
validate();
window.addEventListener(
  "load",
  () => {
    (rows.querySelector(".host") || byId("add")).focus();
  },
  { once: true }
);

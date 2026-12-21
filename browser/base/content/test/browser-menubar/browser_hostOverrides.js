/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

"use strict";

const PREF = "network.host_overrides";
const initial = "Shop.Example.=192.0.2.10|insecure,other.example=192.0.2.20";

async function openManager() {
  const opened = BrowserTestUtils.domWindowOpenedAndLoaded(
    null,
    win =>
      win.document.documentURI ===
      "chrome://browser/content/hostOverrides.xhtml"
  );
  document.getElementById("menu_hostOverrides").doCommand();
  const win = await opened;
  registerCleanupFunction(() => {
    if (!win.closed) {
      win.close();
    }
  });
  return selector => win.document.querySelector(selector);
}

function editField(input, value) {
  input.value = value;
  input.dispatchEvent(
    new input.documentGlobal.Event("input", { bubbles: true })
  );
}

add_task(async function test_manager() {
  await SpecialPowers.pushPrefEnv({ set: [[PREF, initial]] });
  let get = await openManager();
  ok(!get(".warning").hidden, "Existing exception is visible");
  editField(get(".address"), "192.0.2.11");
  ok(!get("[type=checkbox]").checked, "Changing the peer resets permission");
  get("#add").click();
  const last = "fieldset:last-child ";
  const host = get(last + ".host");
  const address = get(last + ".address");
  ok(!get(last + "[type=checkbox]").checked, "Secure by default");
  editField(host, "SHOP.example.");
  editField(address, "192.0.2.30");
  ok(
    get(last + ".error").textContent.includes("Duplicate"),
    "Canonical duplicate"
  );
  ok(get("#apply").disabled, "Cannot save duplicate");
  editField(host, "another.example");
  for (const bad of [
    "192.0.2.03",
    "192.0.2.30|insecure",
    "192.0.2.1,x.test=192.0.2.2",
  ]) {
    editField(address, bad);
    ok(get("#apply").disabled, "Invalid field " + bad);
    Assert.equal(Services.prefs.getStringPref(PREF), initial);
  }
  get("#cancel").click();
  Assert.equal(Services.prefs.getStringPref(PREF), initial);

  get = await openManager();
  get(".remove").click();
  get(".remove").click();
  ok(get("#clear").open, "Last removal needs confirmation");
  get("#keep").click();
  Assert.equal(get(".host").value, "other.example");
  get("#reset").click();
  get("#removeAll").click();
  Assert.equal(Services.prefs.getStringPref(PREF), initial, "Reset is staged");
  get("#apply").click();
  Assert.equal(Services.dns.getHostOverride("other.example"), "");

  get = await openManager();
  get("#add").click();
  editField(get(".host"), "shop.example");
  editField(get(".address"), "192.0.2.12");
  const checkbox = get("[type=checkbox]");
  checkbox.focus();
  Assert.equal(checkbox.ownerDocument.activeElement, checkbox);
  EventUtils.synthesizeKey(" ", {}, checkbox.documentGlobal);
  ok(!get(".warning").hidden, "New exception is visible");
  get("#apply").click();
  Assert.equal(
    Services.dns.getHostOverride("SHOP.example."),
    "192.0.2.12|insecure"
  );

  get = await openManager();
  Services.prefs.setStringPref(PREF, initial);
  get("#apply").click();
  ok(get("#status").textContent.includes("elsewhere"), "Reject stale draft");
  Assert.equal(Services.prefs.getStringPref(PREF), initial);
  get("#cancel").click();
  await SpecialPowers.popPrefEnv();
});

add_task(async function test_repair_and_locks() {
  const malformed = "shop.example=192.0.2.10|insecure,other.example=invalid";
  await SpecialPowers.pushPrefEnv({ set: [[PREF, malformed]] });
  let get = await openManager();
  ok(get("#apply").disabled, "Malformed stored input requires repair");
  Assert.equal(Services.prefs.getStringPref(PREF), malformed);
  editField(get("fieldset:last-child .address"), "192.0.2.20");
  get("#apply").click();
  Assert.equal(
    Services.dns.getHostOverride("shop.example"),
    "192.0.2.10|insecure",
    "Repair preserves another host’s existing permission"
  );
  Assert.equal(Services.dns.getHostOverride("other.example"), "192.0.2.20");

  const repaired = Services.prefs.getStringPref(PREF);
  get = await openManager();
  editField(get(".address"), "192.0.2.11");
  Services.prefs.lockPref(PREF);
  try {
    get("#apply").click();
    ok(get("#apply").disabled, "Recheck lock before writing");
    ok(get("#status").textContent.includes("locked"), "Explain policy lock");
  } finally {
    Services.prefs.unlockPref(PREF);
    get("#cancel").click();
  }
  Assert.equal(Services.prefs.getStringPref(PREF), repaired);
  await SpecialPowers.popPrefEnv();
});

add_task(async function test_directory_managed_profile() {
  await SpecialPowers.pushPrefEnv({
    set: [
      [PREF, initial],
      ["cambrian.directory.managed", true],
    ],
  });
  const get = await openManager();
  editField(get(".address"), "192.0.2.11");
  ok(get("#apply").disabled, "Directory routes are read-only");
  ok(get("#status").textContent.includes("Directory"), "Explain ownership");
  get("#cancel").click();
  Assert.equal(Services.prefs.getStringPref(PREF), initial);
  await SpecialPowers.popPrefEnv();
});

add_task(async function test_selected_tab_mapping() {
  await SpecialPowers.pushPrefEnv({ set: [[PREF, ""]] });
  const label = document.getElementById("host-override-indicator");
  await BrowserTestUtils.withNewTab("https://example.com/", async browser => {
    const uri = browser.currentURI.spec;
    Services.prefs.setStringPref(PREF, "example.com=192.0.2.10|insecure");
    ok(!label.hidden && label.hasAttribute("insecure"), "Selected tab warns");
    ok(label.tooltipText.includes("Cached"), "Cache caveat");
    await BrowserTestUtils.withNewTab("about:blank", () => {
      ok(label.hidden, "Unrelated tab has no warning");
    });
    ok(!label.hidden, "Restored on tab switch");
    Services.prefs.setStringPref(PREF, "example.com=192.0.2.11");
    is(browser.currentURI.spec, uri, "No implicit navigation");
    ok(label.value.includes("192.0.2.11"), "Configured address changed");
    ok(!label.hasAttribute("insecure"), "Warning cleared");
    BrowserTestUtils.startLoadingURIString(browser, "about:blank");
    await BrowserTestUtils.browserLoaded(browser, false, "about:blank");
    ok(label.hidden, "Navigation clears status");
  });
  await SpecialPowers.popPrefEnv();
});

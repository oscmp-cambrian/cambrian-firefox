"use strict";
let exchange;
if (location.protocol === "chrome:") {
  const { SocksProxy } = globalThis.ChromeUtils.importESModule(
    "moz-src:///browser/components/customizableui/SocksProxy.sys.mjs",
  );
  const session = SocksProxy.directorySession(window);
  exchange = async (data) => (await session)(data);
} else {
  const key = location.hash.slice(1) || sessionStorage.getItem("picker");
  if (key) sessionStorage.setItem("picker", key);
  history.replaceState(null, "", "/");
  exchange = async (data) => {
    const response = await fetch("/session", {
      method: "POST",
      cache: "no-store",
      redirect: "error",
      headers: { Authorization: key, "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (response.status === 403)
      throw Error("Reopen the picker from the launcher to reconnect.");
    const result = await response.json();
    if (result.error) throw Error(result.error);
    if (result.prompt) {
      const hop = result.prompt;
      el("question").textContent =
        "Password for " +
        hop.role +
        " " +
        hop.user +
        "@" +
        hop.host +
        ":" +
        hop.port;
      const dialog = el("challenge");
      dialog.returnValue = "";
      dialog.showModal();
      await new Promise((resolve) => {
        dialog.addEventListener("close", resolve, { once: true });
      });
      const password =
        dialog.returnValue === "connect" ? el("password").value : null;
      el("password").value = "";
      return exchange({
        action: "password",
        challenge: result.challenge,
        password,
      });
    }
    return result;
  };
}
const el = (id) => document.getElementById(id);
let labs = [];
let selected = "";
let pending = false;

function showApplications() {
  const lab = labs.find((item) => item.id === selected);
  const list = el("apps");
  list.replaceChildren();
  if (!lab) {
    el("summary").textContent = labs.length
      ? "Choose a lab."
      : "No labs registered.";
    return;
  }
  const names = Object.entries(lab.apps);
  if (lab.status !== "current" || !names.length) {
    el("summary").textContent = {
      stale: "This lab’s inventory is stale. Waiting for its next sync.",
      awaiting: "This lab has not published an inventory yet.",
      current: "This lab has no applications.",
    }[lab.status];
    return;
  }
  el("summary").textContent = lab.address;
  for (const [host, name] of names) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = name + " · " + host;
    button.onclick = () => run("open", { lab: lab.id, host });
    const li = document.createElement("li");
    li.append(button);
    list.append(li);
  }
}

function renderInventory(action, result) {
  const panel = el("inventory");
  el("endpoint").textContent = result.origin + " · SOCKS5 " + result.proxy;
  const proxies = el("proxies");
  proxies.replaceChildren(new Option("External · " + result.external, ""));
  for (const item of result.choices) {
    proxies.add(new Option(item.name, item.id));
  }
  proxies.value = result.selected;
  if (proxies.selectedIndex < 0) {
    proxies.add(new Option("Unavailable", result.selected, true, true));
  }
  labs = result.labs;
  panel.hidden = !result.connected;
  el("login").hidden = result.connected;
  if (!labs.some((lab) => lab.id === selected)) selected = "";
  const select = el("labs");
  select.replaceChildren(new Option("Choose a lab", ""));
  for (const lab of labs) {
    select.add(
      new Option(
        lab.name + " · " + (lab.address || "awaiting sync") + " · " + lab.id,
        lab.id,
      ),
    );
  }
  select.value = selected;
  if (result.message || action !== "status") {
    el("message").textContent =
      result.message ||
      (action === "open" ? "Opened in an isolated Firefox window." : "");
  }
  showApplications();
}

function setPending(value) {
  pending = value;
  el("inventory").inert = value;
  el("login").inert = value;
}

async function run(action, fields = {}) {
  if (pending) return;
  setPending(true);
  try {
    const result = await exchange({ action, ...fields });
    renderInventory(action, result);
  } catch (error) {
    el("message").textContent = error.message;
  } finally {
    setPending(false);
  }
}

el("login").onsubmit = (event) => {
  event.preventDefault();
  const token = el("token").value.trim();
  el("token").value = "";
  run("connect", { token });
};
el("proxies").onchange = (event) => run("proxy", { id: event.target.value });
el("labs").onchange = (event) => {
  selected = event.target.value;
  run("select");
};
el("refresh").onclick = () => run("refresh");
el("disconnect").onclick = () => run("disconnect");
setInterval(() => run("status"), 15000);
run("status");

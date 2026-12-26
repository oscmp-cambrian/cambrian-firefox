/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

import { PrivateBrowsingUtils } from "resource://gre/modules/PrivateBrowsingUtils.sys.mjs";

const PREF = "cambrian.mutedSites";
const privateRules = new Map();
Services.obs.addObserver(() => privateRules.clear(), "last-pb-context-exited");

function load() {
  try {
    return new Map(JSON.parse(Services.prefs.getStringPref(PREF, "[]")));
  } catch {
    return new Map();
  }
}

const normalRules = load();

function rulesFor(tab) {
  return PrivateBrowsingUtils.isWindowPrivate(tab.ownerDocument.defaultView)
    ? privateRules
    : normalRules;
}

function hostname(uri) {
  return uri?.schemeIs("http") || uri?.schemeIs("https")
    ? uri.asciiHost.toLowerCase().replace(/\.$/, "")
    : "";
}

export const SiteMute = {
  toggle(tab, host = hostname(tab.linkedBrowser.currentURI)) {
    if (!host) {
      return;
    }
    let rules = rulesFor(tab);
    if (!rules.delete(host)) {
      // Never revive an old descendant when the same host is muted again.
      rules.set(host, Services.uuid.generateUUID().toString());
    }
    if (rules === normalRules) {
      Services.prefs.setStringPref(PREF, JSON.stringify([...rules]));
    }
    for (let win of Services.wm.getEnumerator("navigator:browser")) {
      for (let other of win.gBrowser?.tabs ?? []) {
        if (other.linkedBrowser && !other.closing && rulesFor(other) === rules) {
          this.sync(other);
        }
      }
    }
  },

  capture(browser) {
    let tab = browser?.ownerDocument?.defaultView?.gBrowser?.getTabForBrowser(browser);
    if (!tab || (!tab.manualMuted && !tab.siteMuteReasons?.length)) {
      return null;
    }
    return {
      private: rulesFor(tab) === privateRules,
      manual: tab.manualMuted,
      parents: tab.siteMuteReasons,
    };
  },

  created(tab, uri, info, opener, inherited) {
    let source = inherited || this.capture(info?.parent?.top?.embedderElement ?? opener);
    if (source && source.private === (rulesFor(tab) === privateRules)) {
      // Each child owns its manual mute. A site exception belongs only to its tab.
      tab.siteMuteParents = source.parents;
      this.sync(tab, uri, false, source.manual);
    } else {
      this.sync(tab, uri);
    }
  },

  sync(tab, uri = tab.linkedBrowser.currentURI, starting = false, choice) {
    let rules = rulesFor(tab);
    if (choice === undefined && !rules.size && !tab.siteMuteReasons?.length && !tab.siteMuteParents) {
      return;
    }
    let host = hostname(uri);
    if (starting && !rules.has(host)) {
      return;
    }
    let reasons = new Map();
    for (let pair of tab.siteMuteParents ?? []) {
      if (Array.isArray(pair) && pair[1] && rules.get(pair[0]) === pair[1]) {
        reasons.set(pair[0], pair[1]);
      }
    }
    tab.siteMuteParents = reasons.size ? [...reasons] : null;
    if (rules.has(host)) {
      reasons.set(host, rules.get(host));
    }
    let manual = choice ?? tab.manualMuted;
    let except = tab.siteMuteExcept?.filter(id => [...reasons.values()].includes(id));
    tab.siteMuteExcept = except?.length ? except : null;
    tab.siteMuteReasons = [...reasons];
    tab.manualMuteChoice = manual;
    let muted = manual || reasons.size > (except?.length || 0);
    if (tab.muted !== muted || (tab.linkedPanel && tab.linkedBrowser.audioMuted !== muted)) {
      tab.toggleAttribute("muted", muted);
      if (tab.linkedPanel) {
        let controller = tab.linkedBrowser.browsingContext?.mediaController;
        if (muted) {
          controller?.mute();
        } else {
          controller?.unmute();
        }
      }
      tab.ownerDocument.defaultView.gBrowser?._tabAttrModified(tab, ["muted"]);
    }
  },

  describe(tab) {
    let host = hostname(tab.linkedBrowser.currentURI);
    let reasons = tab.siteMuteReasons.map(([name]) =>
      name === host ? "site " + name : "opened by " + name
    );
    if (tab.manualMuted) {
      reasons.unshift("tab");
    }
    return (tab.muted ? "Muted · " : "Unmuted in this tab · ") + reasons.join(", ");
  },

  updateMenu(tab) {
    let doc = tab.ownerDocument;
    let host = hostname(tab.linkedBrowser.currentURI);
    let item = doc.getElementById("context_toggleMuteSite");
    item.hidden = !host;
    item.label = (rulesFor(tab).has(host) ? "Unmute Site" : "Mute Site") +
      " (" + host + ")";
    let sources = doc.getElementById("context_unmuteInherited");
    let popup = sources.firstElementChild;
    popup.replaceChildren();
    for (let [name] of tab.siteMuteParents ?? []) {
      if (name !== host) {
        let release = doc.createXULElement("menuitem");
        release.label = "Unmute Site (" + name + ")";
        release.addEventListener("command", () => this.toggle(tab, name));
        popup.append(release);
      }
    }
    sources.hidden = !popup.childElementCount;
  },
};

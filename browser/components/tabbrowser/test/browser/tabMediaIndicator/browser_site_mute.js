/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

"use strict";

add_task(async function site_audio_and_openers() {
  await SpecialPowers.pushPrefEnv({
    set: [
      ["media.useAudioChannelService.testing", true],
      ["media.autoplay.default", 0],
    ],
  });
  let page = GetTestWebBasedURL("file_mediaPlayback2.html");
  let cross = GetTestWebBasedURL("file_mediaPlayback2.html", true);
  let tabs = [];
  async function open(url, parent) {
    let tab = gBrowser.addTrustedTab(url, {
      openerBrowser: parent?.linkedBrowser,
    });
    tabs.push(tab);
    gBrowser.selectedTab = tab;
    await BrowserTestUtils.browserLoaded(tab.linkedBrowser, false, url);
    return tab;
  }
  async function playing(tab, muted) {
    await SpecialPowers.spawn(tab.linkedBrowser, [muted], async expected => {
      let audio = content.document.getElementById("v");
      await ContentTaskUtils.waitForCondition(
        () => audio.currentTime > 0 && audio.computedMuted === expected,
        "Playing HTML audio has the expected output mute"
      );
      is(audio.volume, 1, "Element volume stays intact");
      ok(!audio.muted, "Page mute is unchanged");
    });
    is(tab.linkedBrowser.audioMuted, muted, "Controller follows rule");
    is(tab.muted, muted, "Tab indicator matches controller");
  }
  registerCleanupFunction(() => {
    for (let tab of tabs) {
      if (tab.isConnected) {
        BrowserTestUtils.removeTab(tab);
      }
    }
    Services.prefs.clearUserPref("cambrian.mutedSites");
  });

  let a1 = await open(page);
  let a2 = await open(page);
  a2.toggleMuteAudio();
  let inherited = await open(cross, a2);
  await playing(inherited, true);
  let deep = await open(page, inherited);
  await playing(deep, true);
  inherited.toggleMuteAudio();
  await playing(inherited, false);
  await playing(deep, true);
  await playing(a2, true);
  let b0 = await open(cross);
  gBrowser.siteMute.toggle(a1);
  await playing(a1, true);
  await playing(a2, true);
  await playing(b0, false);
  let b1 = await open(cross, a1);
  await playing(b1, true);
  let c1 = await open(page, b1);
  BrowserTestUtils.removeTab(b1);
  await playing(c1, true);
  let web = await open(GetTestWebBasedURL("file_webAudio.html", true), c1);
  await SpecialPowers.spawn(web.linkedBrowser, [], async () => {
    await ContentTaskUtils.waitForCondition(
      () => content.document.getElementById("state").textContent === "running",
      "Web Audio runs while output is muted"
    );
  });
  ok(web.linkedBrowser.audioMuted && !web.soundPlaying, "Web Audio is silent");
  ok(gBrowser.getTabTooltip(web).includes("example.com"), "Identifies source");
  gBrowser.siteMute.toggle(a1);
  await waitForTabSoundIndicatorAppears(web);
  await playing(a1, false);
  await playing(a2, true);
  await playing(c1, false);

  gBrowser.siteMute.toggle(a1);
  a2.toggleMuteAudio();
  await playing(a2, false);
  await playing(a1, true);
  await playing(deep, true);
  let outside = await open(cross, a2);
  await playing(outside, true);
  gBrowser.siteMute.toggle(a1);
  await playing(outside, false);
  await playing(deep, true);
});

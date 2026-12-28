# Mute Site

Open a tab’s context menu with a right click or Shift+F10. Choose **Mute Site**
next to the ordinary tab action. The name shown is the normalized HTTP or HTTPS
hostname, including its subdomain. Paths and ports share a rule. A sibling name
or a different name mapped to the same IP stays independent. Other schemes have
no site action.

Existing tabs in this profile, including pinned and background tabs, and future
visits to that host become silent. The rule follows the current top-level site
until navigation away. A new tab or window opened by an affected page also
inherits every current source, even if the child navigates elsewhere, uses
noopener or opens another window. A tab opened independently at a child’s
address is unaffected. Closing or moving a tab does not cancel any rules.
The browser uses the initiating browsing context. It does not give the page
access to its opener. This controls output only. Playback, volume, microphone
access and autoplay permissions retain their existing behavior.

**Mute Tab** also passes a separate manual mute to new children. Right-click
a link and choose **Open Link in New Tab** or **Open Link in New Window**,
middle-click or follow a link that opens its own tab. These children pass
their mute on again. A new, independent tab does not copy the selected tab's
manual mute. When a parent unmutes, already muted children keep their choice.

Use **Unmute Tab** or the tab audio button once to clear the manual mute
and exempt this tab from its currently applicable site rules. It works even
when both are active. A new child inherits the active rules without the
exception. Other tabs stay as they were. Moving, reloading or restoring
the same tab preserves its exception while the rule applies. Releasing the
site rule and adding it again starts a new rule. A multi-selection changes
only the explicitly selected tabs.

Choose **Unmute Site** on the original host or **Muted by Site** on an inherited
tab to release that host everywhere in scope. Hover over the tab for remaining
sources. Releasing a site first leaves independent manual mutes intact.

Normal rules are stored locally in the profile preference `cambrian.mutedSites`.
Session restore records inherited host and rule IDs separately from manual mutes.
Re-adding a rule cannot revive stale relationships. Treat the profile as browsing
history. Private windows share an independent in-memory list until the last one
closes. Temporary Directory profiles are separate. To recover from malformed
settings reset the preference in about:config and restart. To remove the feature,
release the rules before returning to the archive tagged
`cambrian-162.0.1-ubuntu-1`, using a backup of its profile.

See the [test guide](../../tests/README.md) for content-level media tests and the
packaged popup and restart sequence.

Run `cambrian/desktop/tests/integration/site_mute_browser.py` from source
or `tests/site_mute_browser.py` after extraction. The native media tests
remain registered in Mozilla's tab browser suite.

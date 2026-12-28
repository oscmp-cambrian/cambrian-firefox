# Per-host IP overrides

CambrianFirefox 162.0.1 supports an optional profile-local preference for directing a
hostname to a fixed IPv4 address while keeping the URL hostname, HTTP `Host`,
TLS SNI, and origin unchanged:

```text
network.host_overrides = "host.example=192.0.2.10,secure.example=192.0.2.11|insecure"
```

Open **Tools → Host Overrides** (Alt shows the menu bar on Linux).
Use Tab and Shift+Tab to reach fields and buttons. Space toggles the TLS
checkbox. A new row starts with certificate verification enabled. Editing a
hostname or address clears the previous exception. An existing exception
stays visible and applies to its original endpoint until edited or removed.

**Add mapping** and **Remove** edit a draft. **Reset all** and removing the
last row require confirmation. **Apply** saves the entire valid list together.
**Cancel**, Escape or closing the window discards the draft. An invalid row,
duplicate hostname, locked preference or concurrent change prevents saving.
Reopen after a concurrent edit. If the preference was edited manually and is
malformed, ordinary DNS may be used for the entire list. Repair all marked rows
before relying on overrides. Exact mappings take precedence over DNS local
domains and forced resolution. Firefox's onion blocking still applies.

The default value is empty. Entries are comma-separated and use the exact
hostname form `hostname=IPv4`; the optional `|insecure` marker enables the
configured TLS verification bypass. Hostnames are matched
case-insensitively and with one optional trailing dot ignored. The mapping applies to
all ports for that hostname. IPv6 targets, wildcards, IP-literal hostnames,
non-ASCII host text, duplicate entries, malformed entries, and malformed
lists are rejected as a whole. Hosts absent from the list use ordinary DNS.

### SOCKS routing

With a SOCKS4 or SOCKS5 proxy selected, Firefox sends the mapped IPv4
address and original port to the proxy even when proxy DNS is enabled.
The browser retains the hostname for HTTP, SNI, verification and origin
isolation. A failed proxy does not authorize a direct retry. If using PAC,
configure only the intended proxy for mapped sites, with no DIRECT fallback.
The Directory launcher supplies its own PAC and temporary profile.
SOCKS4 reserves 0.0.0.x for SOCKS4a domain requests. Use routable addresses.

HTTPS RR/SVCB and Alt-Svc are suppressed for an overridden host, including
speculative connections. HTTP proxy, WebTransport, routed, and H3 connection
paths are rejected for overridden hosts. Existing HSTS processing remains in
force. Without `|insecure`, certificate verification is unchanged. With it,
only normally overridable certificate errors can be accepted, after existing
HSTS/static pinning guards, and only when the immutable socket snapshot,
current mapping, and actual TCP peer all match. This stores no certificate
exceptions and uses separate TLS session keys for each address and TLS mode.
The response cache is unchanged. Use Ctrl+Shift+R (or `LOAD_BYPASS_CACHE`)
when a fresh network response is required.

Changing the preference clears DNS, Alt-Svc, TLS session/token state, and HTTP
connection pools. In-flight requests using those pools may be aborted. While
any override is configured, DNS-based cross-origin HTTP/2 and HTTP/3
coalescing is disabled globally; same-origin pooling remains keyed by the
normal connection identity plus the exact override address/mode.

The `|insecure` marker enables the configured TLS verification bypass for that
host and is shown as a bold `TLS bypass configured: hostname → IPv4` indicator beside the
identity control. Its tooltip says that TLS verification bypass is configured;
HSTS processing can still reject the connection. The indicator follows the
selected top-level tab and updates when the preference changes. It is status
only and provides no management controls.

The indicator describes the current configuration. A previously loaded or
cached response can still be displayed after an edit; reload to exercise the
new destination. Closing existing connections is asynchronous across processes,
so in-flight requests may be interrupted rather than instantly migrated.
Pinned-certificate mode remains unsupported.

With a [named SSH connection](ssh-proxy.md), the manual proxy temporarily
uses SOCKS5 with remote DNS. The same SOCKS destination rewrite sends mapped
IPv4 addresses. The original URL still controls TLS, HTTP identity and site
mute matching. The managed Directory route additionally requires an advertised
HTTPS hostname. Verify ordinary names and mapped names at both final hosts
using the extracted SSH test.

The proxy editor’s optional destination probe runs through an isolated SSH
tunnel outside Firefox DNS handling. Use the advertised VM IP and port to
test a lab route. The [menu picker](lab-directory.md) checks that address
and still applies hostname mapping only to its temporary application profile.

The [network fixture](../../tests/README.md) and its helper servers live
under `cambrian/desktop/tests/integration/`. From the archive use
`tests/host_overrides_browser.py` with the native `app/firefox`.

The local server fixture runs as a Node CommonJS script. Its listener
promise resolves with the bound port. Recheck the direct and proxied reports
after changing the fixture, including HTTP/2 and the alternate-service trap.

# CambrianFirefox: intent and implementation map

This fork started with two goals: produce a native Ubuntu Firefox build that
can run alongside the owner's existing Firefox, and add a development feature
equivalent to `curl --resolve` inside the browser. The starting source is
Firefox 157.0, tag `FIREFOX_157_0_RELEASE`, upstream commit
`fdd757a2e09c9471cddf383e64e631e4ce178499`.

The first working host-override build is tagged
`cambrian-157.0-host-overrides-1`, at commit
`a18103a7e7d32b84f97d3afc36fe618e3e5245e6`.
The fork's master at `de55ad293f07fbe29cdbb789b2a3f5460c28ef97`
includes host overrides and the Node tooling refresh. The current stable base is
`FIREFOX_162_0_1_RELEASE` (`ce6adfe35a9021167733ceda961c17a59df8928b`).
The original milestone evidence below applies only to 157.

Before changing releases, quit the browser, retain the previous archive and
its checksum, and copy the isolated profile to a separate private location.
Try the new binary with a fresh XDG_STATE_HOME first. To roll back, use the
old archive with its untouched profile backup. Never open a newer profile
with an older binary or bypass Firefox's downgrade protection.

## Current fork and verification

The [upgrade checklist](development/upgrading.md) maps every customization to the
behavior and evidence to preserve on the next port. The [162 validation record](testing/firefox-162-validation.md) separates the port from the integrated
package. Use the [test guide](../tests/README.md) to reproduce the checks.

Preserve the [agent instructions](../../AGENTS.md#cambrian-fork-maintenance)
for [private GitHub releases](jenkins-builds.md#private-github-releases)
when importing upstream changes. Jenkins archives the build results. The
agent publishes the verified package, checks both assets and reminds the owner
where to download that build.

| Change | Source and verification |
| --- | --- |
| [PR #14](https://github.com/oscmp-cambrian/cambrian-firefox/pull/14) | Port to 162, shared parser, manager and cache/reload regression. Tested at `2d955ebc4aed`. |
| [PR #15](https://github.com/oscmp-cambrian/cambrian-firefox/pull/15) | SOCKS routing, Directory picker, Jenkins builder and packaged matrix. Tested at `febf70e797ec`, merged at `85eeea31c44d`. |

### Firefox 162 integrations

- `nsSOCKSIOLayer` captures the mapped IPv4 address for SOCKS4/5.
  `nsHttpChannel` preserves the network-state partition used by HSTS.
  See [routing details](features/host-overrides.md).
- The [Directory picker](features/lab-directory.md) uses a separate profile per launch.
  The manager treats its temporary mapping list as read-only.
  `cambrian/desktop/src/features/launcher/firefox` starts `cambrian/desktop/src/features/lab-directory/picker.py`. The picker owns
  inventory refresh, local controls, trust and process lifetime. The sibling
  HTML, CSS and JS implement lab and application selection. Exercise
  `test_directory_picker.py` and the packaged `directory_browser.py` fixture.
- [Jenkins builds](jenkins-builds.md) reuse a pinned toolchain image.
  The package includes the fixtures used in its verification.
  Both Jenkinsfiles load `cambrian/deploy/jenkins/pipeline.groovy`. The producer uses
  `Dockerfile` and `install-toolchains.sh`. The consumer runs
  `run-container.sh`, `build-firefox.sh` and `verify-package.py`.
- `cambrian/scripts/validation/check-docs.sh` checks documentation in the staged change or
  Jenkins branch comparison, including changes outside the sparse checkout.
  Local build and packaging also check the source snapshot. See
  [documentation checks](../tests/README.md#documentation-checks) for
  failure handling and scope. The check does not alter browser behavior.

## Desktop layout and packaging

The fork keeps Mozilla's root `mach`, source directories and build
registrations in place. Moving these sources under `desktop/` would break paths
used by `moz.build`, `browser/base/jar.mn` and native test manifests.
Keep browser integration in `browser/`, routing in `netwerk/` and
certificate checks in `security/manager/ssl/`. This also keeps each
customization comparable with its upstream counterpart during an
[upgrade](development/upgrading.md). The [source and archive map](../README.md#desktop-source-and-archive-layout)
covers the portable files outside that tree.

The source paths below are relative to `cambrian/`. Use them when
porting changes from an earlier fork checkout.

| Earlier location | Current location |
| --- | --- |
| `firefox`, `directory/` | `desktop/src/features/launcher/firefox`, `desktop/src/features/lab-directory/` |
| `tests/` | `desktop/tests/unit/` and `desktop/tests/integration/` for the browser, `tests/contracts/` for tooling |
| `bootstrap.sh`, `build.sh` | `scripts/setup/bootstrap.sh`, `scripts/build/build.sh` |
| `package.sh`, `stage_package.py` | `scripts/release/` |
| `mozconfig*` | `deploy/desktop/` |
| `ci/` | `deploy/docker/` for image definitions, `deploy/jenkins/` for the pipeline and test config, `scripts/` for executable steps |
| `docs/` | Topic pages now follow the [guide index](README.md). Previous validation records describe their original revisions. |

The browser menu and standalone window share the picker script and styles.
The two entries in `browser/base/jar.mn` keep the registered names
`labDirectory.js` and `labDirectory.css` and point at the same files that
the staging helper copies into `directory/`. Update both consumers if this
feature moves again. Only a `chrome:` window accesses the privileged
`ChromeUtils` API. The loopback page continues to use its scoped session.

The two shell shims preserve existing build and package commands. Jenkins
calls the implementations directly. The old CI toolchain fingerprint cannot
be reused, because it hashes paths as well as file contents. Build a new
producer image before selecting the consumer digest. For a rollback use
matching source and builder revisions together. Keep earlier archives and
their manifests intact.

1. From the fork root, `cambrian/scripts/build/build.sh` checks the documentation and
   runs `./mach build`. Its default `cambrian/deploy/desktop/mozconfig` disables tests
   and the updater. For local [native tests](../tests/README.md#native-regression-tests),
   select `cambrian/deploy/desktop/mozconfig.host-overrides-tests`. Keep `MOZCONFIG`
   and `MOZ_OBJDIR` consistent through packaging.
2. `cambrian/scripts/release/package.sh` repeats the documentation check and runs
   `./mach package`. It selects the newest matching Firefox archive in
   `$MOZ_OBJDIR/dist`. Set `CAMBRIAN_NATIVE_ARCHIVE` to select an exact
   input after Mach runs. Use `CAMBRIAN_PACKAGE_OUTPUT` for the outer
   archive. Keep an existing verified archive at a separate path.
3. `cambrian/scripts/release/stage_package.py` requires one native package directory,
   a `firefox` file and the expected `application.ini` version. It stages
   the native tree under `app/`, adds portable policies and copies the
   launchers, guides, selected fixtures and Directory helpers. It also
   collects the SSH client, libraries and license notices. Check
   `manifest.json` for the source revision, native archive hash,
   configuration and SSH inventory.
4. Move the entire extracted directory together. The launcher resolves
   `app/firefox` and `directory/picker.py` relative to itself. Ordinary
   profile state lives outside the bundle. With `--lab-directory` first,
   the picker starts the native executable with temporary profiles.
   A switch of labs retires the previous app profile even when both labs
   advertise the same hostname.

The root `Jenkinsfile` starts the browser build. The separate
`Jenkinsfile.build-image` supplies its toolchain image. The builder sets
`cambrian/deploy/jenkins/mozconfig` for native tests. The consumer runs the wrappers
through `cambrian/scripts/build/build-firefox.sh` and checks the extracted archive
with `cambrian/scripts/validation/verify-package.py` before writing the checksum. See the
[build guide](jenkins-builds.md) for required evidence. A documentation
edit can change the bundled guides and recorded source revision while
leaving executable inputs and paths intact.

## What the user gets

The portable archive contains a launcher, the native browser, build provenance,
documentation, and a local test fixture. The launcher always uses `--no-remote`
and a separate profile under
`${XDG_STATE_HOME:-$HOME/.local/state}/cambrian-firefox/profile`. It does not
install into system directories or register itself as the default browser.
Profile-selection arguments are rejected to protect existing profiles; updates
and default-browser checks are disabled for the packaged fork.

In that browser's `about:config`, create or edit one **String** preference named
`network.host_overrides`. For example, enter this value without surrounding
quotes:

```text
dev-test.invalid=127.0.0.2,other-test.invalid=127.0.0.3|insecure
```

The first mapping uses normal certificate verification. The second explicitly
permits eligible certificate errors for its configured endpoint. Both preserve
the original hostname in the URL, HTTP Host/HTTP2 authority, TLS SNI, cookies,
and web origin. Only the destination address changes, and an active mapping
avoids ordinary DNS resolution for that hostname. The URL bar shows the mapping
and a conspicuous red warning when insecure mode is configured.

The intent is to test a particular server using the site's real identity,
without editing system DNS or hosts files. It is a profile-local development
tool, not a general routing system. See [configuration and limitations](features/host-overrides.md)
for syntax, invalid-entry handling, and reload behavior.

## Where to look in the implementation

### Address substitution through existing DNS plumbing

`netwerk/base/HostOverride.{h,cpp}` contains the shared parser and
`LookupHostOverride`. `modules/libpref/init/StaticPrefList.yaml` declares the
default-empty preference. Keep parsing centralized: networking, TLS, and the
browser indicator must agree about whether an entry is active.

`netwerk/dns/nsHostResolver.cpp`, in `nsHostResolver::ResolveHost`, supplies a
fresh, uncached synthetic address record before cache lookup or native/TRR DNS
dispatch. Other record types for the mapped host are suppressed. The record
uses the existing DNS callback machinery in the parent process.

HTTP already passes resolved records into socket transport. In
`netwerk/base/nsSocketTransport2.cpp`, the existing `mExternalDNSResolution`
path accepts that record without resolving the hostname again. That file did
not need modification. Retaining the original hostname in connection identity
also preserves Host and SNI naturally; there is no URL rewrite or manual Host
header replacement. The [investigation note](architecture/host-overrides-investigation.md)
traces the complete call path and explains the choice of hook.

### Routing and stale connection state

The related changes under `netwerk/protocol/http/` make address substitution
effective even when Firefox could otherwise reuse or reroute a connection:

- `nsHttpChannel` and `AlternateServices` suppress alternate routing and reject
  unsupported mapped-host paths, including HTTP and HTTPS forward proxies.
- `nsHttpConnectionInfo` includes the override address and TLS mode in connection
  identity so different configurations cannot share the same pool key.
- `nsHttpConnectionMgr` and `ConnectionEntry` prevent cross-origin coalescing
  while any valid override is active. Same-origin HTTP/2 pooling remains usable.
- `nsHttpHandler` observes preference edits, aborts pooled connections, and
  flushes DNS, Alt-Svc, and TLS session/token state.

HTTP/3 is disabled for mapped hosts in this prototype; HTTPS RR/SVCB and
Alt-Svc must not select another destination. These guards are part of
correctness, not optional performance tuning. Cache flushing is deliberately
broad. HTTP response-cache contents remain intact, and connection closure is
asynchronous, so use a cache-bypassing reload to test a changed mapping.

### Insecure TLS remains tied to a specific connection

`security/manager/ssl/SSLServerCertVerification.cpp` runs ordinary certificate
verification first. Its failure path retains the existing error categorization
and HSTS/static-pinning guards, then checks `MatchesInsecureHostOverride`.
Acceptance requires all three to agree:

1. The immutable override captured when the socket was created is insecure.
2. The current exact-host override is still insecure with the same address.
3. The actual TCP peer address matches that address.

`NSSSocketControl.{h,cpp}` owns the immutable snapshot and adds the address and
TLS mode to the TLS peer/session identity. This separates ordinary, normal-mode,
insecure-mode, and changed-address sessions, including tokens arriving after a
cache flush. Do not replace this with a preference lookup only at handshake
completion: an older socket must not gain insecure authorization from a later
preference edit.

Firefox 162 removed the socket process and its verification actors. The peer
address and snapshot pass directly to the verification job. The implementation
uses the existing certificate-error handling location, but creates no
`nsICertOverrideService` entries and has no global TLS-disable switch.

### Browser feedback

`browser/base/content/browser-hostOverrideIndicator.js` reads the authoritative
mapping through `nsIDNSService.getHostOverride`, implemented in both
`nsDNSService` and `ChildDNSService`. URL-bar markup, shared CSS, and browser
script registration provide a selected-tab indicator that responds to navigation
and preference edits. It describes the current configuration; it does not prove
where a previously cached response originated. The Tools menu opens
`hostOverrides.xhtml`. Its draft uses `nsIDNSService.normalizeHostOverrides`
to validate rows and the final list through the same native parser as DNS.

## Original Firefox 157 commits

The following commits are in application order. Links point to the fork's
commit diffs; the short IDs also work with `git show` in a local checkout.

| Commit | Intent and principal changes |
| --- | --- |
| [6b8dbe7a43fe](https://github.com/oscmp-cambrian/cambrian-firefox/commit/6b8dbe7a43fe6be071827f3ceac38d7e385dd661) | Portable Ubuntu baseline: `cambrian/` bootstrap/build/package scripts, isolated launcher, build configuration, provenance manifest, and launcher tests. |
| [542802c3090c](https://github.com/oscmp-cambrian/cambrian-firefox/commit/542802c3090c811311af1c28e84d2ab682e5fb08) | Core mapping: preference/parser, synthetic DNS, routing restrictions, connection keys and invalidation, DNS tests, and source investigation note. |
| [92a300321dfd](https://github.com/oscmp-cambrian/cambrian-firefox/commit/92a300321dfd5e84da8643b9ee88caa8ca986a66) | Scoped insecure TLS: immutable socket context, actual-peer checks, verification IPC, separate session identities, and security GTests. |
| [68e3e3ba98e8](https://github.com/oscmp-cambrian/cambrian-firefox/commit/68e3e3ba98e83c07be0ad4b60157088e39d69c2e) | Visible browser feedback: DNS-service getter, URL-bar mapping and TLS warning, and configuration documentation. |
| [8a15187f4291](https://github.com/oscmp-cambrian/cambrian-firefox/commit/8a15187f4291609b6670cd1e021ee9672669addd) | Reproducible acceptance fixture: local HTTP/HTTPS/H2/WS servers and real-browser checks for destination, identity, TLS, and configuration changes. |
| [a18103a7e7d3](https://github.com/oscmp-cambrian/cambrian-firefox/commit/a18103a7e7d32b84f97d3afc36fe618e3e5245e6) | Working milestone: bundled docs and fixture, test-enabled mozconfig, validation record, and visible-indicator assertions. |

To review the host-override feature as one diff, excluding the earlier packaging
baseline:

```sh
git diff 6b8dbe7a43fe..a18103a7e7d3
```

## Historical Firefox 157 evidence and boundaries

This section describes the original prototype. Firefox 162 adds SOCKS and
the manager described [above](#firefox-162-integrations).

The [validation record](testing/host-overrides-validation.md) lists completed native,
xpcshell, GTest, and browser checks. The browser fixture exercises HTTP/1.1,
HTTPS/1.1, HTTP/2, WS/WSS, redirects, cookies, same-origin behavior, DNS
suppression, proxy rejection, Alt-Svc avoidance, mapping edits, and TLS
resumption. It ran with socket-process networking both enabled and disabled,
using fresh profiles and `acceptInsecureCerts=false`. Reproduction commands and
fixture dependencies are in the [test guide](../tests/README.md).

The first version supports IPv4 targets, exact ASCII hostnames, all ports for
each mapping, and direct desktop Linux connections. It does not implement
wildcards, per-port mappings, IPv6 targets, mapped-host HTTP/3, proxies,
WebTransport, pinned-certificate mode, or a management UI. HSTS and existing
pinning restrictions remain enforced even in insecure mode. Structural tests
cover immutable session context; a complete timed late-handshake race has not
been reproduced, and instantaneous cross-process revocation is not promised.

The native package's `manifest.json` records its precise source revision and
build configuration. Later documentation commits do not change the already
published milestone archive.

## Node tooling dependency updates

Firefox tooling uses independent npm and Yarn projects. The offline webpack build
also consumes the package files committed under `third_party/node`. Update the
locks used by each tool and check the offline package against an install of the
pinned pnpm lock. The vendoring inputs and their recorded hash must agree.
The pnpm release-age exception covers only the patched cross-spawn release.

Older glob releases interpret minimatch's internal representation of wildcards.
An incompatible pair can install successfully and then silently omit source files.
The tooling that formerly combined glob 9–13 with minimatch 7–10 now resolves
a compatible glob 14 and minimatch 11. Older consumers of the callable minimatch
API stay on their patched major. See the [tooling check](../tests/README.md#node-tooling)
when refreshing these pins or importing a new upstream lockfile.

## Portable SSH tooling

The producer uses `cambrian/scripts/build/prepare-builder.sh` and `Dockerfile.ssh` to
supply the client for the package and a test server for isolated verification.
See [builder preparation](jenkins-builds.md#ssh-runtime-and-test-server).

## Site audio and named SSH connections after the first 162 package

- [Mute Site](features/site-mute.md) adds SiteMute.sys.mjs under browser/components/tabbrowser.
  Tabbrowser records the initiating tab, applies rules at load and transfers
  reasons on swaps. tab.mjs keeps manual intent. The main popup set and
  tab-context-menu.js expose source removal. SessionStore and TabState restore
  inherited IDs separately from manual state. Preserve moz.build and the media
  suite registration.
- [SOCKS Proxy](features/ssh-proxy.md) adds SocksProxy.sys.mjs in customizableui, panelUI.js
  and appmenu-viewcache.inc.xhtml, with the socksProxy editor in browser/base
  and jar.mn. nsProtocolProxyService enforces the selected route before PAC
  resolution and filters. directory/tunnel.py, the ssh launcher and picker
  share validated definitions. stage_package.py assembles the client, libraries,
  licenses, inventory and checks. The SSH builder layer and extracted fixtures
  are part of this change.
- The previous verified Linux archive is tagged `cambrian-162.0.1-ubuntu-1`
  at `febf70e797ec3693cd9760c423702796c0727c9d` (firefox-162-native build 3).

The SSH image layer also supplies PulseAudio for native media verification.
build-firefox.sh creates a local null sink and verifies it before compiling.
The test server and utilities stay in the builder.

## Follow-up to the second Ubuntu package

- [SSH password and Test](features/ssh-proxy.md) use the proxy editor, SocksProxy.sys.mjs,
  the packaged SSH wrapper, askpass and tunnel.py. Secrets stay outside the
  shared definitions. Check the exclusions in both the Sync passwords engine
  and application-services logins sync engine before importing upstream.
- [Lab Directory](features/lab-directory.md) opens from panelUI.js and the More tools
  view. The privileged labDirectory.xhtml dialog reuses picker.js and the
  Python session over pipes. The CLI still uses a separate loopback picker.
- [Tab audio](features/site-mute.md) carries browser-owned creation data from
  nsContextMenu, URILoadingHelper and drag-and-drop into Tabbrowser. SiteMute
  keeps manual choices separate from per-rule tab exceptions. SessionStore
  restores them. Duplication copies the active causes without exceptions.
- The SSH tunnel helper classifies OpenSSH timeouts and public-key-only
  refusals before falling back to general authentication errors.

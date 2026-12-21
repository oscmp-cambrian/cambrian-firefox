# Host override browser tests

Prerequisites: Linux Firefox built from this branch, Python 3, Node.js with
HTTP/2 support, and OpenSSL. No pip/npm dependencies, root access, or external
DNS/server are required. Servers bind only to 127.0.0.1 and 127.0.0.2 on random
nonprivileged ports. The harness creates and removes a fresh profile and local
CA; it never changes an existing Firefox profile. Marionette runs with
`acceptInsecureCerts=false`.

Run from a full source checkout, or use the bundled `tests/` directory:

```sh
python3 cambrian/tests/host_overrides_browser.py \
  --firefox /path/to/native/app/firefox \
  --socket-process parent --report /tmp/host-overrides-parent.json
```

Firefox 162 removed the separate socket process. Use the default parent path.
The legacy on/off options require the old API and are only for 157 comparisons.
A missing API must never count as a successful legacy mode check.

From an extracted bundle, use `python3 tests/host_overrides_browser.py
--firefox ./app/firefox --socket-process parent --report /tmp/overrides.json`.
Use the native executable, since the portable launcher intentionally rejects
profile arguments. The default mapping is `dev-test.invalid=127.0.0.2`; the
harness edits it during the test. Exit 0 and `passed:true` mean every assertion
passed. Preserve the JSON and adjacent `.mozlog` files as evidence. Baseline
mode (`--baseline`) is an optional negative control with an unmodified browser.

The browser matrix checks destination address, Host/HTTP2 authority, original
SNI, ALPN, HTTP/HTTPS/H2, WS/WSS, redirects, cookies and browser same-origin/CORS
behavior. Ordinary localhost requests are positive controls. DNS A queries
must return only the synthetic IP, HTTPS records must fail, and resolver logs
must contain synthetic/suppression evidence with no real lookup for the unique
`dns-proof.invalid` mapping. HTTP/3 stays enabled globally; an HTTPS Alt-Svc
advertisement must never connect to the alternate TLS/H2 trap.

Invalid TLS is rejected in normal mode and for ordinary hosts, accepted only
under the explicit matching insecure mapping, then rejected after mode removal.
HSTS remains a rejection gate. Three sequential connections under unchanged
insecure configuration must demonstrate actual TLS session resumption, followed
by rejection after switching to normal mode. Each negative TLS check requires a
new server-side handshake error. Mapping changes/removal, a live proxy control,
and the normal/insecure/ordinary toolbar indicators are also checked.

On Firefox 162 the harness also reads a cacheable response, changes the
destination through the manager, and checks the selected tab’s configured
address and cache guidance. A cache-only fetch must still return the old
server’s address. A reload must return the new server’s address.

## Manual fixture

To keep a server running for interactive use, import this module and generate
local certificates, then start Node:

```sh
mkdir -p /tmp/override-fixture
python3 -c "from cambrian.tests.host_overrides_browser import make_certs; make_certs('/tmp/override-fixture')"
node cambrian/tests/local_server.js /tmp/override-fixture /tmp/override-server.json
```

Node prints listener ports. In an isolated Firefox profile, set
`network.host_overrides` to `dev-test.invalid=127.0.0.2`. Import
`/tmp/override-fixture/ca.crt` as a trusted website CA for that test profile.
Browse `https://dev-test.invalid:HTTPS_PORT/json`; the response reports the
server's local IP, original Host and SNI. The URL and toolbar label retain the
hostname. With `dev-test.invalid=127.0.0.2|insecure`, the `badHttps` port should
also load without adding a certificate exception. Remove `|insecure` and reload;
it must show Firefox's certificate error. `/tmp/override-server.json` records
connections. Stop Node when finished; remove the temporary fixture yourself.

## Native regression tests

The default packaging mozconfig disables tests. Build with the provided
verification config instead to compile xpcshell and GTest support:

```sh
export MOZCONFIG="$PWD/cambrian/mozconfig.host-overrides-tests"
export MOZ_OBJDIR="$HOME/builds/host-overrides-tests/objdir"
export PATH="$HOME/.mozbuild/cargo/bin:$PATH"
export RUSTUP_HOME="$HOME/.mozbuild/rustup-home"
export CARGO_HOME="$HOME/.mozbuild/cargo"
./cambrian/build.sh -j4
./mach xpcshell-test netwerk/test/unit/test_host_overrides_pref.js
./mach gtest 'HostOverride.*'
./mach mochitest --headless browser/base/content/test/browser-menubar/browser_hostOverrides.js
python3 cambrian/tests/manager_profile.py --firefox "$MOZ_OBJDIR/dist/bin/firefox"
./mach xpcshell-test security/manager/ssl/tests/unit/test_session_resumption.js
./mach xpcshell-test security/manager/ssl/tests/unit/test_ssl_session_cache_pbm_exit.js
```

The manager browser test covers edits, cancellation, duplicates, reset,
stale drafts and selected-tab warnings. The profile test applies an edit
through the manager and restarts Firefox with that profile and a separate
profile. Expect `192.0.2.10` twice and an empty unrelated mapping. Both
Marionette scripts set `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` only on the
disposable browser process. Never run them with a personal profile.

Required checks are performed by the agent/CI: the DNS test covers matching,
updates/removal, malformed config, address-family rejection, and suppression of
non-address records. GTests cover immutable socket snapshots, session namespaces,
private origin attributes, and peer/snapshot/current authorization mismatches.
Existing TLS regressions and the real-browser matrix are required because
this change affects certificate exceptions and resumed sessions. Record command
exit status, test summaries, source revision and JSON/log evidence. An optional
human/owner GUI check can confirm label layout and interactive navigation; it is
not an integration gate once the automated browser checks pass.

## Node tooling

With the repository's supported Node version, run `npm ci` at the repository
root, then `node cambrian/tests/test_node_tooling.cjs`. The test walks a
synthetic directory through every installed modern glob in that lockfile. It
checks discovery and exclusion after a dependency update. Pass a tooling
directory as an argument to check its independent install, for example
`node cambrian/tests/test_node_tooling.cjs browser/components/aboutwelcome` after
running `npm ci` there.

## Firefox 162 integration

Run `python3 cambrian/tests/test_ci.py` and
`python3 cambrian/tests/test_directory_picker.py` before building. The
[CI guide](../docs/jenkins-builds.md) covers the producer and consumer.
From the exact source revision used to create a package, extract it and run

```sh
export CAMBRIAN_EVIDENCE="$(mktemp -d)"
python3 cambrian/ci/verify-package.py /path/to/cambrian-firefox
```

Use an isolated Linux container where the test user can bind 127.0.0.1:443
and 127.0.0.2:443. Install NSS certutil, Python 3.9+, Node and OpenSSL.
The Directory fixture checks two synthetic labs with the same hostname,
TLS, app removal, cookie isolation, ordinary browsing and proxy refusal.
It uses a synthetic HTTPS reader endpoint and does not contact a real Directory.
The restart fixture checks separate profiles. The network fixture also accepts
`--socks-version 4` or `--socks-version 5`, optionally with
`--socks-remote-dns`, `--socks-proxy-host ::1` or `--socks-pac`. Inspect
the JSON reports for numeric destinations, proxied source addresses, HSTS
rejection, TLS session separation and failure when the proxy disappears.

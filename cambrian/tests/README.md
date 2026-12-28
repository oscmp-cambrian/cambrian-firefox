# Host override browser tests

Prerequisites: Linux Firefox built from this branch, Python 3, Node.js with
HTTP/2 support, and OpenSSL. No pip/npm dependencies, root access, or external
DNS/server are required. Servers bind only to 127.0.0.1 and 127.0.0.2 on random
nonprivileged ports. The harness creates and removes a fresh profile and local
CA; it never changes an existing Firefox profile. Marionette runs with
`acceptInsecureCerts=false`.

Use `cambrian/desktop/tests/integration/` for native browser fixtures from
source. In the portable archive run the same files under `tests/`. The archive
omits `desktop/tests/unit/` and `tests/contracts/`. Its Directory fixture
finds the adjacent `directory/` helpers. In a source checkout it uses
`desktop/src/features/lab-directory/`.

Run from a full source checkout, or use the bundled `tests/` directory:

```sh
python3 cambrian/desktop/tests/integration/host_overrides_browser.py \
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
python3 -c "from cambrian.desktop.tests.integration.host_overrides_browser import make_certs; make_certs('/tmp/override-fixture')"
node cambrian/desktop/tests/integration/local_server.js /tmp/override-fixture /tmp/override-server.json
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
export MOZCONFIG="$PWD/cambrian/deploy/desktop/mozconfig.host-overrides-tests"
export MOZ_OBJDIR="$HOME/builds/host-overrides-tests/objdir"
export PATH="$HOME/.mozbuild/cargo/bin:$PATH"
export RUSTUP_HOME="$HOME/.mozbuild/rustup-home"
export CARGO_HOME="$HOME/.mozbuild/cargo"
./cambrian/scripts/build/build.sh -j4
./mach xpcshell-test netwerk/test/unit/test_host_overrides_pref.js
./mach gtest 'HostOverride.*'
./mach mochitest --headless browser/base/content/test/browser-menubar/browser_hostOverrides.js
python3 cambrian/desktop/tests/integration/manager_profile.py --firefox "$MOZ_OBJDIR/dist/bin/firefox"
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
root, then `node cambrian/tests/contracts/test_node_tooling.cjs`. The test walks a
synthetic directory through every installed modern glob in that lockfile. It
checks discovery and exclusion after a dependency update. Pass a tooling
directory as an argument to check its independent install, for example
`node cambrian/tests/contracts/test_node_tooling.cjs browser/components/aboutwelcome` after
running `npm ci` there.

## Portable packaging contract

On an Ubuntu builder with Python 3.12, Git, dpkg, the OpenSSH client and
library copyright files, run `python3 cambrian/tests/contracts/test_package.py`.
Use an executable temporary directory. This stages a stand-in browser under
a path with spaces and checks both launcher names, picker lookup, the
packaged fixtures, SHA-256 inventory, revision and rejection of a wrong
version. It deletes its temporary files on exit. The native browser checks
below are still required.

## Firefox 162 integration

Include `browser/base/jar.mn` when running the registration test from a
sparse checkout. It resolves the menu's script and stylesheet to the portable
Directory sources. Run `python3 cambrian/tests/contracts/test_ci.py` and
`python3 cambrian/desktop/tests/unit/test_directory_picker.py` before building. The
[CI guide](../docs/jenkins-builds.md) covers the producer and consumer.
From the exact source revision used to create a package, extract it and run

```sh
export CAMBRIAN_EVIDENCE="$(mktemp -d)"
python3 cambrian/scripts/validation/verify-package.py /path/to/cambrian-firefox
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

## Documentation checks

**Required for agents and CI.** Start at the fork root. Stage all intended
paths, including new files. Set `FORK_BASE` to the exact branch point recorded
when you started from the fetched Cambrian master. For a branch with sufficient
history you can derive it with `git merge-base HEAD cambrian/master` when
`cambrian` is the fork remote. Confirm the remote and SHA before running.

```sh
git diff --cached --stat "$FORK_BASE"
bash cambrian/scripts/validation/check-docs.sh --base "$FORK_BASE"
python3 cambrian/tests/contracts/test_docs.py
```

The first two commands compare the base with the Git index. This includes
earlier commits and staged changes. Unstaged and untracked files are excluded.
Expect a zero exit and a passing comparison. Each missing update names a path.
Review actual behavior and evidence in the diff, stage corrections and rerun.
A missing base is an error. Fetch the recorded ref if necessary.

- Implementation, policy, build and test changes need additions to both
  `cambrian/README.md` and `cambrian/docs/fork-changes.md`. Whitespace, file
  mode changes and deletions alone do not count. Pure edits to the root or
  fork readmes and fork documentation pages can stand alone.
- Networking, TLS, host UI and related fixtures require the host guide.
  Picker code and fixtures require the Directory guide. Jenkinsfiles and
  `cambrian/scripts/` or `cambrian/deploy/` require the Jenkins guide. Browser version changes require
  the upgrade checklist. Test trees and the package verifier require this
  test guide. Reviewers must also identify related paths outside these rules.
- `--snapshot` checks document presence and the maintenance section in a full
  working tree. The local wrappers run it even in a history-free source copy.
  Set `CAMBRIAN_DOCS_BASE` to additionally check the index before Mach.
  See [Jenkins](../docs/jenkins-builds.md#documentation-before-registry-access)
  for the committed branch check and its documentation-only option.

The Python suite checks relative links and sections, then uses disposable
file-only Git repositories for positive and negative comparisons, including
shallow sparse workers. It needs Bash, Python 3 and Git. It never contacts
GitHub or launches a browser. Preserve the base and candidate IDs, comparison
output and test summary. These checks cannot assess prose accuracy, missing
feature requirements or runtime behavior.

## Site audio and bundled SSH

Run both native audio checks on a test-enabled build. The site test asserts
HTML media output with playback continuing and Web Audio indicator recovery.

```sh
./mach mochitest --headless browser/components/tabbrowser/test/browser/tabMediaIndicator/
./mach mochitest --headless browser/components/tabbrowser/test/browser/tabs/browser_multiselect_tabs_mute_unmute.js
```

Use a fresh SSH-enabled Jenkins builder container as builder, with loopback
available. Never use a personal SSH account. From the extracted package run

```sh
python3 tests/site_mute_browser.py --firefox "$PWD/app/firefox"
python3 tests/ssh_browser.py --firefox "$PWD/app/firefox"
python3 tests/directory_browser.py --firefox "$PWD/app/firefox"
```

The first check drives two noopener generations, a redirect, a pinned tab,
independent mutes, source release, moves, private isolation and restart. The
SSH test requires a clean /home/builder/.ssh/config slot. It uses synthetic
client and server keys, three unprivileged loopback sshd instances and the
real editor, then checks final-host logs for a remote hostname and a numeric
mapping, rejects changed keys and invalid identities, verifies blocked restart,
restores settings and checks socket cleanup. The final test covers the
external Directory route. For the named route, run the picker against an
isolated Directory with synthetic current inventories sharing an app name.
Select each exit and lab, verify distinct numeric targets at the final sshd,
Host/SNI and cookie isolation, then revoke the reader and check window closure.
Keep credentials out of reports. See the [site](../docs/features/site-mute.md) and
[SSH](../docs/features/ssh-proxy.md) guides for expected behavior and recovery.

On a headless worker use the private PulseAudio setup from the start of
`cambrian/scripts/build/build-firefox.sh` in the same shell as the media tests.
`pactl get-default-sink` must report firefox. Keep the daemon running until
the tests finish. No audio hardware or host sound socket is required.

## Connection and tab regressions

The extracted SSH test uses a throwaway test login to exercise Test before
Save, Firefox Passwords persistence and Forget. The Directory test launches
from More tools twice, checks reuse, and switches from external SOCKS to a
named tunnel and a second synthetic lab. The mute fixture right-clicks a real
link, opens it in a tab and a window, and checks a local exception under a
manual plus site mute. The native audio test checks actual media output.

For password-only acceptance use a separate disposable SSH-enabled builder
with no external network. Create synthetic relay and endpoint accounts on
two loopback sshd ports with distinct generated passwords and known keys.
Test incorrect input at each hop, then a positive SOCKS connection to a
fixture listener. Exercise a one-time password and a remembered password
across restart, removal, and a refusal. Check that connection definitions,
logs and reports contain no secret. Verify local-only login filtering in a
fresh profile with offline Sync test data. Discard the test accounts with
the container. Never reset credentials on the lab or on a shared worker.

The SSH browser fixture also points an unsaved draft at a silent local
listener. Stopping it must report cancellation. Waiting for OpenSSH to give
up must report a timeout. Both must preserve the active proxy socket.

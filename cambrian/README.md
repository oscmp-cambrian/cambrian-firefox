# CambrianFirefox 162.0.1

[CambrianFirefox](https://github.com/oscmp-cambrian/cambrian-firefox) adds
profile-local network overrides, a lab picker and portable Linux packaging to
Mozilla's `FIREFOX_162_0_1_RELEASE` at
`ce6adfe35a9021167733ceda961c17a59df8928b`. This is a custom build. The browser
inside the archive keeps
Firefox's upstream application name and resources, including its Mozilla
license files.

The archive is self-contained and does not register a desktop entry, change
the system default browser, or install into system directories. On extraction,
run `./cambrian-firefox/firefox [options] [URLs]`. The launcher resolves its
own directory, so paths containing spaces are supported. It always passes
`--no-remote` and uses the isolated profile
`${XDG_STATE_HOME:-$HOME/.local/state}/cambrian-firefox/profile`, created with
mode 700. Profile-selection options are rejected to prevent accidental use of
an existing Firefox profile. `--headless` and URLs are passed through.

Ubuntu runtime libraries are expected to be available on the host (including
GTK and related desktop libraries). Other Linux distributions may need their
equivalent packages.

## Host overrides

For the reasons behind this fork, a map of the implementation, and the commits
that introduced each part, start with [fork changes](docs/fork-changes.md).

Press Alt to reveal the menu bar on Linux and choose **Tools → Host Overrides**.
Add a hostname and IPv4 address, then choose **Apply**. Reload with Ctrl+Shift+R
to request fresh content. The URL bar reports the configured mapping.

The underlying `about:config` string preference is `network.host_overrides`. Example

```text
dev-test.invalid=127.0.0.2
```

For an explicitly trusted development endpoint with an invalid certificate:

```text
dev-test.invalid=127.0.0.2|insecure
```

The URL, Host header, TLS SNI, cookies, and origin retain the hostname. Entries
are comma-separated, IPv4-only, exact hosts, and apply to every port. A blank
preference removes overrides. Edits abort pooled connections and clear DNS,
Alt-Svc and TLS state. Cached HTTP responses can still show the old
destination. HSTS and pinning restrictions remain enforced. HTTP forward proxies,
WebTransport, HTTP/3 and alternate routing are unsupported for mapped hosts.
Read [configuration and limitations](docs/features/host-overrides.md), the
[source investigation](docs/architecture/host-overrides-investigation.md), and
[Firefox 162 validation record](docs/testing/firefox-162-validation.md). The bundled
`tests/` directory contains reproducible loopback browser tests.

SOCKS4 and SOCKS5 work with local or proxy DNS. The proxy receives the
mapped numeric IPv4 destination. HTTP headers and TLS retain the hostname.

## Site audio and SSH

**Mute Tab** follows new child tabs and windows across sites. **Unmute Tab**
lets only that tab play, even when [Mute Site](docs/features/site-mute.md) also applies.
Use **Unmute Site** to release the group.
Use **☰ → More tools → SOCKS Proxy → Edit…** to save [SSH endpoints](docs/features/ssh-proxy.md).
Enter an optional password, use **Test** before saving and opt into local
Firefox Passwords storage if desired. Pick a name to start the bundled client. Off restores Firefox settings.
After restart, retry the selected route or turn it off before browsing.

## Lab Directory

Choose **☰ → More tools → Lab Directory** in an ordinary browser window or
run `./cambrian-firefox/firefox --lab-directory`. Enter a Directory reader token
and choose a saved name or a running external SOCKS5 endpoint. An optional `--lab-ca` applies to both
the Directory request and the temporary app profile. Choose a lab and
an application. The launcher keeps these sessions separate from your normal portable profile. See the
[Directory guide](docs/features/lab-directory.md) for proxy and CA settings.

## Desktop source and archive layout

Keep this fork in a standalone Firefox checkout. Mozilla keeps its native source
layout. The portable desktop code lives under `cambrian/desktop/`. The [current fork layout](https://github.com/oscmp-cambrian/cambrian-firefox/blob/master/cambrian/docs/fork-changes.md#desktop-layout-and-packaging)
shows where the native changes connect to the portable package.

| From the repository root | In the extracted `cambrian-firefox/` directory |
| --- | --- |
| `browser/`, `netwerk/`, `security/manager/ssl/` | Mach builds the browser UI, routing and certificate checks into the native application under `app/`. |
| `cambrian/desktop/src/features/launcher/firefox` | Run `./firefox` or `./cambrian-firefox` to select the isolated profile and start `app/firefox`. |
| `cambrian/desktop/src/features/lab-directory/` | `directory/` contains the [Lab Directory](docs/features/lab-directory.md) picker and [SSH](docs/features/ssh-proxy.md) helpers. Keep it beside `app/`. |
| `cambrian/desktop/tests/unit/`, `cambrian/desktop/tests/integration/` | Only the browser fixtures and their helpers ship in `tests/`. Run launcher and picker unit tests from source. |
| `cambrian/tests/contracts/` | Build and documentation checks run from source. The [test guide](tests/README.md) ships as `tests/README.md`. |
| `cambrian/scripts/{setup,build,release,validation}/` | Bootstrap, Mach wrappers, archive staging and verification run from source. They do not ship. |
| `cambrian/deploy/{desktop,docker,jenkins}/` | Local and test mozconfigs, image definitions and pipeline configuration stay outside the package. The manifest records the active mozconfig. |
| `cambrian/README.md`, `cambrian/docs/` | `README.md` and `docs/` travel with the package. See the [packaging map](docs/fork-changes.md#desktop-layout-and-packaging) for this revision. |

The existing `cambrian/build.sh` and `cambrian/package.sh` commands forward
arguments and environment to the relocated wrappers. See the
[guide index](docs/README.md) for current and historical paths.

For a source-only check from the fork root, use Bash, Git, Python 3
and Node.js. Include `browser/base/jar.mn` in a sparse checkout so the
registration test can resolve the Firefox menu resources. Use an executable
temporary directory. The launcher test uses a stand-in
executable. The picker test switches between two synthetic labs with the
same hostname. Neither test needs an installed Firefox or a live Directory.

```sh
bash -n cambrian/scripts/build/build.sh && bash -n cambrian/scripts/release/package.sh
python3 cambrian/desktop/tests/unit/test_launcher.py
python3 cambrian/desktop/tests/unit/test_directory_picker.py
python3 cambrian/tests/contracts/test_ci.py
python3 cambrian/tests/contracts/test_docs.py
node --check cambrian/desktop/src/features/lab-directory/picker.js
node --check cambrian/desktop/tests/integration/local_server.js
node --check cambrian/tests/contracts/test_node_tooling.cjs
```

## Maintaining the fork

Before editing, review the [implementation map](docs/fork-changes.md).
For a Mozilla update, follow the [upgrade checklist](docs/development/upgrading.md) and
record how every customization was preserved. See the
[test guide](tests/README.md#documentation-checks) for the staged comparison.
Both Jenkins jobs check documentation before registry access. Select
`CHECK_DOCUMENTATION_ONLY` on a configured job to run just this check.
Local build and package wrappers verify the required documents are present.
Set `CAMBRIAN_DOCS_BASE` to the exact fork branch point to check the staged
change as well. The [162 evidence](docs/testing/firefox-162-validation.md) identifies
the previous tested builds and their limits.

## Build from source

For a reusable Ubuntu toolchain and verified archive, follow the
[Jenkins build guide](docs/jenkins-builds.md). Jenkins recreates the checkout-specific Python environments for each build.

Use a full Firefox checkout at the revision you intend to build. A sparse
checkout of the fork helpers lacks the Mozilla build inputs. To build the
current default branch, run the following commands from outside the fork.

```sh
git clone --depth 1 --single-branch --branch master https://github.com/oscmp-cambrian/cambrian-firefox.git
cd cambrian-firefox
git rev-parse HEAD
export MOZ_OBJDIR="$HOME/builds/cambrian-firefox-162.0.1/objdir"
export CAMBRIAN_PACKAGE_OUTPUT="$HOME/CambrianFirefox-162.0.1-ubuntu.tar.xz"
./cambrian/scripts/setup/bootstrap.sh
./cambrian/scripts/build/build.sh -j4
./cambrian/scripts/release/package.sh
mkdir -p "$HOME/apps/cambrian-firefox"
tar -xJf "$CAMBRIAN_PACKAGE_OUTPUT" -C "$HOME/apps/cambrian-firefox"
"$HOME/apps/cambrian-firefox/cambrian-firefox/firefox" --headless about:blank
```

Bootstrap uses Mozilla's dependency setup without system changes. Set
`MOZ_OBJDIR` to an external object directory and
`CAMBRIAN_PACKAGE_OUTPUT` to the desired outer archive path.
The scripts keep Rust and Cargo under the user-owned `${MOZBUILD_ROOT:-$HOME/.mozbuild}`
tree (`cargo/bin`, `cargo`, and `rustup-home`) and prepend the bootstrapped
Cargo binaries to `PATH`; no host toolchain administration or sudo is used.

The default `cambrian/deploy/desktop/mozconfig` enables bootstrap and disables debug
symbols, tests and the updater. Use the [verification config](tests/README.md#native-regression-tests)
for native tests. Both configurations compile the browser from source.
Packaging records the exact source revision, native package hash,
object directory, actual compiler configuration, platform, and the used
mozconfig in `manifest.json`.

## Verification handoff

For each new verified portable build, follow the
[private GitHub release procedure](docs/jenkins-builds.md#private-github-releases).
The agent publishes the archive and checksum, checks the downloads and sends
the owner a direct link to that release in the final reply.

Automated wrapper tests can run without compiling Firefox:
`python3 cambrian/desktop/tests/unit/test_launcher.py`. To manually verify a build, extract
the archive and run `./cambrian-firefox/firefox --headless about:blank`; record
the host platform and archive SHA-256. For an actual package check, use a
local HTML file and `--headless --screenshot` with a fresh `XDG_STATE_HOME`,
then inspect the screenshot and exit status. GUI execution is optional and
requires a desktop session; native Linux GTK and related shared libraries are
required because the archive is not fully static. No CI or build result is
implied by this source document.

## Node tooling dependencies

The fork tracks the dependency locks used by the Firefox build, lint and test tools.
When updating Mozilla sources, retain the glob compatibility check and regenerate
the offline Node package snapshot from its matching pnpm lock. See the
[dependency update notes](docs/fork-changes.md#node-tooling-dependency-updates).

The SOCKS editor distinguishes a cancelled Test from a connection timeout.
Both leave your active route in place.

## SSH packaging prerequisites

The [image job](docs/jenkins-builds.md#ssh-runtime-and-test-server) supplies
OpenSSH for packaging and isolated testing. Local package builders need the
Ubuntu openssh-client package and its runtime libraries and license files.

Headless Jenkins media checks use a private PulseAudio output in the disposable
builder. The desktop package uses the normal audio device on your system.

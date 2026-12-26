# CambrianFirefox 162.0.1

This fork packages the `FIREFOX_162_0_1_RELEASE` source revision
`ce6adfe35a9021167733ceda961c17a59df8928b` from
`https://github.com/oscmp-cambrian/cambrian-firefox`. It is a working fork
label, not an official Mozilla binary. The browser inside the archive keeps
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
preference removes overrides. Edits abort pooled connections and clear network
and TLS caches. HSTS and pinning restrictions remain enforced. HTTP forward proxies,
WebTransport, HTTP/3 and alternate routing are unsupported for mapped hosts.
Read [configuration and limitations](docs/host-overrides.md), the
[source investigation](docs/host-overrides-investigation.md), and
[validation/change summary](docs/host-overrides-validation.md). The bundled
`tests/` directory contains reproducible loopback browser tests.

SOCKS4 and SOCKS5 work with local or proxy DNS. The proxy receives the
mapped numeric IPv4 destination. HTTP headers and TLS retain the hostname.

## Lab Directory

Run `./cambrian-firefox/firefox --lab-directory` with a Directory reader token
and a running SOCKS5 endpoint. Choose a lab and an application. The launcher
keeps these sessions separate from your normal portable profile. See the
[Directory guide](docs/lab-directory.md) for proxy and CA settings.

## Build from source

For a reusable Ubuntu toolchain and verified archive, follow the
[Jenkins build guide](docs/jenkins-builds.md). Jenkins recreates the checkout-specific Python environments for each build.

Use a full Firefox checkout at this repository revision. The workspace's
sparse packaging worktree contains only `cambrian/`; it is not a build source
checkout. A reproducible command sequence is:

```sh
git clone --branch master https://github.com/oscmp-cambrian/cambrian-firefox.git
cd cambrian-firefox
git rev-parse HEAD
export MOZ_OBJDIR="$HOME/builds/cambrian-firefox-162.0.1/objdir"
export CAMBRIAN_PACKAGE_OUTPUT="$HOME/CambrianFirefox-162.0.1-ubuntu.tar.xz"
./cambrian/bootstrap.sh
./cambrian/build.sh -j4
./cambrian/package.sh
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

The pinned `cambrian/mozconfig` builds a native browser with bootstrap enabled,
debug symbols, tests, and the updater disabled. It does not select a prebuilt
artifact. Packaging records the exact source revision, native package hash,
object directory, actual compiler configuration, platform, and the used
mozconfig in `manifest.json`.

## Verification handoff

Automated wrapper tests can run without compiling Firefox:
`python3 cambrian/tests/test_launcher.py`. To manually verify a build, extract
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

## SSH packaging prerequisites

The [image job](docs/jenkins-builds.md#ssh-runtime-and-test-server) supplies
OpenSSH for packaging and isolated testing. Local package builders need the
Ubuntu openssh-client package and its runtime libraries and license files.

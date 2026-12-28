# Named SOCKS connections

Open **☰ → More tools → SOCKS Proxy → Edit…** in the extracted Linux browser.
Choose Add, enter a unique name and the **final** SSH hostname or alias, and
save. Leave username, port and identity file blank for OpenSSH defaults. Use a
trusted key path, an unlocked SSH agent or the masked endpoint password
field. A blank field keeps the existing password. Cancel discards edits.
Choose the saved name from the submenu to connect. A connection is marked
connected only after authentication, binding and a SOCKS5 handshake. Switching
closes active connections. An active edit or deletion asks for confirmation
before disconnecting. Off restores previous Firefox proxy and networking
settings including an existing PAC. Reload a page to test the new route.
Cached pages can still be visible after a switch.

## Test and sign in

**Test** runs the current draft in a temporary tunnel. It checks authentication,
the private socket and a SOCKS5 handshake. For an actual connection check,
enter the lab VM IPv4 address followed by `:443` or an authorized `host:port`.
The test opens a TCP connection through the final host. It sends no web
request and makes no assertion about TLS or the application response. With
no destination it contacts no external test site. **Stop test** cancels.
Neither testing nor a failed draft changes the active route.

OpenSSH tries the methods permitted by your SSH configuration. When it
requests a password, check the relay or endpoint identity in the prompt.
Each hop authenticates independently. Password-only servers must support
the SSH password method. Keyboard-interactive challenges and key passphrase
entry are outside this dialog. Unlock encrypted keys in your SSH agent.
Unknown or changed host keys require independent verification before retry.
If SSH times out, check connectivity to the relay and endpoint before
retrying. If only public keys are accepted, unlock a trusted key in your agent.
Check the named hop for authentication errors, forwarding permission for
denials and lab reachability from the final host for connection refusals.

On Save, an entered password is held for one use in this browser process
unless **Save in Firefox Passwords on this computer** is selected. Relay
credentials can be remembered at connection time. Test never stores a
password. Manage local SSH entries under **Passwords** (`about:logins`).
Each uses a dedicated scheme, SSH role and connection ID, scoped to the
resolved host, user and port. A display-name change retains the credential.
A destination edit, deletion or explicit **Forget** clears that connection's
saved credentials. Leave unrelated logins untouched. Private windows use
prompt-only access. Primary Password and saving policy still apply.

The JS and Rust Sync engines exclude `cambrian-ssh://` entries. A manual
password export may contain them. Protect exports and the browser profile.
Before a downgrade, forget SSH passwords using this build and restore an
untouched older profile. Never share this profile with a browser lacking
the Sync exclusions. Passwords travel through private pipes and a per-tunnel
Unix socket to the packaged askpass helper. Never put one in a URL, SSH
configuration command, identity field or Directory token field.

## Example with a relay

Verify host keys out of band and provision trusted entries in ~/.ssh/known_hosts
for each hop. The application refuses unknown or changed keys. Maintain aliases
in a trusted ~/.ssh/config. For example, configure both destinations through
the same relay and enter office or workshop in the editor.

```
Host relay
    HostName relay.example.org
    User transit

Host office workshop
    User lab
    ProxyJump relay

Host office
    HostName office.example.org

Host workshop
    HostName workshop.example.org
```

Keep these aliases dedicated to forwarding. Avoid extra forwards, commands,
multiplexing or overrides of security settings. Use SSH aliases for IPv6.
The editor accepts simple hostnames, aliases and IPv4, with a separate optional
numeric port. Keep private key contents out of the editor. Existing SSH
configuration, proxy commands and your desktop account must be trusted.
The last host needs TCP forwarding permission and network access to the target.
DNS for SSH setup and the relay connection uses the host’s usual networking.

## Scope and recovery

Definitions live in the private `cambrian-firefox/ssh.json` under XDG_STATE_HOME
(default ~/.local/state). All ordinary profiles and the Directory picker under
that state root share names. Each active profile owns its own session including
private windows of that profile. The definitions include usernames and identity
paths. Keep them private. They are excluded from Firefox Sync and Directory.
The launcher ships OpenSSH and shared dependencies with versions and hashes
in manifest.json and copyright files in licenses/. Ubuntu 24.04 x86-64 supplies
glibc, Bash, Python 3 and Firefox desktop prerequisites.

The SSH client listens on a private Unix socket under /tmp. No TCP port or
external SSH client is needed. Ordinary proxyable browser requests use remote
DNS and SOCKS5. Exact Host Overrides still send numeric addresses with the
original web identity. This is browser routing only. Other applications,
non-proxyable protocols and the picker’s HTTPS reader are outside its scope.
Do not rely on it as a system VPN. WebRTC and speculative DNS are disabled
while selected. Locked proxy settings prevent activation. Avoid editing network
preferences while a route is selected.

During connection, failure and restart, requests stay blocked. Choose Retry,
a different name or Off. Check the agent and identity on authentication errors.
For changed keys stop and independently verify the new fingerprint. A denied
forward or lost connection requires a retry. A successful local handshake
cannot establish whether every remote destination is permitted or reachable.
The original settings are kept in `cambrian.socks.saved` until Off. Select Off
before rolling back to the preceding release. Remove entries with Edit and
Delete. The [Directory guide](lab-directory.md) covers independent app sessions.
See [tests](../../tests/README.md) for isolated verification.

The shared build image also contains a test-only PulseAudio daemon for the
media suite. The client inventory and license directory cover only shipped
SSH components. No audio daemon or SSH server is distributed in the bundle.

The picker shares the SSH wrappers and tunnel code in
`cambrian/desktop/src/features/lab-directory/`. Archive staging still
installs the SSH executable, helper scripts and libraries below `directory/`.
Keep that directory intact when moving a package.

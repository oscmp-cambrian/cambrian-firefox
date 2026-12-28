# Directory lab picker

In the running portable browser choose **☰ → More tools → Lab Directory**.
Selecting it again focuses the picker. Use a normal browser window. The
command is hidden in private, picker and managed app windows. Keep the
picker open while using the app. Disconnect or close it to retire the app
and its tunnel. Your normal browser session and SOCKS choice stay intact.
Closing the owning browser also retires the menu picker.

For an independent session start `./firefox --lab-directory`. The picker uses Python 3.9 or later and opens in Firefox. Choose a saved [SSH connection](ssh-proxy.md) after connecting to the Directory, or start an external SOCKS5 proxy. The default external endpoint is `127.0.0.1:1080`. In the Directory website, sign in and generate a **reader token** under Account. Paste it into the picker, connect, select a lab and open an application. Closing the picker or disconnecting closes the managed application window.

For a private installation, pass an explicit HTTPS origin and the SOCKS5 endpoint reachable on your desktop. If your lab has a private CA, supply its public PEM certificate and install NSS `certutil` on the desktop:

```sh
./firefox --lab-directory --directory-origin https://directory.example.test \
  --socks5 127.0.0.1:1080 --lab-ca /path/to/lab-public-ca.pem
```

The picker reads only `GET /api/v1/labs` at the configured origin. The session holds the token in memory, refuses redirects and discards it after an authentication rejection. The standalone picker’s private loopback control endpoint accepts commands only from its own origin with a per-launch capability. The startup file and runtime profiles are private to the desktop user. The picker lists awaiting and stale labs; a current, nonempty inventory is required to open an app. It refreshes before each launch and periodically while open. A short Directory outage closes an active session; use Refresh to retry.

Each launch creates a fresh, separate Firefox process and profile. The selected Directory UUID, VM address and advertised hostnames determine its routes. Opening another app or changing labs closes the previous application window and discards its cookies, storage and cache. A changed address, changed set of hosts, expired inventory or removed lab also retires the window. Ordinary portable Firefox continues to use its own existing profile and proxy settings.

Choosing a saved name starts an independent tunnel when opening the app, even
if ordinary Firefox is closed. The final SSH host must reach the lab address.
The picker receives only names and IDs. Changing the selected proxy closes
the app and its private tunnel. Tunnel failure closes that app. Refresh and
open it again to retry. A missing or changed definition needs reselection.
No reader token is passed to SSH. Named sessions enforce advertised HTTPS
names in the native proxy service and block other destinations.

With an external proxy the managed profile uses the fork's exact `network.host_overrides` entries with normal certificate verification and a local PAC that selects the configured SOCKS5 proxy for advertised HTTPS names. Other names are refused. There is no direct route in the PAC. The native SOCKS5 implementation sends the advertised numeric IPv4 address while retaining the application hostname for TLS and HTTP. The default secure mapping contains no certificate exception. The optional `--lab-ca` file adds trust to both the picker’s HTTPS client
for the Directory and the temporary app profile’s NSS database. Supply only
a public CA certificate you trust for both. The launcher leaves system trust
and the ordinary portable profile unchanged. This desktop launcher supports the packaged Linux fork and a SOCKS5 endpoint that accepts unauthenticated client connections, such as a local SSH dynamic forward.

In these temporary profiles Tools → Host Overrides shows the current routes
and prevents changes. Disconnect in the picker before returning to your
ordinary portable profile. The picker is a desktop convenience, not a
system-wide network security boundary.


## Passwords and menu settings

Select the saved **name** in the picker. The default External option requires
a separate listener. Named routes check the lab address on port 443 through
the selected tunnel before launching. An SSH password prompt identifies the
hop. The in-browser picker can use local Firefox Passwords. The independent
launcher uses its own temporary profile and prompts separately. A reader
token only authenticates with the Directory.

The menu uses a privileged dialog and private pipes to the packaged Python
helper. It has the same defaults as the CLI. For a trusted private installation
set string preferences `cambrian.directory.origin` (HTTPS origin),
`cambrian.directory.ca` (absolute public PEM path) or
`cambrian.directory.socks5` (external host and port). Close and reopen the
picker to read changes. Reset these preferences to return to defaults.
If the helper cannot start, check the full extracted package and Python
installation. The launcher remains available independently.

The portable launcher and picker are maintained under
`cambrian/desktop/src/features/launcher/` and
`cambrian/desktop/src/features/lab-directory/`. Staging installs
`directory/picker.py` beside its assets and SSH helpers. Run
`python3 cambrian/desktop/tests/unit/test_directory_picker.py` in the
checkout before testing the [extracted browser](../../tests/README.md).

Both windows serialize inventory requests and disable the controls until a
response or error arrives. Try an invalid reader and then reconnect to check
that the form becomes usable again. Rebuild Firefox after changing picker
assets so the menu uses the same revision as the portable launcher.

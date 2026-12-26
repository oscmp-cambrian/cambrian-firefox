# Directory lab picker

Start the portable desktop package with `./firefox --lab-directory`. The picker uses Python 3.9 or later and opens in Firefox. Choose a saved [SSH connection](ssh-proxy.md) after connecting to the Directory, or start an external SOCKS5 proxy. The default external endpoint is `127.0.0.1:1080`. In the Directory website, sign in and generate a **reader token** under Account. Paste it into the picker, connect, select a lab and open an application. Closing the picker or disconnecting closes the managed application window.

For a private installation, pass an explicit HTTPS origin and the SOCKS5 endpoint reachable on your desktop. If your lab has a private CA, supply its public PEM certificate and install NSS `certutil` on the desktop:

```sh
./firefox --lab-directory --directory-origin https://directory.example.test \
  --socks5 127.0.0.1:1080 --lab-ca /path/to/lab-public-ca.pem
```

The picker reads only `GET /api/v1/labs` at the configured origin. The session holds the token in memory, refuses redirects and discards it after an authentication rejection. A private loopback control endpoint accepts commands only from its own origin with a per-launch capability. The startup file and runtime profiles are private to the desktop user. The picker lists awaiting and stale labs; a current, nonempty inventory is required to open an app. It refreshes before each launch and periodically while open. A short Directory outage closes an active session; use Refresh to retry.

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

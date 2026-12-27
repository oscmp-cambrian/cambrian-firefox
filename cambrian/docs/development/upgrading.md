# Preserving CambrianFirefox across Mozilla releases

Use this procedure for a release update, an upstream merge or a rebase.
Begin with the [fork map](../fork-changes.md), the [current user guide](../../README.md)
and the [test guide](../../tests/README.md). The last recorded upstream base is
`FIREFOX_162_0_1_RELEASE` at `ce6adfe35a9021167733ceda961c17a59df8928b`.

## Establish the two comparisons

1. Record the exact fork commit before the port, its Mozilla tag and SHA,
   and the proposed tag and peeled SHA from Mozilla. Check the remote URLs.
   In some checkouts `origin` points to Mozilla. Use the Cambrian remote
   for the fork and a verified Mozilla remote for the release.
2. Keep the previous archive, checksum, manifest and evidence. Exit Firefox
   before taking a private, separate profile backup. Use a fresh
   `XDG_STATE_HOME` and synthetic lab data for the candidate. Never commit a
   profile or reader token. Use a separate worktree for the port.
3. Fetch the specific refs needed for each snapshot. Set `OLD_UPSTREAM`,
   `OLD_FORK`, `NEW_UPSTREAM` and `CANDIDATE` to the verified commit IDs.
   Record the first diff before editing, then repeat the comparison after
   resolving conflicts and before handoff.

```sh
evidence=$(mktemp -d)
git diff --name-status --no-renames "$OLD_UPSTREAM" "$OLD_FORK" > "$evidence/before"
git diff --name-status --no-renames "$NEW_UPSTREAM" "$CANDIDATE" > "$evidence/after"
diff -u "$evidence/before" "$evidence/after"
git diff --check "$NEW_UPSTREAM" "$CANDIDATE"
git diff "$OLD_FORK" "$CANDIDATE" -- AGENTS.md cambrian Jenkinsfile Jenkinsfile.build-image
```

Exit 1 from the inventory comparison means paths changed. Investigate each
difference, including disappeared tests, moved hooks and generated locks.
Review the patches for retained paths too. An unchanged filename cannot
establish equivalence. Compare each side with its own upstream release to
separate fork changes from unrelated Mozilla churn.

## Required preservation inventory

Copy the table into the upgrade record. Add rows for every new customization
and any unmatched paths. For **each** row give the old and new code locations,
decision (retained, adapted, provided upstream, or approved retirement),
rationale, reproducer, observed result and evidence reference. Record failures
and missing coverage. Obtain explicit approval for feature removal or reduced
guarantees. If upstream supplies equivalent behavior, show it with a test.

| Area to preserve | Implementation to inspect | Required evidence |
| --- | --- | --- |
| Portable Linux browser | `cambrian/desktop/src/features/launcher/firefox`, `cambrian/scripts/{setup,build,release}/`, `cambrian/deploy/desktop/` | Test paths with spaces, refused profile arguments, private isolated profile, update and default-browser policies, version, provenance, docs and fixture contents. Extract the actual archive and run the launcher. |
| Mapping and DNS | `StaticPrefList.yaml`, `netwerk/base/HostOverride.*`, `netwerk/dns/`, DNS IDL | Exercise valid and malformed lists, duplicates, precedence, onion protection, ordinary hosts, synthetic A records and suppression of real lookups. |
| HTTP identity and cache | `netwerk/protocol/http/`, alternate services, connection identities, pooling and invalidation | Verify Host, origin, SNI, cookies, H2 isolation, WS/WSS, no alternate routes or forward proxy bypass, cache-only read and reload after an edit. |
| TLS trust | `security/manager/ssl/`, socket snapshot, verification, peer address, session keys | Verify normal rejection, explicit matching exception, HSTS and pinning guards, removal, changed peer, resumed sessions and private-cache isolation. Keep certificate verification enabled in the harness. |
| Host Overrides UI | `browser/base/content/`, menu, indicator, manager, jar registration, URL bar CSS | Test selected tab and warnings, drafts, keyboard use, cancellation, reset, locked and stale state, endpoint consent, restart and unrelated profiles. |
| SOCKS | `netwerk/socket/nsSOCKSIOLayer.cpp`, HTTP channel partition handling | Run SOCKS4 and SOCKS5 with both DNS choices, IPv6 proxy and PAC. Confirm numeric target, original port and hostname, HSTS and no direct retry on proxy failure. |
| Lab Directory | Launcher, `cambrian/desktop/src/features/lab-directory/`, managed manager state | Test reader rejection, expiry, refresh, removal, private CA, isolated temporary profiles, same-host lab switch, read-only mapping and proxy refusal. Use synthetic identities. |
| Development dependencies | Independent npm locks, pnpm inputs and offline `third_party/node` snapshot | Check compatibility and offline contents per the [dependency notes](../fork-changes.md#node-tooling-dependency-updates). Review residual audit findings. |
| Delivery | Both Jenkinsfiles, `cambrian/scripts/`, `cambrian/deploy/`, pinned builder and package verifier | Verify documentation rejection, fingerprint mismatch, job guards, explicit lab overrides, digest, archive and reports per the [Jenkins guide](../jenkins-builds.md). |
| Maintenance | Root `AGENTS.md`, README links, `cambrian/docs/`, test instructions and checks | Preserve Mozilla instructions and Cambrian rules. Run the gate on the full change and the documentation tests. Validate every changed guide against the actual feature. |

## Qualify and record

- Update version and upstream pins together. Inspect `browser/config/version*.txt`,
  `cambrian/scripts/release/stage_package.py`, archive names, configs, CI build and validation
  scripts, docs and test expectations. Rebuild the builder when its inputs change.
  Recheck the native code path on the new release. For example, Firefox 162
  removed the old socket process. Record replacement coverage explicitly.
- Stage reviewed changes and run `bash cambrian/scripts/validation/check-docs.sh --base "$OLD_FORK"`
  and `python3 cambrian/tests/contracts/test_docs.py`. After committing, verify the clean
  candidate, run the native and packaged matrix and the required Jenkins checks.
  Inspect the reports, including negative controls. Never convert unavailable
  tests into passes.
- Add a versioned validation page under `cambrian/docs/testing/` and link it from the
  map. Include date, old and new pins, inventory decisions, tested revision,
  platform, compiler configuration, BuildID, jobs, builder digest, archive
  name and SHA-256, commands, results, warnings and outstanding checks. Refer
  to the [162 record](../testing/firefox-162-validation.md) for provenance. Keep old
  records separate. Put later results under the exact revision tested.
- Leave the upgrade unready until all required rows are accounted for. For
  rollback, close the candidate and restore the verified prior archive with a
  copy of its untouched profile backup. Do not run an older browser on the
  upgraded profile or disable downgrade protection.

## Additional inventory after the first 162 package

Review the [site audio](../features/site-mute.md) hooks in tabbrowser, both tab context
menu layouts and the main popup set, sessionstore fields, native media
controller and tests. Recheck noopener and initial-window ownership and
private-window cleanup after any window-opening or session change.

Preserve [named proxy](../features/ssh-proxy.md) panel and editor packaging, the
customizableui and base manifests, nsProtocolProxyService resolution and
direct-path guards, private socket handling, Host Overrides, directory/tunnel.py,
ssh and picker assets. Check that the new platform can still open Unix SOCKS
targets and that default-branch sockets cannot survive restart. Rebuild the
SSH image layer for security updates, verify dependencies and notices in the
archive and run the isolated SSH and Directory checks before switching builds.

### Password and descendant checks

Preserve both local-only SSH filters in services/sync/modules/engines/passwords.sys.mjs
and third_party/application-services/components/logins/src/sync/engine.rs.
Check outgoing records with a disposable login store before trusting a new
storage engine. Keep the askpass executable, prompt transport, editor and
More tools picker together. Exercise both picker entry points, SSH relay and
destination authentication, cancellation, reachability and the Firefox Passwords UI.

Check the browser link context menu, URI loading window options, drag origin,
manual mute copies and per-tab rule exceptions in SessionStore. Repeat the
cross-site right-click and dual mute cases before release.

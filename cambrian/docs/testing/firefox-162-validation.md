# Firefox 162.0.1 validation history

These results belong to the December 21, 2026 builds below. They describe
Linux x86-64 headless runs on the parent networking path. Mozilla removed the
separate socket process in this release. The two legacy modes in the
[157 record](host-overrides-validation.md) were not run on 162.

Both builds used Mozilla tag `FIREFOX_162_0_1_RELEASE` at
`ce6adfe35a9021167733ceda961c17a59df8928b`, Ubuntu 24.04, Clang 22.1.8 and
Rust 1.100.1. The checksums below are for the **outer portable archives**.
The manifest inside each archive also identifies the native Mach package,
compiler settings and exact fork revision.

## Stable port and manager

[PR #14](https://github.com/oscmp-cambrian/cambrian-firefox/pull/14) records
the local build of `2d955ebc4aedf12ee112539f8d490bd09317db8c`, BuildID
`20261221102619`, using `cambrian/mozconfig.host-overrides-tests`.

- Archive `CambrianFirefox-162.0.1-ubuntu.tar.xz`
- SHA-256 `6d20234748256bf9a45c460880f67a2c3060920dddcaa4f86c89628f729d1236`
- Passed 54 DNS assertions, two HostOverride GTests, 153 TLS resumption
  assertions, 16 private cache assertions and 36 manager assertions.
- The browser passed 34 direct checks with `acceptInsecureCerts=false`.
  After a manager edit, the indicator showed the new destination. A cache-only
  read returned the original address, then reload reached the new one. Restart
  preserved the mapping without changing an unrelated profile. The extracted
  package repeated the restart and 34 direct checks and passed launcher isolation.
- Root install with scripts disabled, glob compatibility, targeted ESLint and
  upstream-relative whitespace checks passed. The historical root audit
  excluding optional dependencies reported six high and three moderate findings.
  The screenshot run logged Remote Settings shutdown errors.

## Integrated SOCKS, Directory and Jenkins build

[PR #15](https://github.com/oscmp-cambrian/cambrian-firefox/pull/15) records
the combined build. Jenkins links require access to the lab and are subject
to artifact retention.

| Evidence | Value |
| --- | --- |
| [firefox-162-builder #2](https://jenkins.cambrian.test/job/firefox-162-builder/2/) | Source `63977c5ce9df2a5c0e80a9832a76ea6fd9f3630e` |
| Builder | `registry.cambrian.test/cambrian/cambrian-firefox-builder@sha256:1e498c543f54ce76e072bd2a88b9ef17a88cd692404c611da4deea8e50955b82` |
| [firefox-162-native #3](https://jenkins.cambrian.test/job/firefox-162-native/3/) | Source `febf70e797ec3693cd9760c423702796c0727c9d`, BuildID `20261221184453`, three compiler jobs |
| [Archive](https://jenkins.cambrian.test/job/firefox-162-native/3/artifact/artifacts/CambrianFirefox-162.0.1-febf70e797ec-linux-x86_64.tar.xz) | `CambrianFirefox-162.0.1-febf70e797ec-linux-x86_64.tar.xz` |
| SHA-256 | `dc4ee3ca581b9ef00a9a809804a02a4de5778729c6d9b5f0b10ba20f17b208a0` |

Both first runs registered parameters. Native #2 failed before compilation
when Mach tried to rename a virtual environment across image layers. Native
#3 used a fresh tmpfs for those environments and passed the builder input check.
The merge `85eeea31c44d3097e5f40a3f1909cdb4d5acbb10` and the tested source
share Git tree `4300c99133f3f711408e66fb266cc7c26ebda081`. The archive records
the tested source, and the merge did not receive a separate build here.

- Launcher, builder and picker unit checks passed. Native results were 54 DNS,
  153 TLS resumption, 16 private cache and 39 manager assertions plus two
  HostOverride GTests.
- All 250 packaged network checks passed with `acceptInsecureCerts=false`.
  `direct.json` contains 34. Each of `socks4-local.json`, `socks4-remote.json`,
  `socks5-local.json`, `socks5-remote.json`, `ipv6.json` and `pac.json` contains
  36. IPv6 refers to the proxy endpoint. Mapped destinations remain IPv4.
- The package also passed restart, launcher isolation, lab switching with
  overlapping names, removal and proxy refusal checks. The extracted manifest
  and downloaded checksum matched. Retain `build.json`, `builder.json`,
  `package-manifest.json`, `build.log`, network reports, Mozilla logs,
  screenshot and archive checksum with the build.
- A separate headless run used Directory revision
  `b711cfc6a4e82709ef3142772d247aa5b1c2e2f3` and lab snapshot writer
  `1a03cb2ffc43f17a2638eb5549af8c21bc19a3a1`. Two synthetic labs in a
  loopback TLS fixture received distinct numeric routes and the expected Host
  and SNI. Cookies and reader credentials did not cross into the other app.
  Removal and reader revocation ended the session. No live account was used.

## Limits and reproduction

The containers logged user-namespace probe warnings. The integrated run also
logged graphics and unrelated background-service failures. Neither run
established desktop sandbox coverage or interactive appearance. Neither
tested later maintenance changes. Follow the [test guide](../../tests/README.md)
and [Jenkins guide](../jenkins-builds.md) for new evidence, keeping any skipped,
failed or pending checks visible.

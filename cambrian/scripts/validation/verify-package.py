#!/usr/bin/env python3
"""Run the shipped fixtures against the exact packaged browser."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

bundle = Path(sys.argv[1]).resolve()
binary = bundle / "app/firefox"
artifacts = Path(os.environ.get("CAMBRIAN_EVIDENCE", "/build/artifacts")).resolve()
artifacts.mkdir(parents=True, exist_ok=True)
manifest = json.loads((bundle / "manifest.json").read_text())
revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
if manifest["source_revision"] != revision or manifest["version"] != "162.0.1":
    raise SystemExit("Package does not match this Firefox checkout")


def fixture(name, *args):
    return [sys.executable, str(bundle / "tests" / name), "--firefox", str(binary), *args]


cases = {"direct": []}
for version in ("4", "5"):
    for dns in ("local", "remote"):
        args = ["--socks-version", version]
        if dns == "remote":
            args.append("--socks-remote-dns")
        cases[f"socks{version}-{dns}"] = args
cases["ipv6"] = [*cases["socks5-remote"], "--socks-proxy-host", "::1"]
cases["pac"] = [*cases["socks5-remote"], "--socks-pac"]
failed = []
for name, args in cases.items():
    report = artifacts / f"{name}.json"
    with (artifacts / f"{name}.log").open("w") as log:
        cmd = fixture("host_overrides_browser.py", "--socket-process", "parent", "--report", str(report), *args)
        result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=240)
    if result.returncode or not json.loads(report.read_text())["passed"]:
        failed.append(name)
    print(name, "failed" if name in failed else "passed", flush=True)

for name in ("manager_profile.py", "directory_browser.py", "site_mute_browser.py", "ssh_browser.py"):
    if subprocess.run(fixture(name), timeout=180).returncode:
        failed.append(name)
page = artifacts / "package-check.html"
page.write_text("<!doctype html><title>Cambrian Firefox package</title><h1>Portable package works</h1>")
with tempfile.TemporaryDirectory() as state:
    subprocess.run([str(bundle / "firefox"), "--headless", "--screenshot",
                    str(artifacts / "package.png"), page.as_uri()], check=True,
                   timeout=120, env={**os.environ, "XDG_STATE_HOME": state})
    profile = Path(state) / "cambrian-firefox/profile"
    if profile.stat().st_mode & 0o777 != 0o700 or not (profile / "prefs.js").is_file():
        failed.append("launcher profile")
if failed:
    raise SystemExit(f"Failed package checks: {', '.join(failed)}")

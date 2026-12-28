"""Exercise portable staging with a stand-in native package on an Ubuntu builder."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "cambrian"


class PortablePackage(unittest.TestCase):
    def test_staged_layout(self):
        with tempfile.TemporaryDirectory(prefix="desktop staging ") as tmp:
            root = Path(tmp)
            native = root / "firefox"
            native.mkdir()
            binary = native / "firefox"
            binary.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            binary.chmod(0o755)
            src, dest = root / "native.tar", root / "portable.tar.xz"
            command = [sys.executable, APP / "scripts/release/stage_package.py", src, dest,
                       "--source-root", ROOT, "--objdir", root / "obj",
                       "--mozconfig", APP / "deploy/desktop/mozconfig"]
            for version in ("161.0", "162.0.1"):
                (native / "application.ini").write_text(f"[App]\nVersion={version}\n")
                with tarfile.open(src, "w") as tar:
                    tar.add(native, arcname="firefox")
                result = subprocess.run(command, text=True, capture_output=True)
                if version == "161.0":
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("not version 162.0.1", result.stderr)
                    self.assertFalse(dest.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
            with tarfile.open(dest) as tar:
                tar.extractall(root, filter="data")
            bundle = root / "cambrian-firefox"
            manifest = json.loads((bundle / "manifest.json").read_text())
            revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
            self.assertEqual(manifest["source_revision"], revision)
            self.assertEqual(manifest["native_package_sha256"], hashlib.sha256(src.read_bytes()).hexdigest())
            self.assertIn("directory/ssh.bin", manifest["ssh_runtime"])
            for path, item in manifest["ssh_runtime"].items():
                self.assertEqual(hashlib.sha256((bundle / path).read_bytes()).hexdigest(), item["sha256"])
            for path in ("tests/directory_browser.py", "tests/local_server.js",
                         "docs/features/lab-directory.md", "docs/fork-changes.md",
                         "directory/picker.js", "directory/tunnel.py"):
                self.assertTrue((bundle / path).is_file(), path)
            self.assertFalse((bundle / "tests/contracts").exists())
            self.assertFalse((bundle / "scripts").exists())
            for name in ("firefox", "cambrian-firefox"):
                launcher = bundle / name
                args = subprocess.check_output([launcher, "--headless", "about:blank"], text=True,
                                               env=dict(os.environ, XDG_STATE_HOME=str(root / "state")))
                self.assertEqual(args.splitlines(), ["--no-remote", "--profile",
                                 str(root / "state/cambrian-firefox/profile"), "--headless", "about:blank"])
                subprocess.run([launcher, "--lab-directory", "--help"], check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    unittest.main()

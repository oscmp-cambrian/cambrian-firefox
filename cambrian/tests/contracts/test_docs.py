"""Exercise the same documentation gate as the worker without a network or Firefox."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
CHECK = "cambrian/scripts/validation/check-docs.sh"
README = "cambrian/README.md"
MAP = "cambrian/docs/fork-changes.md"
TESTS = "cambrian/tests/README.md"
HOSTS = "cambrian/docs/features/host-overrides.md"
PICKER = "cambrian/docs/features/lab-directory.md"
CI = "cambrian/docs/jenkins-builds.md"
UPGRADE = "cambrian/docs/development/upgrading.md"


class Documentation(unittest.TestCase):
    def test_relative_links_and_sections(self):
        for page in (ROOT / "cambrian").rglob("*.md"):
            for link in re.findall(r"\]\(([^)]+)\)", page.read_text()):
                if "://" in link:
                    continue
                with self.subTest(page=page, link=link):
                    name, _, section = link.partition("#")
                    target = (page.parent / name).resolve() if name else page
                    self.assertTrue(target.is_file(), link)
                    if section:
                        headings = re.findall(r"^#+ (.+)$", target.read_text(), re.M)
                        self.assertIn(section, [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                                                for h in headings])


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "fixture with spaces"
        self.repo.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="file", GIT_AUTHOR_NAME="Codex", GIT_COMMITTER_NAME="Codex",
                        GIT_AUTHOR_EMAIL="codex@oscmp.com", GIT_COMMITTER_EMAIL="codex@oscmp.com")
        for path in [ROOT / "AGENTS.md", ROOT / CHECK, *(ROOT / "cambrian").rglob("*.md")]:
            dest = self.repo / path.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
        self.git("init", "-q", "-b", "master")
        self.git("config", "uploadpack.allowFilter", "true")
        self.edit("netwerk/example.cpp")
        self.commit()
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, text=True).strip()

    def edit(self, *paths, text="A real change\n"):
        for path in paths:
            file = self.repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("a") as out:
                out.write(text)
        self.git("add", "-A")

    def commit(self):
        self.git("commit", "-qm", "Fixture revision")

    def check(self, *missing, args=None, cwd=None):
        command = ["bash", CHECK, *(args or ["--base", self.base])]
        result = subprocess.run(command, cwd=cwd or self.repo, env=self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if missing:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            for path in missing:
                self.assertIn(path, result.stdout)
        else:
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_docs_only_and_snapshot(self):
        self.edit(HOSTS)
        self.check()
        self.check(args=["--snapshot"])
        (self.repo / MAP).unlink()
        self.check(MAP, args=["--snapshot"])

    def test_arbitrary_new_code_requires_both_guides(self):
        self.edit("new feature/source.cpp")
        self.check(README, MAP)
        self.edit(MAP)
        self.edit(README, text="   ")
        self.check(README)
        self.edit(README)
        self.check()

    def test_site_and_ssh_guides(self):
        self.edit("browser/components/tabbrowser/SiteMute.sys.mjs",
                  "cambrian/desktop/src/features/lab-directory/tunnel.py", README, MAP, PICKER)
        guides = ["cambrian/docs/features/site-mute.md", "cambrian/docs/features/ssh-proxy.md"]
        self.check(*guides)
        self.edit(*guides)
        self.check()

    def test_directory_and_login_paths(self):
        self.edit("browser/base/content/labDirectory.xhtml",
                  "browser/modules/URILoadingHelper.sys.mjs",
                  "third_party/application-services/components/logins/src/sync/engine.rs",
                  README, MAP)
        guides = [PICKER, "cambrian/docs/features/ssh-proxy.md", "cambrian/docs/features/site-mute.md"]
        self.check(*guides)
        self.edit(*guides)
        self.check()

    def test_deletion_and_multiple_topics(self):
        self.git("rm", "-q", "netwerk/example.cpp")
        self.edit("cambrian/desktop/src/features/lab-directory/picker.js", "Jenkinsfile", "browser/config/version.txt", README, MAP)
        self.check(HOSTS, PICKER, CI, UPGRADE)
        self.edit(HOSTS, PICKER, CI, UPGRADE)
        self.check()

    def test_test_guides_and_instructions(self):
        self.edit("netwerk/test/unit/new.js", HOSTS, README, MAP)
        self.check(TESTS)
        self.edit(TESTS)
        self.check()
        (self.repo / "AGENTS.md").write_text("# Upstream only\n")
        self.git("add", "AGENTS.md")
        self.check("AGENTS.md")

    def test_wrappers_stop_before_mach(self):
        self.edit("new feature/source.cpp")
        for script in ("cambrian/scripts/build/build.sh", "cambrian/scripts/release/package.sh",
                       "cambrian/build.sh", "cambrian/package.sh"):
            (self.repo / script).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / script, self.repo / script)
            result = subprocess.run(["bash", script], cwd=self.repo,
                                    env=dict(self.env, CAMBRIAN_DOCS_BASE=self.base),
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(README, result.stderr)
            self.assertNotIn("./mach", result.stderr)

    def test_desktop_and_builder_moves_require_topic_guides(self):
        self.edit("cambrian/desktop/tests/integration/directory_browser.py",
                  "cambrian/deploy/docker/Dockerfile.ssh",
                  "cambrian/scripts/validation/verify-package.py", README, MAP)
        missing = [PICKER, CI, TESTS, "cambrian/docs/features/ssh-proxy.md"]
        self.check(*missing)
        self.edit(*missing)
        self.check()

    def test_invalid_base_fails(self):
        self.check("revision", args=["--base", "missing-revision"])

    def worker(self, branch):
        worker = self.repo.parent / branch
        self.git("clone", "-q", "--sparse", "--depth=1", "-b", branch, self.repo.as_uri(), str(worker))
        self.git("-C", str(worker), "sparse-checkout", "set", "--no-cone", "/cambrian/", "/Jenkinsfile*")
        self.assertFalse((worker / "AGENTS.md").exists())
        return worker

    def test_shallow_feature_includes_earlier_commits_outside_sparse_checkout(self):
        self.git("checkout", "-qb", "feature")
        self.edit("netwerk/example.cpp")
        self.commit()
        self.edit(README, MAP)
        self.commit()
        self.check(HOSTS, args=["--jenkins"], cwd=self.worker("feature"))
        self.edit(HOSTS)
        self.commit()
        self.git("branch", "complete")
        self.check(args=["--jenkins"], cwd=self.worker("complete"))

    def test_shallow_master_uses_first_parent(self):
        self.edit("netwerk/example.cpp")
        self.commit()
        self.check(README, MAP, HOSTS, args=["--jenkins"], cwd=self.worker("master"))


if __name__ == "__main__":
    unittest.main()

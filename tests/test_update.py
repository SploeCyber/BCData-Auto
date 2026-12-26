import io
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import update as u


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.meta = self.root / "metadata.json"
        self.checks = self.root / "checksums.json"
        self.meta.write_bytes(u.METADATA_FILE.read_bytes())
        self.checks.write_bytes(u.CHECKS.read_bytes())
        for key, value in dict(OUT_DIR=self.root, METADATA_FILE=self.meta, CHECKS=self.checks).items():
            fixture = patch.object(u, key, value)
            fixture.start()
            self.addCleanup(fixture.stop)

    def test_no_update(self):
        with patch("sys.argv", ["update.py", "--regions", "en"]), patch.object(
                u, "latest_version", return_value="16.0.1"), patch.object(u, "download_apk") as dl:
            u.main()
            dl.assert_not_called()

    def test_archive(self):
        dest = self.root / "data"
        dest.mkdir()
        (dest / "test.csv").write_text("hello")
        tar = u.pack_tar("en", "1", dest)
        info = u.inspect_archive(tar)
        self.assertEqual(info["files"], 1)
        self.assertEqual(u.inspect_archive(u.pack_tar("en", "1", dest)), info)

    def test_resume(self):
        with patch.object(u, "run_out", side_effect=['[{"tagName":"t"}]', '{"assets":[{"name":"file"}]}']), patch.object(u, "run") as call:
            u.publish("t", {"en": self.root / "file"}, "head")
            call.assert_not_called()

    def publish(self, version, corrupt=False):
        (self.root / "plan.json").write_text(json.dumps({"en": version}))
        dest = self.root / "data"
        dest.mkdir()
        (dest / "test.csv").write_text("hello")
        tar = u.pack_tar("en", version, dest)
        def response(*args, **kwargs):
            r = io.BytesIO(b"bad" if corrupt else tar.read_bytes())
            r.status = 200
            return r
        with patch("sys.argv", ["update.py", "--publish"]), patch.object(u, "publish") as upload, patch.object(
                u, "git_commit_push"), patch("urllib.request.urlopen", response), patch("time.sleep"):
            u.main()
            return upload

    def test_new(self):
        self.publish("99.0.0").assert_called_once()
        self.assertEqual(json.loads(self.meta.read_text())["versions"]["en"]["99.0.0"],
                         "v99.0.0-en/en-99.0.0.tar.xz")

    def test_shared_tag(self):
        before = json.loads(self.meta.read_text())
        self.publish("15.7.0").assert_not_called()
        self.assertEqual(before, json.loads(self.meta.read_text()))

    def test_corrupt(self):
        before = [p.read_bytes() for p in (self.meta, self.checks)]
        with self.assertRaises(ValueError):
            self.publish("99.0.0", True)
        self.assertEqual(before, [p.read_bytes() for p in (self.meta, self.checks)])

    def test_git_push_only_indexes(self):
        import subprocess
        bare = self.root / "remote.git"
        repo = self.root / "local"

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

        git("init", "--bare", "-b", "main", str(bare))
        git("clone", str(bare), str(repo))
        git("-C", str(repo), "config", "user.name", "Test")
        git("-C", str(repo), "config", "user.email", "test@example.invalid")
        for name in ("metadata.json", "checksums.json", "unrelated"):
            (repo / name).write_text("{}")
        git("-C", str(repo), "add", ".")
        git("-C", str(repo), "commit", "-m", "init")
        for name in ("metadata.json", "checksums.json", "unrelated"):
            (repo / name).write_text('{"en": {}}')
        git("-C", str(repo), "add", "unrelated")
        with patch.object(u, "ROOT", repo):
            u.git_commit_push("update")
        paths = git("-C", str(bare), "diff", "--name-only", "HEAD~", "HEAD")
        self.assertEqual(paths.splitlines(), ["checksums.json", "metadata.json"])

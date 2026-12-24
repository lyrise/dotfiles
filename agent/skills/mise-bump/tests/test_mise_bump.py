import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

SKILL = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bump", SKILL / "scripts/mise-bump.py")
bump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bump)


class BumpTests(unittest.TestCase):
    def setUp(self):
        base = Path(os.environ.get("AGENT_TEMP_DIR") or "/tmp")
        base.mkdir(parents=True, exist_ok=True)
        scratch = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.folder = self.root / bump.REL
        shutil.copytree(SKILL.parents[2] / bump.REL, self.folder)
        self.specs = bump.read_config(self.folder)
        self.versions, self.files = bump.inspect_lock(self.folder, self.specs)

    def test_preserve_options_and_comments(self):
        original = (self.folder / "config.toml").read_text()
        target = dict.fromkeys(bump.PINS, "99.1.2")
        text = bump.rewrite(original, self.specs, target)
        self.assertIn('allow_builds = ["@opencode/cli"]', text)
        self.assertEqual(text.count("99.1.2"), len(bump.PINS))
        self.assertEqual([s for s in text.splitlines() if s.startswith("#")],
                         [s for s in original.splitlines() if s.startswith("#")])

    def test_unmapped(self):
        with (self.folder / "config.toml").open("a") as stream:
            stream.write('\nnew = "latest"\n')
        with self.assertRaisesRegex(bump.Error, "UNMAPPED"):
            bump.read_config(self.folder)

    def test_corrupt_graph(self):
        for file in self.files:
            if file.name in {"uv.lock", "aube-lock.yaml"}:
                path = self.folder / file
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                with self.assertRaisesRegex(bump.Error, "digest"):
                    bump.inspect_lock(self.folder, self.specs)
                path.write_bytes(original)

    def test_missing_platform(self):
        path = self.folder / "mise.lock"
        path.write_text(path.read_text().replace("platforms.linux-x64", "platforms.other", 1))
        with self.assertRaisesRegex(bump.Error, "linux-x64"):
            bump.inspect_lock(self.folder, self.specs)

    def test_reject_escape(self):
        path = self.folder / "mise.lock"
        path.write_text(path.read_text().replace('path = "locks/', 'path = "../locks/', 1))
        with self.assertRaises(bump.Error):
            bump.inspect_lock(self.folder, self.specs)
        (self.folder / "locks/external").symlink_to(self.root)
        with self.assertRaisesRegex(bump.Error, "unsafe"):
            bump.validate_path(self.folder)

    def test_publish_removes_only_replaced_files(self):
        dest = self.root / "destination"
        shutil.copytree(self.folder, dest)
        old = {path for path in self.files if "npm-openai-codex" in path.parts}
        self.assertEqual(len(old), 2)
        new = set()
        for path in old:
            updated = path.parent.parent / "99.1.2" / path.name
            (self.folder / updated).parent.mkdir(exist_ok=True)
            shutil.copyfile(self.folder / path, self.folder / updated)
            new.add(updated)
        unrelated = dest / "locks/keep"
        unrelated.write_text("preserve")
        expected = (self.files - old) | new
        bump.publish(self.folder, dest, self.files, expected)
        self.assertTrue(all((dest / path).exists() for path in expected))
        self.assertFalse(any((dest / path).exists() for path in old))
        self.assertEqual(unrelated.read_text(), "preserve")
        before = {path: (dest / path).stat().st_mtime_ns for path in expected}
        bump.publish(self.folder, dest, expected, expected)
        self.assertEqual(before, {path: (dest / path).stat().st_mtime_ns for path in expected})

    def test_no_change(self):
        run = Mock()
        bump.update(self.root, self.folder, run, self.specs, self.versions, self.files, self.versions)
        run.assert_not_called()

    def test_failure_and_unstable(self):
        for version in ("0.0.1", "99.9.9-beta", "99.9.9", ""):
            with self.assertRaises(bump.Error):
                bump.candidates(Mock(return_value=version), {"node": "26"}, {"node": "26.0.0"})
        with self.assertRaisesRegex(bump.Error, "UNKNOWN"):
            bump.candidates(Mock(side_effect=bump.Error("UNKNOWN offline")), {"uv": "latest"},
                            {"uv": "1.0.0"})

    def test_isolation(self):
        with patch.dict(os.environ, {"MISE_CONFIG_DIR": "/host", "XDG_DATA_HOME": "/host",
                                     "NPM_CONFIG_PREFIX": "/host", "GITHUB_TOKEN": "private"}):
            with patch("shutil.which", return_value="/bin/echo"):
                env = bump.environment(self.root)
        self.assertEqual(env["HOME"], str(self.root))
        self.assertNotIn("/host", env.values())
        self.assertNotIn("GITHUB_TOKEN", env)

    def test_dirty_tree(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        with self.assertRaisesRegex(bump.Error, "existing changes"):
            bump.ensure_clean(self.root)


if __name__ == "__main__":
    unittest.main()

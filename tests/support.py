"""Exercise one copied skill at a time, with site packages and PYTHONPATH disabled."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("what-breaks", "pattern-miner", "team-memory", "marketing-angles")


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo = self.root / "toy checkout"
        self.repo.mkdir()
        self.install = self.root / "one skill" / self.name
        shutil.copytree(
            ROOT / "skills" / self.name,
            self.install,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        self.env = {
            k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))
        }
        self.env.update(
            HOME=str(self.root),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="Test",
            GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_NAME="Test",
            GIT_COMMITTER_EMAIL="test@example.invalid",
        )

    def cli(self, *args, fail=False, script=None):
        result = subprocess.run(
            [sys.executable, "-IBS", self.install / (script or self.script), *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=25,
        )
        self.assertEqual(result.returncode != 0, fail, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def git(self, *args):
        return subprocess.run(
            ["git", *args],
            cwd=self.repo,
            env=self.env,
            check=True,
            text=True,
            capture_output=True,
            timeout=20,
        ).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def write(self, rel, text):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def json_file(self, name, payload):
        path = self.root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

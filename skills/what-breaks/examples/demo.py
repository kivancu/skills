"""Reproduce the one-line status change and print a review in a disposable repo."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "shop"
        shutil.copytree(HERE / "shop", root)
        source = root / "checkout.py"
        current = source.read_text(encoding="utf-8")
        source.write_text(current.replace('"pending"', '"failed"'), encoding="utf-8")
        for args in (
            ["init", "-q"],
            ["add", "."],
            ["commit", "-qm", "Initial terminal states"],
        ):
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Demo",
                    "-c",
                    "user.email=demo@example.invalid",
                    "-c",
                    "core.hooksPath=" + os.devnull,
                    *args,
                ],
                check=True,
                cwd=root,
                env=env,
            )
        source.write_text(current, encoding="utf-8")
        subprocess.run(
            [
                sys.executable,
                "-IBS",
                HERE.parent / "scripts/impact.py",
                "scan",
                "--repo",
                root,
                "--base",
                "HEAD",
                "--format",
                "pr",
            ],
            check=True,
            cwd=root,
            env=env,
        )


if __name__ == "__main__":
    main()

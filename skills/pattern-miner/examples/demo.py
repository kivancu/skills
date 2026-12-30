"""Build a disposable repository with recurring fixes and run the bundled miner."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mine.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keyword", action="store_true", help="fix the same call by adding a keyword"
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json", "semgrep", "agents", "claude"),
        default="markdown",
    )
    args = parser.parse_args()
    # In a hook or worktree, inherited Git settings can redirect writes elsewhere.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)

        def git(*args):
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Demo",
                    "-c",
                    "user.email=demo@example.invalid",
                    "-c",
                    "commit.gpgSign=false",
                    "-c",
                    "core.hooksPath=/dev/null",
                    *args,
                ],
                cwd=folder,
                env=env,
                check=True,
                capture_output=True,
            )

        git("init", "-q")
        paths = [folder / f"{mode}.py" for mode in ("card", "bank", "wallet", "mobile")]
        for path in paths:
            path.write_text(
                "def send(client, request):\n    return client.charge(request)\n",
                encoding="utf-8",
            )
        git("add", ".")
        git("commit", "-qm", "Add four payment adapters")
        change = (
            "client.charge(request, idempotency_key=request.id)"
            if args.keyword
            else "client.charge_once(request)"
        )
        for path in paths[:3]:
            path.write_text(
                f"def send(client, request):\n    return {change}\n",
                encoding="utf-8",
            )
            git("commit", "-qam", f"fix: avoid duplicate {path.stem} requests")
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPT),
                "--repo",
                str(folder),
                "--only",
                "fix_commit_pattern",
                "--format",
                args.format,
            ],
            env=env,
            check=True,
        )


if __name__ == "__main__":
    main()

"""Replay a synthetic checkout review entirely inside a disposable local directory."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "skills"
MINER = SKILLS / "pattern-miner/scripts/mine.py"
MEMORY = SKILLS / "team-memory/scripts/memory.py"
IMPACT = SKILLS / "what-breaks/scripts/impact.py"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        repo = workspace / "shop"
        repo.mkdir()
        env = {
            k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))
        }
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def run(*args):
            return subprocess.run(
                args, cwd=repo, env=env, text=True, stdout=subprocess.PIPE, check=True
            ).stdout

        def git(*args):
            run(
                "git",
                "-c",
                "user.name=Example",
                "-c",
                "user.email=example@example.invalid",
                "-c",
                "core.hooksPath=" + os.devnull,
                *args,
            )

        def script(file, *args):
            return run(sys.executable, "-IBS", file, *args, "--repo", repo)

        def save(name, text):
            file = workspace / name
            file.write_text(text, encoding="utf-8")
            return file

        def adapter(name, *, fixed=False, pending=False):
            value = "pending" if pending else "failed"
            key = ", idempotency_key=order.id" if fixed else ""
            (repo / name).write_text(
                "def capture(client, order):\n"
                f"    ok = client.charge(order{key})\n"
                f'    return "paid" if ok else "{value}"\n',
                encoding="utf-8",
            )

        git("init", "-q")
        for name in ["web.py", "card.py", "wallet.py", "mobile.py"]:
            adapter(name)
        (repo / "receipt.py").write_text(
            "from mobile import capture\n"
            'LABELS = {"failed": "Retry", "paid": "Done"}\n'
            "def receipt(client, order):\n"
            "    return LABELS[capture(client, order)]\n",
            encoding="utf-8",
        )
        (repo / "test_receipt.py").write_text(
            "from receipt import receipt\n"
            "def test_receipt(client, order):\n"
            '    assert receipt(client, order) == "Done"\n',
            encoding="utf-8",
        )
        git("add", ".")
        git("commit", "-qm", "Introduce four adapters and a receipt")
        for name in ["web.py", "card.py", "wallet.py"]:
            adapter(name, fixed=True)
            git("commit", "-qam", f"fix: avoid duplicate charges in {name}")

        patterns = save(
            "patterns.json",
            script(MINER, "--only", "fix_commit_pattern", "--format", "json"),
        )
        draft = json.loads(
            script(
                MEMORY,
                "suggest",
                "--patterns",
                patterns,
                "--topics",
                "payments",
                "--id",
                "one-charge",
            )
        )
        # Simulate review of this synthetic record. Never accept drafts automatically in a project.
        draft.update(
            summary="Reuse an order key when charging.",
            body="After a timeout the first payment may still settle.",
            source="Example checkout review",
            decided_on="2026-06-15",
        )
        approved = save("approved.json", json.dumps(draft))
        script(MEMORY, "capture", "--input", approved, "--write")

        adapter("mobile.py", pending=True)
        impact = save("scan.json", script(IMPACT, "scan", "--base", "HEAD"))
        memory = save(
            "decisions.json", script(MEMORY, "diff", "--impact", impact, "--json")
        )
        # The earlier report established the rationale. Recheck the current callers.
        patterns = save(
            "current-patterns.json",
            script(
                MINER,
                "--only",
                "fix_commit_pattern",
                "--impact",
                impact,
                "--memory",
                memory,
                "--format",
                "json",
            ),
        )
        print(
            script(
                IMPACT,
                "scan",
                "--base",
                "HEAD",
                "--patterns",
                patterns,
                "--memory",
                memory,
                "--format",
                "pr",
            ),
            end="",
        )


if __name__ == "__main__":
    main()

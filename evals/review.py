"""Stage Claude's read-only model cases from the same fixtures as prepare.py."""

import json
from pathlib import Path
import shutil
import tempfile

from prepare import CASES, ROOT, prepare, put

SKILLS = ("what-breaks", "pattern-miner", "team-memory")
SCAFFOLD = """#!/usr/bin/env bash
set -eu
cp -R "$(dirname "$0")/files/." .
"""


def prompt(case, text, tag):
    put(
        case,
        "prompt.md",
        f"---\ntags: [{tag}]\nmax_turns: 24\ntimeout_seconds: 600\n"
        f"allowed_tools: [Read, Glob, Grep, Skill]\n---\n\n{text}\n",
    )


def stage(root):
    manifest = {
        "name": "review-tools",
        "version": "1.0.0",
        "description": "Local evaluation of repository review skills.",
        "author": {"name": "kivancu"},
    }
    put(root, ".claude-plugin/plugin.json", json.dumps(manifest))
    for name in ("README.md", "LICENSE"):
        shutil.copyfile(ROOT / name, root / name)
    for skill in SKILLS:
        shutil.copytree(
            ROOT / "skills" / skill,
            root / "skills" / skill,
            ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"),
        )
        case = root / "evals" / f"review-{skill}"
        with tempfile.TemporaryDirectory() as tmp:
            data = prepare(Path(tmp), skill, "baseline", "claude")
            shutil.copytree(
                data["cwd"], case / "files", ignore=shutil.ignore_patterns(".git")
            )
        prompt(case, data["prompt"], "review")
        put(
            case,
            "case.yaml",
            f'schema_version: "1.1"\nname: {case.name}\n'
            "context:\n  scaffold_script: place-files.sh\n",
        )
        put(case, "place-files.sh", SCAFFOLD)
        put(
            case,
            "graders/00-activation.md",
            "---\ntype: tool_used\ntool: Skill\n"
            rf"""input_match: '"skill"\s*:\s*"(?:[\w-]+:)?{skill}"'"""
            "\n---\n",
        )
        for index, check in enumerate(CASES[skill]["checks"], 1):
            put(
                case,
                f"graders/{index:02d}-answer.md",
                f"---\ntype: llm\nfocus: last_message\n---\n\n{check}\n",
            )

        control = root / "evals" / f"control-{skill}"
        prompt(control, CASES[skill]["near_miss"], "control")
        put(
            control,
            "graders/00-no-skill.md",
            "---\ntype: tool_used\ntool: Skill\nmin: 0\nmax: 0\narm: both\n---\n",
        )


if __name__ == "__main__":
    target = Path(tempfile.mkdtemp(prefix="review-tools-")).resolve()
    stage(target)
    print(target)

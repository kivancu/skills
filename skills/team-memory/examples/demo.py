"""Record and recall a decision in a temporary project, then remove the project."""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "memory.py"


def main():
    with tempfile.TemporaryDirectory() as root:
        for args in (
            ["capture", "--input", str(HERE / "decision.json"), "--write"],
            ["diff", "--paths", "src/checkout/receipt.py"],
            ["doctor"],
        ):
            subprocess.run(
                [sys.executable, "-B", str(SCRIPT), *args, "--repo", root], check=True
            )


if __name__ == "__main__":
    main()

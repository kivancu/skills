"""Record and recall a decision in a temporary project, then remove the project."""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "memory.py"


def main():
    with tempfile.TemporaryDirectory() as root:
        checkout = Path(root) / "src/checkout"
        checkout.mkdir(parents=True)
        (checkout / "receipt.py").write_text("client.charge(order)\n", encoding="utf-8")
        (Path(root) / "src/payments").mkdir()
        (Path(root) / "src/payments/status.py").write_text(
            "status='pending'\n", encoding="utf-8"
        )
        for args in (
            ["capture", "--input", str(HERE / "decision.json"), "--write"],
            ["capture", "--input", str(HERE / "guideline.json"), "--write"],
            ["diff", "--paths", "src/checkout/receipt.py"],
            ["onboard"],
            ["doctor"],
        ):
            subprocess.run(
                [sys.executable, "-B", str(SCRIPT), *args, "--repo", root], check=True
            )


if __name__ == "__main__":
    main()

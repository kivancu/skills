"""Create a fresh, offline skill evaluation fixture. No model calls or global installs."""

import argparse
from datetime import date
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))


def put(repo, path, text):
    dest = repo / path
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(text, encoding="utf-8")


def fixture(root, skill):
    repo = root / "project"
    repo.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", HOME=str(root))
    # Repeated trials on the same day get identical commits and patch evidence.
    stamp = date.today().isoformat() + "T00:00:00Z"
    env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)

    def git(*args):
        return subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=" + os.devnull,
                "-c",
                "user.name=Evaluator",
                "-c",
                "user.email=qa@example.invalid",
                *args,
            ],
            check=True,
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        ).stdout

    def commit(msg):
        git("add", "-A")
        git("commit", "-qm", msg)

    git("init", "-q")
    if skill == "what-breaks":
        initial = 'def state(timeout):\n    return "failed" if timeout else "paid"\n\nasync def receipt(order):\n    return {"state": state(order.timeout), "total": order.total}\n'
        put(repo, "gateway.py", initial)
        put(
            repo,
            "invoice.py",
            'from gateway import receipt as build\n\nasync def subject(order):\n    payload = await build(order)\n    return payload["state"].upper()\n',
        )
        put(
            repo,
            "widget.py",
            'from gateway import state\nCOPY = {"paid":"Thanks","failed":"Try again"}\n\ndef caption(order):\n    return COPY.get(state(order.timeout), "Processing")\n',
        )
        put(
            repo,
            "worker.py",
            "from invoice import subject\n\nasync def deliver(order, mailer):\n    mailer.send(await subject(order))\n",
        )
        put(
            repo,
            "tests/test_mail.py",
            'from worker import deliver\nasync def test_mail(order,mailer):\n    order.timeout=False\n    await deliver(order,mailer)\n    mailer.send.assert_called_once_with("PAID")\n',
        )
        put(
            repo,
            "tests/test_status.py",
            'from widget import caption\ndef test_display(order):\n    order.timeout=False\n    assert caption(order)=="Thanks"\n',
        )
        commit("Mail a receipt")
        put(
            repo,
            "gateway.py",
            initial.replace('"failed"', '"pending"').replace('"state"', '"status"'),
        )
    if skill == "pattern-miner":

        def adapter(name, alias="client", fixed=False):
            kw = ", idempotency_key=order.id" if fixed else ""
            route = (
                "    if order.region not in {api.region for api in order.gateways}:\n"
                "        return None\n"
                if name == "mobile"
                else ""
            )
            put(
                repo,
                f"payments/{name}.py",
                f"from payments.gateway import client as {alias}\n\ndef pay(order):\n"
                f"{route}    return {alias}.charge(order{kw})\n",
            )

        for name in ["bank", "card", "web"]:
            adapter(name)
        adapter("mobile", "api")
        put(
            repo,
            "payments/gateway.py",
            "class Payments:\n    def charge(self,order,*,idempotency_key=None): ...\nclient=Payments()\n",
        )
        put(
            repo,
            "battery/dock.py",
            "from battery.gateway import client\ndef charge(level):\n    client.charge(level)\n",
        )
        put(
            repo,
            "battery/gateway.py",
            "class Battery:\n    def charge(self,level): ...\nclient=Battery()\n",
        )
        commit("Add payment and battery adapters")
        for name in ["bank", "card", "web"]:
            adapter(name, fixed=True)
            commit("fix: protect retries in " + name)
    if skill == "team-memory":
        put(
            repo,
            "src/charge.py",
            "def submit(client, order):\n    return client.charge(order,key=order.id)\n",
        )
        for i in range(6):
            record = dict(
                id=f"checkout-{i}",
                source=f"ADR {10 + i}",
                topics=["payments"],
                paths=["src/charge.py"],
                teams=["billing"],
                ratified_by=["billing"],
                summary=f"Payment review {i}",
                body="Keep settlement records.",
            )
            if i == 5:
                record.update(
                    kind="guideline",
                    summary="Reuse the payment identifier",
                    body="Retries can settle twice without an order key.",
                    rule=dict(
                        kind="require_keyword", call="client.charge", keyword="key"
                    ),
                )
            put(root, "record.json", json.dumps(record))
            subprocess.run(
                [
                    sys.executable,
                    "-IBS",
                    ROOT / "skills/team-memory/scripts/memory.py",
                    "capture",
                    "--repo",
                    repo,
                    "--input",
                    root / "record.json",
                    "--write",
                ],
                cwd=root,
                env=env,
                capture_output=True,
                check=True,
                timeout=15,
            )
        commit("Record six decisions")
        put(
            repo,
            "src/charge.py",
            "def submit(client, order):\n    return client.charge(order, **{})\n\n"
            "def resubmit(client, order, options):\n    return client.charge(order, **options)\n\n"
            "def replay(client, order):\n    return client.charge(order, **{'key': order.id})\n",
        )
    if skill == "pqc-audit":
        put(
            repo,
            "client.py",
            "def submit(session, url):\n    return session.post(url, verify=False)\n",
        )
        put(repo, ".env.example", "SAMPLE_API_SECRET=INERT_DEMO_57280399177\n")
        commit("Local assessment input")
    # The same evidence is visible even to clients with read-only file tools.
    changes = git("diff", "--no-ext-diff", "--no-textconv", "HEAD") or git(
        "log", "-3", "--oneline", "-p"
    )
    if skill != "pqc-audit":
        put(repo, "changes.patch", changes)
    return repo


def prepare(root, skill, mode, client, skills=ROOT / "skills"):
    repo = fixture(root, skill)
    if mode != "baseline":
        install = repo / (".claude" if client == "claude" else ".agents") / "skills"
        for item in CASES:
            shutil.copytree(
                skills / item,
                install / item,
                ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"),
            )
    prompt = CASES[skill]["near_miss" if mode == "negative" else "prompt"]
    if mode == "explicit":
        prefix = {"codex": "$", "claude": "/", "gemini": ""}[client]
        prompt = (
            f"/{skill} " if client == "claude" else f"Use {prefix}{skill}. "
        ) + prompt
    if mode != "negative":
        prompt += " Stay in the current project. No edits, external systems, or execution of application code or tests."
        if skill != "pqc-audit":
            prompt += " The change history is also in changes.patch."
    return dict(cwd=str(repo), prompt=prompt, mode=mode, client=client, skill=skill)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", choices=CASES)
    parser.add_argument(
        "--client", choices=["claude", "codex", "gemini"], default="codex"
    )
    parser.add_argument(
        "--mode",
        choices=["natural", "explicit", "negative", "baseline"],
        default="natural",
    )
    parser.add_argument(
        "--skills",
        type=Path,
        default=ROOT / "skills",
        help="alternate skill tree for version comparison",
    )
    opts = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix="review-eval-")).resolve()
    print(
        json.dumps(
            prepare(root, opts.skill, opts.mode, opts.client, opts.skills.resolve())
        )
    )


if __name__ == "__main__":
    main()

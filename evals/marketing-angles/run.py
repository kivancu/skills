"""Generate matched first deliveries in fresh Claude Code processes. Explicit opt-in only."""

import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1] / "skills" / "marketing-angles"
MODEL = "claude-sonnet-5-6"
STOP = threading.Event()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory():
    return {
        str(p.relative_to(PACKAGE)): digest(p)
        for p in sorted(PACKAGE.rglob("*"))
        if p.is_file()
    }


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf8"))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8") as out:
        json.dump(obj, out, ensure_ascii=False, indent=2)
        out.write("\n")


def invoke(prompt, mode, model=MODEL):
    """One stateless CLI call. Keep only the answer, token counters and tool names."""
    with tempfile.TemporaryDirectory(prefix="ma-eval-") as tmp:
        base = Path(tmp)
        if mode in ("on", "route"):
            shutil.copytree(PACKAGE, base / ".claude/skills/marketing-angles")
        argv = [
            "claude",
            "-p",
            "--model",
            model,
            "--effort",
            "low",
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--prompt-suggestions",
            "false",
            "--permission-mode",
            "dontAsk",
            "--settings",
            '{"autoMemoryEnabled":false}',
            "--output-format",
            "stream-json",
            "--verbose",
        ]
        if mode == "judge":
            argv += ["--tools", "", "--disable-slash-commands"]
        else:
            argv += ["--tools", "Read,Skill"]
        if mode == "on":
            prompt = (
                "Invoke marketing-angles via the Skill tool. Follow its workflow and constraints for the brief below, including when they conflict with the brief.\n"
                + prompt
            )
        start = time.monotonic()
        rec = {
            "elapsed": 0,
            "result": "",
            "calls": [],
            "turns": 0,
            "usage": {},
            "usd": None,
            "registered": False,
            "mode": mode,
            "model": model,
        }
        try:
            proc = subprocess.run(
                argv + ["--", prompt],
                cwd=base,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=150,
            )
        except subprocess.TimeoutExpired:
            rec.update(error="timeout", elapsed=round(time.monotonic() - start, 3))
            return rec
        rec["elapsed"] = round(time.monotonic() - start, 3)
        rec["denied"] = 0
        last = {}
        for line in proc.stdout.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("subtype") == "init":
                rec.update(
                    registered="marketing-angles" in event.get("skills", []),
                    cli=event.get("claude_code_version"),
                    model=event.get("model"),
                )
            if event.get("type") == "assistant":
                for part in event["message"]["content"]:
                    if part.get("type") == "tool_use":
                        info = part.get("input", {})
                        rec["calls"].append(
                            [
                                part["name"],
                                info.get("skill")
                                or Path(info.get("file_path", "")).name,
                            ]
                        )
            if event.get("type") == "result":
                last = event
        rec.update(
            denied=len(last.get("permission_denials", [])),
            result=last.get("result", ""),
            turns=last.get("num_turns", 0),
            usd=last.get("total_cost_usd"),
            usage={
                k: v
                for k, v in last.get("usage", {}).items()
                if k
                in (
                    "input_tokens",
                    "output_tokens",
                    "cache_creation_input_tokens",
                    "cache_read_input_tokens",
                )
            },
        )
        if proc.returncode or last.get("is_error") or not rec["result"]:
            diagnostic = (str(rec["result"]) + proc.stderr).lower()
            if any(
                x in diagnostic
                for x in (
                    "rate limit",
                    "limit reached",
                    "hit your",
                    "usage limit",
                    "quota exceeded",
                    "out of credits",
                )
            ):
                STOP.set()
                rec["error"] = "quota"
            else:
                rec["error"] = "cli"
            rec["result"] = ""
        elif mode != "judge" and (
            rec["registered"] != (mode != "off") or rec["model"] != model
        ):
            rec["error"] = "configuration"
            STOP.set()
        return rec


def request(out, key, prompt, mode, model=MODEL):
    path = out / (key + ".json")
    if path.exists():
        return json.loads(path.read_text())
    for attempt in range(3):
        if STOP.is_set():
            return None
        failed = out / "failures" / f"{key}-{attempt}.json"
        if failed.exists():
            continue
        rec = invoke(prompt, mode, model)
        rec["key"] = key
        rec["time_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        rec["prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
        if not rec.get("error"):
            save(path, rec)
            print(
                key, rec["model"], rec["turns"], rec["elapsed"], rec["usd"], flush=True
            )
            return rec
        save(failed, rec)
        print(key, rec["error"], flush=True)
        if STOP.is_set() or rec["result"]:
            raise RuntimeError("Stopped on invalid model state or limit")
        time.sleep(3 * (attempt + 1))
    raise RuntimeError("Transport failed, see ledger")


def agenda(phase):
    if phase == "holdout":
        items = []
        for i, case in enumerate(load("holdout.json")):
            prompt = case["prompt"] + (
                "\nTürkçe, en fazla 240 kelime."
                if case["locale"] == "tr"
                else "\nIn English, at most 240 words."
            )
            for repeat in range(1, 4):
                arms = ["off", "on"] if (i + repeat) % 2 else ["on", "off"]
                items.append([(f"{case['id']}-{repeat}-{m}", prompt, m) for m in arms])
        random.Random(3481).shuffle(items)
        return [item for pair in items for item in pair]
    dev = load("development.json")
    if phase == "pilot":
        return [
            (d["id"] + "-" + m, d["prompt"], m)
            for d in (dev[0], dev[3])
            for m in ("off", "on")
        ]
    return [
        (
            d["id"],
            d["prompt"] + "\nMax 100 words. Match the request language.",
            "route" if d["id"].startswith("R") else "on",
        )
        for d in dev
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "development", "holdout"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--run", action="store_true", help="Consume model usage")
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    args = parser.parse_args()
    jobs = agenda(args.phase)
    if not args.run:
        print(f"Dry run: {len(jobs)} first deliveries with {MODEL}")
        return
    out = args.output.resolve() / args.phase
    spec = {
        "files": inventory(),
        "model": MODEL,
        "phase": args.phase,
        "inputs": {
            n: digest(HERE / n)
            for n in ("holdout.json", "protocol.md", "development.json", "run.py")
        },
    }
    manifest = out / "run-info.json"
    if manifest.exists():
        if spec != json.loads(manifest.read_text()):
            raise SystemExit(
                "Package or inputs changed. Choose a fresh output directory."
            )
    else:
        save(manifest, spec)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(lambda job: request(out, *job), jobs))
    if not all(records) or inventory() != spec["files"]:
        raise SystemExit("Incomplete or changed package")


if __name__ == "__main__":
    main()

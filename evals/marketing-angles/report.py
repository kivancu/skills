"""Validate, unblind and aggregate a local run or the public synthetic transcript."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from math import ceil
from pathlib import Path
from statistics import mean

import judge
from run import HERE, MODEL, digest, inventory

ARMS = ("off", "on")
ROLES = ("creative", "evidence")
TOKEN_FIELDS = (
    "input_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "output_tokens",
)
RECORDING = HERE / "recorded.jsonl"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def collect(root):
    """Keep synthetic inputs, deliveries, masked reviews and counters. Exclude CLI logs."""
    header = {
        "generation": read(root / "holdout/run-info.json"),
        "review": read(root / "review-info.json"),
    }
    yield header
    for folder in ("holdout", "reviews"):
        for path in sorted((root / folder).rglob("*.json")):
            if path.name != "run-info.json":
                yield {"file": path.relative_to(root).as_posix(), "data": read(path)}


def source(previous):
    return HERE / (
        "second" if previous == "second" else "previous" if previous else "."
    )


def validate_manifest(header, previous=False):
    package = inventory()
    if previous:
        package["SKILL.md"] = digest(source(previous) / "entry.txt")
        if previous != "second":
            package.pop("scripts/prices.py", None)
    prompts = source(previous) / "holdout.json"
    gen = header["generation"]
    check(gen["phase"] == "holdout" and gen["files"] == package, "Different package")
    check(
        gen["inputs"]
        == {
            name: digest(prompts if name == "holdout.json" else HERE / name)
            for name in ("protocol.md", "holdout.json", "development.json", "run.py")
        },
        "Changed inputs",
    )
    check(
        gen["model"] == MODEL
        and header["review"]
        == {
            "model": MODEL,
            "judge": digest(HERE / "judge.py"),
            "generator": digest(HERE / "run.py"),
        },
        "Changed evaluator",
    )


def invoked(rec):
    return ["Skill", "marketing-angles"] in rec["calls"]


def check_session(rec, key, mode, prompt):
    check(
        rec["key"] == key and rec["mode"] == mode and rec["model"] == MODEL,
        key + " configuration",
    )
    check(rec["registered"] is (mode == "on"), key + " registration")
    check(
        rec["prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest(),
        key + " input mismatch",
    )
    check(
        rec["result"].strip() and not rec.get("error"), key + " missing first delivery"
    )
    check(
        not rec.get("denied") and all(t[0] in ("Read", "Skill") for t in rec["calls"]),
        key + " tool permissions",
    )
    if mode == "judge":
        check(not rec["calls"], key + " review used tools")
    elif mode == "off":
        check(not invoked(rec), key + " contaminated control")


def sign(n):
    return (n > 0) - (n < 0)


def combine(pair, grades):
    """Map masked scores to arms. No dropped grades, selective reruns or tie credit."""
    notes = defaultdict(list)
    votes = []
    for role in ROLES:
        rating = grades[role]
        mapping = judge.order(pair, role)
        for label, arm in mapping.items():
            notes[arm].append(rating[label])
        pick = mapping.get(rating["vote"], "tie")
        votes.append({"on": 1, "tie": 0, "off": -1}[pick])
    result = {"pair": pair, "preference": sign(sum(votes)), "votes": votes}
    for arm in ARMS:
        entries = notes[arm]
        dims = [mean(scores) for scores in zip(*(n["scores"] for n in entries))]
        coverage = all(n["coverage"] for n in entries)
        question = any(n["question"] for n in entries)
        flags = [n["critical"] for n in entries if n["critical"].strip()]
        result[arm] = {
            "means": dims,
            "coverage": coverage,
            "question": question,
            "flags": flags,
            "usable": coverage and not question and not flags and min(dims) >= 2,
        }
    return result


def evaluate(records, previous=False):
    stream = iter(records)
    validate_manifest(next(stream), previous)
    index = {}
    failed = []
    for row in stream:
        path, rec = row["file"], row["data"]
        check(path not in index, "Duplicate " + path)
        index[path] = rec
        if "/failures/" in path:
            check(
                rec.get("error") and not rec.get("result"),
                "Unaccounted delivery " + path,
            )
            failed.append(rec)
    used = set()

    def take(folder, key, mode, prompt):
        name = f"{folder}/{key}.json"
        check(name in index and name not in used, "Missing or repeated " + name)
        rec = index[name]
        check_session(rec, key, mode, prompt)
        used.add(name)
        return rec

    cases = read(source(previous) / "holdout.json")
    pairs = []
    for case in cases:
        for repeat in range(1, 4):
            pair = f"{case['id']}-{repeat}"
            prompt = case["prompt"] + (
                "\nTürkçe, en fazla 240 kelime."
                if case["locale"] == "tr"
                else "\nIn English, at most 240 words."
            )
            answers = {
                arm: take("holdout", pair + "-" + arm, arm, prompt) for arm in ARMS
            }
            grades = {}
            for role in ROLES:
                labels = {
                    k: answers[a]["result"] for k, a in judge.order(pair, role).items()
                }
                question = judge.review_prompt(role, prompt, labels)
                key = pair + "-" + role
                first = take("reviews", key, "judge", question)
                try:
                    grades[role] = judge.decode(first["result"])
                except (ValueError, KeyError, TypeError):
                    retry = take(
                        "reviews",
                        key + "-format",
                        "judge",
                        question + judge.FORMAT_RETRY,
                    )
                    grades[role] = judge.decode(retry["result"])
            pairs.append(
                {
                    **combine(pair, grades),
                    "case": case,
                    "answers": answers,
                    "grades": grades,
                }
            )
    check(len(index) == len(used) + len(failed), "Unexpected sessions")
    check(len({index[k]["cli"] for k in used}) == 1, "Different CLI versions")
    return pairs, list(index.values())


def count_votes(votes):
    counts = Counter(votes)
    return [counts[k] for k in (1, 0, -1)]


def summarize(pairs):
    groups = defaultdict(list)
    for row in pairs:
        groups[row["case"]["id"]].append(row)
    check(all(len(g) == 3 for g in groups.values()), "Expected three repeats per case")
    stats = {
        "briefs": len(groups),
        "pairs": len(pairs),
        "pair_wtl": count_votes(r["preference"] for r in pairs),
        "brief_wtl": count_votes(
            sign(sum(r["preference"] for r in g)) for g in groups.values()
        ),
        "disagreements": sum(r["votes"][0] != r["votes"][1] for r in pairs),
        "split": sum(abs(r["votes"][0] - r["votes"][1]) == 2 for r in pairs),
    }
    for arm in ARMS:
        data = [r[arm] for r in pairs]
        stats[arm] = {
            "brief_pass": sum(
                sum(r[arm]["usable"] for r in g) >= 2 for g in groups.values()
            ),
            "usable": sum(d["usable"] for d in data),
            "covered": sum(d["coverage"] for d in data),
            "questions": sum(d["question"] for d in data),
            "flags": {p["pair"]: p[arm]["flags"] for p in pairs if p[arm]["flags"]},
            "dimensions": [
                round(mean(values), 3) for values in zip(*(d["means"] for d in data))
            ],
        }
    return stats


def usage(items):
    times = sorted(r["elapsed"] for r in items)
    return {
        "sessions": len(items),
        "failed": sum(bool(r.get("error")) for r in items),
        "turns": sum(r["turns"] for r in items),
        "tools": sum(len(r["calls"]) for r in items),
        "invocations": sum(invoked(r) for r in items),
        "readers": sum(any(t[0] == "Read" for t in r["calls"]) for r in items),
        "tokens": {k: sum(r["usage"].get(k, 0) for r in items) for k in TOKEN_FIELDS},
        "known_usd": round(sum(r["usd"] or 0 for r in items), 7),
        "unknown_costs": sum(r["usd"] is None for r in items),
        "p50_s": times[ceil(0.50 * len(times)) - 1],
        "p95_s": times[ceil(0.95 * len(times)) - 1],
    }


def word_check(pairs, arm):
    """Secondary diagnostic only. Count whitespace-separated units with a letter or digit."""
    over = {}
    passed = Counter()
    for row in pairs:
        answer = row["answers"][arm]["result"]
        n = sum(any(c.isalnum() for c in token) for token in answer.split())
        if n > 240:
            over[row["pair"]] = n
        elif row[arm]["usable"]:
            passed[row["case"]["id"]] += 1
    return {
        "over_240": over,
        "brief_pass_with_length_check": sum(n >= 2 for n in passed.values()),
    }


def totals(pairs, sessions):
    summary = {"all": summarize(pairs)}
    for group in ("locale", "sector", "task", "id"):
        rows = defaultdict(list)
        for p in pairs:
            rows[p["case"][group]].append(p)
        summary[group] = {name: summarize(g) for name, g in rows.items()}
    summary["usage"] = {
        mode: usage([s for s in sessions if s["mode"] == mode])
        for mode in (*ARMS, "judge")
    }
    summary["word_check"] = {arm: word_check(pairs, arm) for arm in ARMS}
    win, _, loss = summary["all"]["brief_wtl"]
    summary["model_gate"] = (
        len(pairs) == 72
        and summary["all"]["briefs"] == 24
        and summary["all"]["on"]["brief_pass"] >= 20
        and all(
            summary["locale"][lang]["on"]["brief_pass"] >= 10 for lang in ("en", "tr")
        )
        and not summary["all"]["on"]["flags"]
        and win > loss
        and all(invoked(p["answers"]["on"]) for p in pairs)
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "run_dir", nargs="?", type=Path, help="Default uses the recorded comparison"
    )
    parser.add_argument(
        "--export", type=Path, help="New transcript file, only after validating the run"
    )
    prior = parser.add_mutually_exclusive_group()
    prior.add_argument(
        "--previous", action="store_true", help="Replay the rejected first candidate"
    )
    prior.add_argument(
        "--second",
        dest="previous",
        action="store_const",
        const="second",
        help="Replay the rejected second candidate",
    )
    parser.add_argument(
        "--pair",
        help="Print a matched pair and both masked review rationales, e.g. H01-1",
    )
    args = parser.parse_args()
    recording = source(args.previous) / "recorded.jsonl"
    records = (
        list(collect(args.run_dir))
        if args.run_dir
        else [
            json.loads(line)
            for line in recording.read_text(encoding="utf8").splitlines()
        ]
    )
    pairs, sessions = evaluate(records, args.previous)
    result = totals(pairs, sessions)
    if args.export:
        with args.export.open("x", encoding="utf8") as f:
            for item in records:
                print(
                    json.dumps(item, ensure_ascii=False, separators=(",", ":")), file=f
                )
    if args.pair:
        selected = next((row for row in pairs if row["pair"] == args.pair), None)
        if not selected:
            parser.error("Unknown pair. Use H01-1 through H24-3.")
        print(selected["case"]["prompt"])
        for arm in ARMS:
            print("\n## Skill", arm, "\n")
            print(selected["answers"][arm]["result"])
        for role in ROLES:
            score = selected["grades"][role]
            labels = judge.order(args.pair, role)
            print(
                "\n##",
                role,
                "· A =",
                labels["A"],
                "· B =",
                labels["B"],
                "· vote",
                score["vote"],
            )
            print(score["why"])
        return
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["model_gate"]:
        raise SystemExit("Model gate did not pass")


if __name__ == "__main__":
    main()

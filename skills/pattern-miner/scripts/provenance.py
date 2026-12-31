"""Local report freshness. Ship the same file in each independent review skill."""

import hashlib
import os
from pathlib import Path
import subprocess


def head(root):
    if not (root / ".git").exists():
        return None
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        env=env,
        capture_output=True,
        timeout=10,
    )
    return result.stdout.strip().decode() if not result.returncode else None


def digest(root, rel):
    if (
        not isinstance(rel, str)
        or not rel
        or Path(rel).is_absolute()
        or ".." in Path(rel).parts
        or ".git" in Path(rel).parts
    ):
        raise ValueError("invalid report path")
    path = root / rel
    try:
        if path.resolve() != path or not path.is_file():
            return None
        if path.stat().st_size > 2_000_000:
            return None
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, RuntimeError):
        return None


def snapshot(root, paths, scope, base=None, *, no_git=False):
    revision = None if no_git else head(root)
    return dict(
        head=revision,
        base=base or revision,
        scope=scope,
        files={p: digest(root, p) for p in sorted(set(paths))},
    )


def store_digest(root):
    """New superseding decisions can invalidate a report without editing old files."""
    folder = root / "docs/memory/entries"
    if folder.resolve() != folder:
        raise ValueError("invalid memory store")
    stamp = hashlib.sha256()
    for shard in sorted(folder.glob("*")):
        if shard.is_symlink():
            raise ValueError("invalid memory shard")
        for path in sorted(shard.glob("*.md")):
            rel = path.relative_to(root).as_posix()
            stamp.update(os.fsencode(rel) + b"\0" + str(digest(root, rel)).encode())
    return stamp.hexdigest()


def referenced(report):
    if report["schema"] == "pattern-miner/v1":
        for candidate in report["candidates"]:
            for key in ("evidence", "remaining", "unresolved"):
                for site in candidate.get(key, []):
                    if "file" in site:
                        yield site["file"]
    elif report["schema"] == "team-memory/v1":
        for entry in report["entries"]:
            yield entry["file"]
            yield from entry.get("matched_paths", [])
        for finding in report.get("checks", []):
            yield finding["file"]
    else:
        yield from report["changed"]
        for key in ("edges", "tests"):
            for row in report["impact"][key]:
                yield row["file"]
        for lead in report["leads"]:
            yield lead["locator"].rsplit(":", 1)[0]


def verify(root, report, expected):
    """Old reports remain readable as documents, never as current code evidence."""
    if not isinstance(report, dict) or report.get("schema") != expected:
        raise ValueError("expected " + expected)
    meta = report.get("provenance")
    label = expected.split("/")[0]
    if (
        not isinstance(meta, dict)
        or not isinstance(meta.get("files"), dict)
        or not isinstance(meta.get("scope"), dict)
        or not meta["scope"]
        or "head" not in meta
        or "base" not in meta
        or not set(referenced(report)).issubset(meta["files"])
    ):
        raise ValueError(f"unverified {label} report. Regenerate it in this checkout.")
    if meta.get("head") is not None and meta["head"] != head(root):
        raise ValueError(f"stale {label} revision. Regenerate the report.")
    if label == "team-memory" and meta.get("store") != store_digest(root):
        raise ValueError("stale team-memory decisions. Regenerate the report.")
    for rel, expected_digest in meta["files"].items():
        if digest(root, rel) != expected_digest:
            raise ValueError(f"stale {label} evidence at {rel}. Regenerate the report.")
    return report

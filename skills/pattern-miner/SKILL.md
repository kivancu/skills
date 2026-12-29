---
name: pattern-miner
description: Mine source files and local Git history for recurring bug fixes, copy-paste, missing test candidates and unwritten conventions. Use for repeated mistakes or patterns across files and commits, especially when deciding which rule or regression test would prevent recurrence.
license: MIT
---

# Pattern Miner

Python 3.10+ and optional Git for history. No network or packages required.

Find repeatable evidence before suggesting a change. Agree on the relevant directory and time window from the request. Keep results local. Do not run the target project's code, install its plugins, modify files or publish tickets as part of discovery.

## Gather candidates

Run the helper from this skill directory. Paths passed to `--paths` are relative to the target root.

```bash
python3 scripts/mine.py --repo /path/to/repo --since 6mo --paths src --format json
python3 scripts/mine.py --repo /path/to/repo --only fix_commit_pattern
python3 scripts/mine.py --repo /path/to/repo --only repeated_call_chain,silent_exception
```

Use `--no-git` for a plain directory walk without Git or its ignore rules. The default uses tracked and non-ignored source on disk and the last 500 non-merge commits within two years of HEAD history. Read coverage first. Mention skipped files, partial history, unrepresented languages and candidate limits when material. See [signals and controls](references/signals.md).

## Verify before recommending

- Inspect two or more distinct occurrences and a nearby counterexample. For removed calls inspect `git show --no-ext-diff --no-textconv COMMIT -- path`. The cited line is in the parent. Check additions and rule out a mechanical migration.
- Decide if each case shares the same invariant. Deliberate exceptions, similar field names and different business policies often look alike. A missing test filename warrants a coverage search.
- Present the strongest few candidates with counts, locations, reason for uncertainty and a concrete low-cost next step. Separate repeated failures from style choices. A score only determines reading order.
- After explicit acceptance, propose a test, a narrow lint check, a shared helper or a short convention with one exception. Reuse supplied triage decisions. Write or enforce rules only when requested.

## Try it

```bash
python3 examples/demo.py
```

The [demo](examples/demo.py) creates three synthetic fixes in a temporary Git repository. Expect one candidate for `client.charge` with three parent locations. Inspect how `charge_once` replaces the call before deciding whether a regression test belongs at the adapter boundary.

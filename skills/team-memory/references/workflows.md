# Decision workflows

## Suggest

Each command prints one proposed record to stdout. Use the repository root for `--repo`. The optional `--topics`, `--id` and `--paths` flags tailor a draft.

```bash
python3 scripts/memory.py suggest --repo . --commit HEAD --topics checkout
python3 scripts/memory.py suggest --repo . --pr /tmp/pull.json
python3 scripts/memory.py suggest --repo . --patterns /tmp/patterns.json --candidate ID
python3 scripts/memory.py suggest --repo . --impact /tmp/impact.json
```

- `--pr` accepts local JSON containing `title`, `body`, `url` or `number`, and optional `files` as strings or objects with `path` or `filename`. A GitHub CLI export with `gh pr view NUMBER --json number,title,body,url,files` works. No API access is needed by the helper.
- `--commit` uses the local subject, rationale paragraphs and Git paths. Supply paths for merge commits where needed. Short or ambiguous descriptions need manual clarification. Check the date, source, path coverage, rationale and review status before saving.
- `--patterns` consumes `pattern-miner/v1`. Select one proposed rule. Inspect the evidence and set the narrowest meaningful paths. The default is the reported files after listed exceptions. Recheck exclusions when broadening a scope.
- `--impact` consumes `what-breaks/v1`. It proposes a note about the affected paths. `diff --impact` instead retrieves existing decisions for those paths.

## Check and onboard

`onboard` produces a brief with core decisions, open questions and recent scoped records. `--limit` applies per section. Read the original entries for full context.

`check --json` compares active records with current files. `diff --json` restricts checks to affected paths. An explicit `--head` compares historical paths and skips working-tree checks. `recall --json` includes matched paths when supplied. These commands emit `team-memory/v1` with `entries`, `also_related`, `warnings` and `checks`. The JSON includes the body of decisions. Keep it local unless approved for sharing.

`doctor` also validates generated views. Audit warnings include age over `--stale-days` (default 365, zero disables the age heuristic), due review dates and unmatched patterns. `--strict` exits nonzero for warnings or checks. A due review never retires a record automatically.

Git renames use similarity detection in the working diff and the last 300 first-parent commits. The helper follows chains and reports a former scope when the old path is gone. It leaves the record intact. Tune `--rename-depth` or use zero to disable. Copies, reused paths, shallow history and large rewrites can defeat matching. Confirm the new ownership before updating paths.

## Rule syntax

A reviewed [guideline](../examples/guideline.json) can carry one rule scoped to its paths. Rules are data. Arbitrary code and regular expressions are unsupported.

- `{"kind":"require_keyword","call":"client.charge","keyword":"idempotency_key"}` checks Python AST calls with that spelling. Dynamic keyword forwarding is skipped.
- `{"kind":"replace_call","call":"client.charge","replacement":"client.charge_once"}` identifies the old dotted call in Python or likely text matches in JS and TS.

Only active, unconflicted, ratified records are checked. Verify receiver aliases and deliberate exceptions manually. A prose-only decision needs human interpretation. Code checks inspect the matched files in full, so a mismatch may predate the diff.

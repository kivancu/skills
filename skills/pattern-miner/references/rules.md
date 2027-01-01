# From a candidate to a convention

Use `--format json` to obtain `pattern-miner/v1`. Each candidate has a stable ID, evidence, review state and score. For a recognized transformation, `rule` gives the call and required keyword or replacement. `remaining` lists up to 100 matching current locations, `remaining_count` counts all after exceptions. A simple removal can have remaining locations without a safe replacement rule.

Review the evidence before drafting. Use one ID from your own scan. Repeat the same `--paths`, time window and `--triage` for the draft. JSON and text carry the scope and exact reviewed exceptions. Semgrep includes project-root path filters for scoped rules. The helper prints proposals to stdout and never modifies agent settings.

```bash
python3 scripts/mine.py --repo /path/to/repo --candidate ID --format agents
python3 scripts/mine.py --repo /path/to/repo --candidate ID --format claude
python3 scripts/mine.py --repo /path/to/repo --candidate ID --format semgrep
```

The Semgrep draft is a JSON configuration. Run it separately against representative passing and failing examples before enforcement. Check how receiver names resolve and whether dynamic argument forwarding is common. Deferred and rejected candidates are excluded from drafts.

## Feedback

Supply `--triage decisions.json`. Example IDs are illustrative. Use `accept`, `defer`, `reject` or `review`. A rejection hides that candidate on later runs with the same file. An exact repository-relative exception removes only the listed file from remaining sites and is included in rule drafts.

```json
{
  "fix_commit_pattern/66811f0186e360ad": {
    "decision": "accept",
    "ignore_files": ["examples/offline.py"]
  },
  "keyword_convention/10867cc72d26e02c": "defer"
}
```

## Optional context

For Python keyword rules, the miner can inspect unpacked dictionary literals. Generated Semgrep drafts conservatively skip calls using `**`. Check those sites in the miner output and cover them with a focused test before enforcing a draft.

`--impact` accepts a `what-breaks/v1` scan and ranks candidates whose evidence or remaining sites intersect the touched files first. `--memory` accepts a `team-memory/v1` check or recall and shows active records with the same pattern ID. Omitted inputs are optional. Use files from the same repository and revision. Matching IDs and paths do not prove identity across projects.

A reviewed candidate can become input to a separate team's decision process. Save the JSON report, select one ID, and keep its rationale and exceptions alongside the final decision.

Each report includes the revision, scope and file content digests. Refresh the impact and memory inputs after related edits, even when HEAD is unchanged. Old inputs without freshness evidence must be regenerated.

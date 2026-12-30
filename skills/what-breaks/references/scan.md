# Reading an impact scan

`scan --base REV` compares a local Git commit to tracked working-tree changes, including deletions. Non-ignored untracked files may contribute consumers. Add new files to a reviewed diff separately. A plain directory scanned with `--symbol` lacks Git ignore rules. Run from the skill directory and point `--repo` to the source root.

The default JSON schema is `what-breaks/v1`. `changed` lists edited paths. `leads` are literal matches. `impact.producers` contains symbols inferred from edited bodies and declarations. `impact.edges` point from a producer to its consumer, giving the call site's file, line, depth and resolution. `impact.tests` lists the first matching location per candidate test file.

- Python uses syntax trees on both sides of an edit. The graph follows imports, aliases, simple re-exports, local methods and direct calls. The unique-name fallback may confuse unrelated receivers. Star imports, local shadowing, framework dispatch and dynamically generated clients require manual review.
- JavaScript and TypeScript use nearby declaration and caller text. A method assigned to a receiver such as `res.send` prefers that spelling. Only one matching location per JS file and producer enters the graph. Confirm aliases separately.
- Contract hints include return and response lines, Python enum members, SQL and ORM edits, and event calls. Short labels can appear in output. Review before sharing. Mapping checks inspect direct Python dictionary lookups. For indirect cases an old key and missing new key anywhere in the consumer file are a weaker hint. Confirm the actual lookup table, fallbacks and reachable branches.
- Up to three extra test candidates can come from matching filenames or Git co-changes. These carry a null line and depth. Look for at least three shared commits among the last 200 non-merge commits ending at the base. Commits touching more than 40 files are ignored. Co-change ranking normalizes the shared count by how often each file changed. Inspect the commit IDs in `examples`. Use `--history 0` to disable history. Neither association proves the test executes a caller.
- The helper limits detailed diffs to 120 source files, source graphs to 25 million characters, files to 2 MB and literal terms to 32. `--depth` defaults to four hops. `--limit` defaults to 80 each for graph edges and raw leads. Check `impact.limits`, `truncated`, `omitted_symbols` and `skipped_files`. Empty results cannot establish compatibility.

## Optional local JSON

`--patterns` reads `pattern-miner/v1` candidates with remaining sites. `--memory` reads `team-memory/v1` decisions and code checks. The helper filters by affected paths. Prefer `memory.py diff --impact scan.json --json` or `memory.py check --json` so that matched paths are available. A plain topic query may lack location evidence. Missing inputs have no effect. No other skill is imported.

`--format pr` limits the visible locations. Use JSON for all available evidence, or `--format mermaid` for a separate graph. Neither mode publishes a comment.

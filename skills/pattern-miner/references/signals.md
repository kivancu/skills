# Signals and limits

`--only` accepts comma-separated names. The first nine run by default.

| Signal | How to interpret a match |
|---|---|
| `fix_commit_pattern` | Three distinct non-merge fix subjects contain a net call removal, the same replacement, or the same explicit Python keyword addition. Check each parent and current line before assuming the same intent. |
| `keyword_convention` | A keyword occurs on at least 75% of four or more comparable dotted Python calls across at least two files, with at least one exception. Calls forwarding arbitrary keywords are excluded. |
| `repeated_call_chain` | Four calls across at least three files. Python uses syntax trees. JavaScript and TypeScript use text matching. |
| `silent_exception` | Three Python handlers with only `pass` or ellipsis. Look for intentionally optional operations. |
| `try_around_call` | The same Python call appears inside at least three protected try bodies and outside at least two. Check propagated exceptions. |
| `duplicate_block` | Five-line windows recur three times across two or more files after normalizing whitespace and simple literals. |
| `missing_test_for_path` | No similarly named file appears under test directories or with a conventional test suffix or prefix. |
| `naming_drift` | Three different identifiers each occur at least three times with a shared suffix. Check that they represent the same concept. |
| `import_clique` | Three import roots appear together in five or more files. |
| `forgotten_branch` | An identical Python condition includes a helper in at least four branches but omits it elsewhere. Opt in with `--only forgotten_branch`. |
| `module_dependency` | Pass `--forbid core:adapters` to identify imports of the adapters module from the core folder. Match roots manually when aliases exist. |

## Reproducing a result

Resolved Python imports and aliases share a qualified receiver name across history and current source. For example, a payment client imported as `api` stays distinct from an unrelated battery client. A comprehension target is local to that expression. Its first iterable uses the enclosing scope. A later call still sees the import unless the enclosing name was rebound. Keyword evidence includes unpacked dictionary literals with known keys.

Review `unresolved` sites separately. Spelling-only patterns, parameters, reassignments, dynamic dispatch and JavaScript text matches require confirmation. Do not extend an import-specific rule to an uncertain receiver.

For Python, compare syntax trees around both sides of each Git hunk. A new keyword must extend the previous set. A changed value alone is ignored. Ambiguous pairings are skipped. A replacement needs a single dotted call on each side. JavaScript and TypeScript replacements use single-line text. The history pass examines at most 30 changed Python files per fix, each with up to 150 hunks and 512 KB per version. `skipped_pairs` includes unparseable or unavailable file versions. Look for unrelated receivers sharing a name. Explicit arguments may be optional by design.

Use `--since 90d`, `--since 6mo` or an ISO date. Adjust `--max-commits`, `--min-fixes` and `--limit` explicitly. The history search covers Python, JavaScript and TypeScript patch lines under the same paths as the code scan. Generated directories, migrations and tests are excluded. Current files larger than 512 KB, binary content, invalid Python and long minified lines can be skipped. Text matches cannot resolve imports or prove control flow.

The JSON output includes candidate IDs, up to 30 evidence locations per candidate and counts of omitted evidence. Markdown shows up to five. Ranking adds the first 20 occurrences, twice the first ten distinct files and five times the first ten fix commits. It estimates review priority. Check whether a seemingly strong historical signal survives in today's checkout.

To carry human decisions into another run, supply `--triage decisions.json` with an object mapping the reported IDs to `accept`, `defer` or `reject`. Rejected candidates are counted and hidden before the display limit. The helper never writes a decision file.

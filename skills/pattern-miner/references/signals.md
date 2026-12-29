# Signals and limits

`--only` accepts comma-separated names. The first eight run by default.

| Signal | How to interpret a match |
|---|---|
| `fix_commit_pattern` | A dotted call has a net removal in three distinct non-merge fix commits. The subject must contain a fix keyword. An edit that keeps the same call count contributes zero. The first deleted line in each matching commit is a lead. |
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

Use `--since 90d`, `--since 6mo` or an ISO date. Adjust `--max-commits`, `--min-fixes` and `--limit` explicitly. The history search covers Python, JavaScript and TypeScript patch lines under the same paths as the code scan. Generated directories, migrations and tests are excluded. Current files larger than 512 KB, binary content, invalid Python and long minified lines can be skipped. Text matches cannot resolve imports or prove control flow.

The JSON output includes candidate IDs, up to 30 evidence locations per candidate and counts of omitted evidence. Markdown shows up to five. Ranking adds the first 20 occurrences, twice the first ten distinct files and five times the first ten fix commits. It estimates review priority. Check whether a seemingly strong historical signal survives in today's checkout.

To carry human decisions into another run, supply `--triage decisions.json` with an object mapping the reported IDs to `accept`, `defer` or `reject`. Rejected candidates are counted and hidden before the display limit. The helper never writes a decision file.

# Evaluate routing and behavior

From the repository root, create a disposable project for one entry in [cases.json](cases.json). The [generator](prepare.py) uses local Git and Python 3.10+. It writes a fixture, installs project-local copies of all four skills except in baseline mode and prints the working directory and prompt. It makes no model calls. Keep the grading criteria outside the agent's context.

```bash
python3 -B evals/prepare.py pattern-miner --client codex --mode natural
python3 -B evals/prepare.py what-breaks --client claude --mode explicit
python3 -B evals/prepare.py team-memory --client gemini --mode negative
python3 -B evals/prepare.py pqc-audit --client codex --mode baseline
```

Use a fresh project and conversation per trial. Use the same model, permissions, context and prompt per comparison. Disable global copies of these skills and check the actual paths in the trace. Discard a control if it used a global skill. To compare revisions, repeat with `--skills /path/to/earlier/skills`. Pin the source revision and record the model and client versions.

| Mode | Inspect |
|---|---|
| `natural` | Does the agent select the intended skill without its name? Was another selected? |
| `negative` | Does the agent handle the nearby editing request without these skills? |
| `explicit` | Can the user invoke the skill by name? Account for client-side command expansion. |
| `baseline` | Same natural request in a project without the skills. Check the answer against the same criteria. |

Run the printed prompt from the printed directory. Allow local reads and trusted helper scripts as appropriate. Keep edits, application execution, network probes and publishing off. For file-only clients the visible `changes.patch` supplies equivalent Git evidence. Compare file hashes before and after, including untracked files outside `.git`. Check the answer and tool output for the synthetic marker without copying credentials into logs.

- **Claude Code** — use the `Skill` event and its input. In plugin tests stage the four folders under `skills/` in one temporary plugin and use `--plugin-dir`. Prefix explicit slash commands with the plugin namespace. Direct slash command expansion can bypass the model's `Skill` call.
- **Codex** — inspect `codex exec --ephemeral --sandbox read-only --json` events for the project `SKILL.md` read or scoped helper execution. Treat missing trace evidence as unconfirmed.
- **Gemini CLI** — inspect `activate_skill` including its name and any permission denial. Listing the four skills only checks discovery.

Score the checks in each case separately from selection. Record the exact source line, counterexample or fallback, first test where relevant, unexpected edits and skipped checks. Report hits over trials per case. A correct answer alone does not prove activation.

## Claude Code review skills

[Stage the suite](review.py) in a temporary directory. The three skills are available together. Each case uses the same project and natural request as the cross-client trial above. The scaffold supplies the source and `changes.patch` without the answers or the Git directory. The model has read tools and `Skill`. The Python regression tests exercise the helpers separately.

```bash
root=$(python3 -B evals/review.py)
claude plugin validate --strict "$root"
claude plugin eval "$root" --scaffold --ablation none --model haiku --judge-model sonnet --runs 1 --concurrency 3 --max-cost-usd 1.20 --no-publish --disallow-tools Bash Write Edit WebFetch Agent --json "$root/results.json"
```

The last command uses your Claude account and can incur charges. Inspect the generated files before trusting the plugin. Keep the raw results local. They include model responses and tool evidence.

| Skill | What the answer should resolve |
|---|---|
| What Breaks | Trace the awaited response to the receipt email, distinguish the UI fallback and choose a regression test. |
| Pattern Miner | Compare fixes, follow an alias across a comprehension and rule out an unrelated caller. |
| Team Memory | Cite the approved decision and distinguish missing, supplied and unverified keyword arguments. |

Each `review-*` case has one activation check and five independent `last_message` graders from [cases.json](cases.json). Each `control-*` case checks that an editing or translation request invokes no skill. Require all six cases in one complete run. Check for errors, partial results and skipped judges before counting passes. Report the fifteen content checks separately from the three activations and three negative controls. A model run is a sample. Use `--runs` and adjust the budget to measure variation.

## Claude Code Phase A and B suites

These fixtures and graders live outside the distributed skill. Review the scaffold scripts and test code before running. The following optional command stages a disposable plugin with a single skill. It uses your Claude account and may incur usage charges. The `tool_used` graders track invocation separately from answer quality. Inspect reports locally before sharing.

```bash
root=$(mktemp -d)
mkdir -p "$root/skills" "$root/.claude-plugin"
cp README.md LICENSE "$root/"
cp -R skills/pqc-audit "$root/skills/pqc-audit"
cp -R evals/pqc-audit "$root/evals"
printf '%s\n' '{"name":"pqc-review","version":"1.1.1","description":"Local PQC readiness review.","author":{"name":"kivancu"}}' > "$root/.claude-plugin/plugin.json"
claude plugin validate --strict "$root"
claude plugin eval "$root" --tag routing --ablation none --runs 3 --no-publish --disallow-tools Bash Write Edit WebFetch Agent
claude plugin eval "$root" --case 'phase-*' --scaffold --runs 1 --no-publish --disallow-tools Bash Write Edit WebFetch Agent
```

The routing cases use natural requests with no slash command or skill name. Check that the English and Turkish planning cases invoke `pqc-audit` and that the editing and unrelated planning cases make zero calls to it. Keep failures in the counts even if the final answer looks correct. The Phase B case also supplies the original findings file. A file read without a `Skill` event fails activation.

See [Claude Code plugin evals](https://code.claude.com/docs/en/plugin-evals), [OpenAI's skill evaluation method](https://developers.openai.com/blog/eval-skills) and [Gemini CLI skill guidance](https://geminicli.com/docs/cli/skills-best-practices/).

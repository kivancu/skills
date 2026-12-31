# Evidence-first agent skills

A payment times out. Three adapters already pass an idempotency key. The fourth still retries without one. The latest patch also changes the receipt status from `failed` to `pending`. Which user flow breaks, which team decision applies, and what should you test?

| Install one skill | Ask your agent | Inspect the result |
|---|---|---|
| [what-breaks](skills/what-breaks/SKILL.md) | “Trace this diff through the callers. Which tests should I run?” | [PR draft with a Mermaid graph](skills/what-breaks/examples/impact.md) |
| [pattern-miner](skills/pattern-miner/SKILL.md) | “We fixed this three times. Where did we miss it?” | [Before-and-after evidence, outliers and rule drafts](skills/pattern-miner/references/rules.md) |
| [team-memory](skills/team-memory/SKILL.md) | “Which decisions apply after this file moved?” | [A project decision](skills/team-memory/examples/decision.json) and [a checkable guideline](skills/team-memory/examples/guideline.json) |
| [pqc-audit](skills/pqc-audit/SKILL.md) | “Are we ready for post-quantum crypto?” | [Inventory and rollout plan](#pqc-audit) |
| [marketing-angles](skills/marketing-angles/SKILL.md) | “Give me three angles for this offer, write the strongest and design a test.” | [Campaign, rejected claim and matched model outputs](examples/marketing-angles.md) |

Each [Agent Skill](https://agentskills.io/specification) is self-contained. The first three can also exchange local JSON reports. Install only what you use.

## Run the checkout demo

From a clone of this repository, with Python 3.10+ and Git, run one command. No AI client, API key, package install or external service is needed.

```bash
python3 examples/checkout.py
```

The [demo](examples/checkout.py) builds a throwaway Git history, simulates a reviewed guideline, then changes one return value. The demo refreshes reports after the edit. The [combined review](examples/pull-request.md) links two separate findings to source lines.

- **Introduced by this change** — `receipt.py:4` indexes a table that has no `pending` key. A timeout can raise `KeyError`.
- **Already present** — `mobile.py:2` still omits the idempotency key added in three other adapters. Decide whether that exception is intentional.

```mermaid
flowchart LR
  A["Three payment fixes"] --> B["Pattern Miner"]
  B --> C["One unpatched caller"]
  B --> D["Team reviews the rule"]
  D --> E["Team Memory"]
  F["One-line status change"] --> G["What Breaks"]
  C --> G
  E --> G
  G --> H["Receipt risk and a test to run"]
```

**Tested on Click, Flask and Express.** On 30 historical fixes held back from development, the scan found at least one test file edited upstream in 21 cases. In 20 it appeared in the top three. Nine fixes had no matching test suggestion. [See the method, false positives and replay instructions](examples/replay.md).

## Install one skill

Choose the skill you want. The first three helpers use Python 3.10+ and the standard library. Use Git for history and revision comparisons. They run locally without an API key or a separate server. See [pqc-audit](#pqc-audit) for its own requirements.

**Claude Code** — add the marketplace once, then run the install line for each skill you want.

```text
/plugin marketplace add kivancu/skills
/plugin install what-breaks@kivancu-skills
/plugin install pattern-miner@kivancu-skills
/plugin install team-memory@kivancu-skills
/plugin install pqc-audit@kivancu-skills
/plugin install marketing-angles@kivancu-skills
```

**Codex and other clients** — with the [skills CLI](https://github.com/vercel-labs/skills), choose a command below. Replace `codex` with `claude-code` or `gemini-cli` for another client. Add `-g` for a user-level installation.

```bash
npx skills add kivancu/skills --skill what-breaks -a codex
npx skills add kivancu/skills --skill pattern-miner -a codex
npx skills add kivancu/skills --skill team-memory -a codex
npx skills add kivancu/skills --skill pqc-audit -a codex
npx skills add kivancu/skills --skill marketing-angles -a codex --copy
```

**Gemini CLI** — substitute the desired folder name.

```bash
gemini skills install https://github.com/kivancu/skills --path skills/what-breaks
gemini skills install https://github.com/kivancu/skills --path skills/marketing-angles
```

**Manual install** — copy one complete `skills/<name>/` folder into `.agents/skills/` in your project or into the skills directory of your preferred client. Keep its scripts, references and examples together.

## Try any skill independently

Run each example from this repository root. The demos use synthetic data in disposable directories.

### What Breaks

> Use `$what-breaks` to find direct and indirect consumers, flag changed API contracts and give me a PR draft with test locations. Show which parts are inferred.

```bash
python3 skills/what-breaks/examples/demo.py
python3 skills/what-breaks/scripts/impact.py scan --repo /path/to/repo --base HEAD --format pr
```

A body-only edit can change a contract. The review follows direct response indexing and simple assignments, separates missing-key risks from fallback reads and prioritizes a reachable test. It compares linked violations against the base where the caller is unambiguous. Python syntax trees recover the enclosing producer and trace callers through imports, aliases and simple re-exports. The helper also flags enum, database and event edits. JavaScript and TypeScript matching is heuristic. See [limits and formats](skills/what-breaks/references/scan.md). Compare the [automatic draft](skills/what-breaks/examples/impact.md) with a [reviewed nine-area report](skills/what-breaks/examples/report.md).

### Pattern Miner

> Use `$pattern-miner` to find repeated fixes, check the remaining sites and show one counterexample before recommending a rule.

```bash
python3 skills/pattern-miner/examples/demo.py --keyword
python3 skills/pattern-miner/examples/demo.py --keyword --format semgrep
```

Three fixes add `idempotency_key`. A fourth adapter still calls `client.charge` without it. Omit `--keyword` to try a method replacement. The helper follows resolvable Python import aliases and keeps ambiguous receivers separate. Repeat your `--paths` and `--triage` options when drafting a rule. [Inspect all signals](skills/pattern-miner/references/signals.md) or [feed back exceptions and draft AGENTS.md, CLAUDE.md or Semgrep guidance](skills/pattern-miner/references/rules.md). Drafts go to stdout. Running Semgrep itself is optional.

### Team Memory

> Use `$team-memory` to brief a new teammate. Explain what we decided, what's disputed and where the code diverges.

```bash
python3 skills/team-memory/examples/demo.py
python3 skills/team-memory/scripts/memory.py suggest --repo /path/to/repo --commit HEAD
```

The demo retrieves a payment decision, checks a missing keyword and prints an onboarding brief. In your project, `suggest` proposes a record from a commit, local PR export, pattern or impact report. `capture` previews it. Only a reviewed `--write` saves project Markdown under `docs/memory/`. Use `doctor` and `check` for stale scopes, conflicts and mismatches. The summary limit leaves rule coverage intact. An explicit `diff --head` retrieves historical decisions and skips code checks. [Record format](skills/team-memory/references/records.md) · [Workflows](skills/team-memory/references/workflows.md)

### Marketing Angles

> Use `$marketing-angles` to pitch three campaigns for a tool that compares two sample order rows without sign-up. Write the strongest LinkedIn post and landing page hero, then test one headline. We have no testimonials or performance data.

Expect three different reasons to try the product and copy built around an observable action. For example, replace “Save hours every week” with “Compare two sample rows before signing up.” The [worked example](examples/marketing-angles.md) includes a limitation from the model comparison. For a Turkish example see the [workshop campaign](skills/marketing-angles/examples/workshop.md).

The skill uses [20 research notes](skills/marketing-angles/references/selection.md) to propose hypotheses. Drafting needs no script, API key or live campaign access. An optional [price calculator](skills/marketing-angles/scripts/prices.py) checks comparable totals with Python 3.10+. Keep private inputs out of public examples and verify terms before publishing.

In the [final paired model comparison](evals/marketing-angles/README.md), both arms produced usable work on 24 of 24 fictional briefs. Reviewers preferred the skill on 9, tied on 7 and preferred the control on 8. The skill took longer and had no wins in the six service briefs. Two earlier versions missed the release threshold.

## Connect the three code review helpers with files

Use this only when you want a joint review. Point `repo` at a project with an existing decision store and a tracked working-tree change. The example reads that project and saves reports to a fresh temporary folder. Look at [the combined demo](examples/checkout.py) to see a first decision created in isolation.

```bash
repo=/path/to/repo
out=$(mktemp -d)
python3 skills/what-breaks/scripts/impact.py scan --repo "$repo" --base HEAD > "$out/scan.json"
python3 skills/team-memory/scripts/memory.py diff --repo "$repo" --impact "$out/scan.json" --json > "$out/memory.json"
python3 skills/pattern-miner/scripts/mine.py --repo "$repo" --impact "$out/scan.json" --memory "$out/memory.json" --format json > "$out/patterns.json"
python3 skills/what-breaks/scripts/impact.py scan --repo "$repo" --base HEAD --patterns "$out/patterns.json" --memory "$out/memory.json" --format pr
```

To propose a new guideline, select an ID with a `rule` in `patterns.json`. Review the suggested file scope, evidence, rationale and exceptions before authorizing a save.

```bash
python3 skills/team-memory/scripts/memory.py suggest --repo "$repo" --patterns "$out/patterns.json" --candidate ID
```

Each tool accepts explicitly supplied files only. Reports carry the base, revision, scope and digests of evidence files. A changed file can invalidate a report even at the same commit. What Breaks omits stale or unverified context with a warning. Draft and prioritization commands reject those inputs. Regenerate affected reports in order after edits. These checks do not authenticate the report or discover every newly added caller. JSON may include internal paths, short contract labels and decision bodies. Review it before sharing. No command here posts a PR review, adopts a convention or changes global agent settings.

## pqc-audit

> Are we ready for the post-quantum transition, and what do we fix first?

Use the [audit guide](skills/pqc-audit/SKILL.md) to keep three decisions separate.

1. **Inventory and measure.** Collect local evidence first. For a local-only request, leave runtime and endpoint behavior unmeasured. Report the reason for each gap and stop.
2. **Plan after approval.** Recheck old findings, identify owners, prioritize immediate exposures and document rollout, rollback and verification. Check [dated references](skills/pqc-audit/references/timeline.md) before applying a deadline. Distinguish public trust from private PKI.
3. **Implement approved items.** Run the relevant tests and repeat the original measurement. Leave credential rotation to the owner.

Run a local scan with Python 3.8+ and the standard library.

```bash
python3 skills/pqc-audit/scripts/scan_repo.py /path/to/repo --json
```

The scanner returns locations, rule descriptions and sample setting names. It omits source lines and skips its own project-local package. Confirm leads without exposing values. The [measurement guide](skills/pqc-audit/references/measurement.md) covers authorized live checks.

| Helper | Interpretation |
|---|---|
| `scripts/tls_probe.py` | Requires OpenSSL 3.5+. Reports the default negotiation and the separate hybrid-only offer. A timeout leaves that attempt unknown and preserves any prior positive observation. Check the actual trust root before applying a CA policy. |
| `scripts/outbound_kex.py --host HOST` | Use the application's interpreter and an authorized host. Missing group information stays unmeasured. A public comparison needs separate approval and `--cloudflare-trace`. |

For an existing assessment, try “Turn the findings in `pqc-findings.md` into a prioritized remediation plan with verification steps. Leave the code unchanged.”

## Test the standalone packages

Run the offline checks from the repository root with Python 3.10+ and Git. They copy individual skills into temporary directories, build local Git history and check results. No client installation is required. Marketing checks include evidence links, example data and scoring. [Optional live model tests](evals/marketing-angles/README.md) consume model usage separately.

```bash
python3 -m unittest discover -s tests -v
```

See the [client evaluation guide](evals/README.md) for isolated natural, explicit, negative and no-skill trials. The Claude Phase A and B cases stay outside the installed package.

## Repository layout

```text
.claude-plugin/marketplace.json   Claude Code marketplace (one plugin per skill)
skills/<name>/SKILL.md            the skill (Agent Skills spec frontmatter only)
skills/<name>/references/         loaded on demand
skills/<name>/scripts/            optional local tools
skills/<name>/examples/           sample inputs and runnable demos
examples/                         optional combined review and real project results
tests/                            offline unit tests and local Git replay
evals/                            disposable client fixtures and routing checks
evals/pqc-audit/                  Claude plugin cases for activation, audit and planning
evals/marketing-angles/           optional model comparison and recorded results
```

To add another skill, follow these steps.

1. Create `skills/<name>/` with a `SKILL.md`.
2. Register the folder in `.claude-plugin/marketplace.json` with `"source": "./skills/<name>"` and `"skills": ["."]`.
3. Keep frontmatter to the spec fields (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`) so the skill also uploads to claude.ai and the API.

## License

[MIT](LICENSE)

# Skills for codebase decisions

Which client breaks if an API returns a new status? Why did three fixes remove the same call? Did the team already settle the retry policy?

These [Agent Skills](https://agentskills.io/specification) give Claude Code, Codex and Gemini CLI a way to answer with files, commits and recorded decisions. Each folder works on its own.

| Skill | Ask your agent | What you get |
|---|---|---|
| [what-breaks](skills/what-breaks/SKILL.md) | “What would break if we returned `pending` instead of `failed`?” | Affected consumers, evidence, unknowns and focused checks. [Sample report](skills/what-breaks/examples/report.md) |
| [pattern-miner](skills/pattern-miner/SKILL.md) | “What mistake do we keep fixing?” | Ranked candidates with file locations and supporting commits. [Git demo](skills/pattern-miner/examples/demo.py) |
| [team-memory](skills/team-memory/SKILL.md) | “What decisions does this diff touch?” | Relevant decisions, trade-offs, conflicts and risks stored in the project. [Sample decision](skills/team-memory/examples/decision.json) |
| [pqc-audit](skills/pqc-audit/SKILL.md) | “Are we ready for post-quantum crypto?” | A measured inventory, a prioritized plan and approval gates for fixes. [Details](#pqc-audit) |

## Install one skill

Choose the skill you want. The first three helpers use Python 3.10+ and the standard library. Use Git for history and revision comparisons. They run locally without an API key or a separate server. See [pqc-audit](#pqc-audit) for its own requirements.

**Claude Code** — add the marketplace once, then run the install line for each skill you want.

```text
/plugin marketplace add kivancu/skills
/plugin install what-breaks@kivancu-skills
/plugin install pattern-miner@kivancu-skills
/plugin install team-memory@kivancu-skills
/plugin install pqc-audit@kivancu-skills
```

**Codex and other clients** — with the [skills CLI](https://github.com/vercel-labs/skills), choose a command below. Replace `codex` with `claude-code` or `gemini-cli` for another client. Add `-g` for a user-level installation.

```bash
npx skills add kivancu/skills --skill what-breaks -a codex
npx skills add kivancu/skills --skill pattern-miner -a codex
npx skills add kivancu/skills --skill team-memory -a codex
npx skills add kivancu/skills --skill pqc-audit -a codex
```

**Gemini CLI** — substitute the desired folder name.

```bash
gemini skills install https://github.com/kivancu/skills --path skills/what-breaks
```

**Manual install** — copy one complete `skills/<name>/` folder into `.agents/skills/` in your project or into the skills directory of your preferred client. Keep its scripts, references and examples together.

## Try the examples locally

From a checkout of this repository, run any example independently. The examples use synthetic data. The history and memory demos create disposable projects.

### What Breaks

> Use `$what-breaks` to check this payment timeout change. Which readers still assume a terminal status? Give me a release check for each risk.

The [example checkout](skills/what-breaks/examples/shop/checkout.py) returns `pending`. Its [receipt renderer](skills/what-breaks/examples/shop/receipt.py) accepts only `paid` and `failed`, so a timeout raises `KeyError`. The external reconciliation job remains an open question.

```bash
python3 skills/what-breaks/scripts/impact.py scan --repo skills/what-breaks/examples/shop --symbol capture_status
python3 skills/what-breaks/scripts/impact.py render skills/what-breaks/examples/report.json --repo skills/what-breaks/examples/shop
```

The agent investigates the change. The scanner finds possible references. The renderer checks that cited files and lines exist and that the report is internally consistent. A reviewer still needs to judge the reasoning. [How the nine areas work](skills/what-breaks/references/review.md)

### Pattern Miner

> Use `$pattern-miner` on the last six months of fixes. Which repeated changes justify a regression test? Show me the commits and one possible false positive.

```bash
python3 skills/pattern-miner/examples/demo.py
```

Three adapters replace `client.charge` in three separate fixes. The demo groups those changes into one review candidate. It points to the deleted lines in each parent revision. Real scans also look for duplicated blocks, inconsistent exception handling and missing test filenames. [Signals and limits](skills/pattern-miner/references/signals.md)

### Team Memory

> Use `$team-memory` to recall decisions for `src/checkout/receipt.py`. Show me the rationale and anything still disputed.

```bash
python3 skills/team-memory/examples/demo.py
```

The receipt change brings back the decision to wait for reconciliation before offering another payment. The example checks the generated index, core decisions and risk register.

In a real project, `capture` previews by default. An approved `--write` saves Markdown under `docs/memory/`. Share those files through your normal Git review so teammates and other tools can read them. [Record format and maintenance](skills/team-memory/references/records.md)

## pqc-audit

> Are we ready for the post-quantum transition, and what do we fix first?

Nine companies have publicly pledged to move to post-quantum cryptography: Amazon, Anthropic, Apple, Cloudflare, Google, Meta, Microsoft, OpenAI and Oracle ([joint statement, 2026-12-02](https://www.anthropic.com/news/joint-statement-post-quantum-cryptography)). From **2027-03-15**, Chrome stops trusting certificate chains that contain an ECDSA P-256 CA key. NIST IR 8547 deprecates RSA and ECC after 2030 and disallows them after 2035. Most of what a typical service needs is mundane but easy to get wrong:

- a TLS stack that negotiates hybrid ML-KEM
- a certificate chain without a P-256 CA
- an edge that doesn't pin classical curves
- the crypto hygiene problems an audit finds along the way

`pqc-audit` makes an agent do this methodically.

**Three phases, each ending in a stop for your approval:**

1. **Inventory and measure** (read-only). Runs a static scan with `file:line` evidence, then measures behavior directly:
   - live TLS probes of your hosts: negotiated group, hybrid-PQ acceptance, the key type of every certificate in the chain
   - the key exchange each runtime image actually negotiates
   - datastore TLS enforcement
   - SSH key exchange

   The output is a findings table with a risk class, deadline and priority for each item, plus what was clean and what could not be measured.
2. **Plan** (read-only). Orders the work:
   - exploitable-now issues first: disabled certificate verification, plaintext tokens, live credentials in sample files
   - then dated deadlines and harvest-now-decrypt-later exposure
   - then crypto agility

   Each item comes with a rollout, a rollback and a "done" proof.
3. **Implement.** One PR per approved item. Each fix is proven by re-running the measurement that found the problem.

**Bundled tools** (Python 3.8+, standard library only):

| Script | Purpose |
|---|---|
| `scripts/scan_repo.py` | Static leads across languages and config. It covers disabled TLS verification, pinned curve lists that block hybrid PQ, datastore links without TLS, base images, bundled TLS stacks, weak primitives, plaintext secret columns, real-looking credentials in sample files (values masked) and quantum-vulnerable signatures. It handles a 30k-file repo in about a minute. |
| `scripts/tls_probe.py` | For each host: TLS version, negotiated group, whether it accepts `X25519MLKEM768`, and the key type of every certificate including the trust-store root. Flags `ca-key-ec-p256`, `no-hybrid-pq` and more. Needs an OpenSSL 3.5+ CLI. |
| `scripts/outbound_kex.py` | Run it inside a runtime image to see the key exchange that image's Python actually negotiates. |

Example probe output:

```text
| target                 | protocol | negotiated group | hybrid PQ accepted | chain (leaf → root)                      | flags                       |
| www.cloudflare.com:443 | TLSv1.3  | X25519MLKEM768   | yes                | EC P-256 → EC P-256 (CA) → EC P-384 (CA) | ca-key-ec-p256              |
| github.com:443         | TLSv1.3  | X25519           | no                 | EC P-256 → EC P-256 (CA) → EC P-384 (CA) | ca-key-ec-p256, no-hybrid-pq |
```

**Safety by design:**
- Phases A and B never change anything.
- It probes only hosts the project owns, with a few handshakes each.
- It never prints secret values.
- It asks before it touches production or a secret store.
- It never rotates credentials or changes DNS, CDN or certificates without an explicit yes.

**Facts are dated.** Every date and version in `references/` was checked against a primary source as of 2026-12-12, with the source linked. The skill tells the agent to re-verify a date before writing it into a deliverable.

**Try it:** open a repository in your agent and say *"Are we ready for post-quantum crypto?"*

## Test the three standalone helpers

Run the offline checks from the repository root with Python 3.10+ and Git. They copy individual skills into temporary directories, build local Git history and check results. No client installation is required.

```bash
python3 -m unittest discover -s tests -v
```

## Repository layout

```text
.claude-plugin/marketplace.json   Claude Code marketplace (one plugin per skill)
skills/<name>/SKILL.md            the skill (Agent Skills spec frontmatter only)
skills/<name>/references/         loaded on demand
skills/<name>/scripts/            optional local tools
skills/<name>/examples/           sample inputs and runnable demos
skills/<name>/evals/              test cases (claude plugin eval layout); not part of the installed skill
```

To add another skill, follow these steps.

1. Create `skills/<name>/` with a `SKILL.md`.
2. Register the folder in `.claude-plugin/marketplace.json` with `"source": "./skills/<name>"` and `"skills": ["."]`.
3. Keep frontmatter to the spec fields (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`) so the skill also uploads to claude.ai and the API.

## License

[MIT](LICENSE)

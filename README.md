# skills

Agent skills that measure before they claim and ask before they change anything.

Each skill follows the open [Agent Skills](https://agentskills.io/specification) format: a `SKILL.md` plus optional `references/` and `scripts/`. They work in Claude Code, Codex, Gemini CLI and any other client that reads Agent Skills.

| Skill | What it does |
|---|---|
| [`pqc-audit`](skills/pqc-audit/) | Post-quantum (PQC) readiness and crypto-hygiene audit for a codebase and the services it runs. It measures, then plans, then fixes with approval. |

## Install

**Claude Code** (plugin marketplace):

```text
/plugin marketplace add kivancu/skills
/plugin install pqc-audit@kivancu-skills
```

**Any agent** (via the [`skills`](https://github.com/vercel-labs/skills) CLI; Node 22.20+):

```bash
npx skills add kivancu/skills --skill pqc-audit -a claude-code   # or -a codex, -a gemini-cli; add -g for a global install
```

**Codex** (manual): copy `skills/pqc-audit/` to `~/.agents/skills/pqc-audit/` (user-level) or `.agents/skills/pqc-audit/` (repo-level). Then run `$pqc-audit` or just ask about PQC readiness.

**Gemini CLI**:

```bash
gemini skills install https://github.com/kivancu/skills --path skills/pqc-audit
```

Google is replacing Gemini CLI with Antigravity CLI, which also reads Agent Skills. For it, copy the folder into `.agents/skills/`.

**Manual, any client**: copy `skills/<name>/` into your client's skills folder: `~/.claude/skills/`, `~/.agents/skills/` or `~/.gemini/skills/`.

---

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

## Repository layout

```text
.claude-plugin/marketplace.json   Claude Code marketplace (one plugin per skill)
skills/<name>/SKILL.md            the skill (Agent Skills spec frontmatter only)
skills/<name>/references/         loaded on demand
skills/<name>/scripts/            executed, not loaded
skills/<name>/evals/              test cases (claude plugin eval layout); not part of the installed skill
```

To add a skill:
1. Create `skills/<name>/` with a `SKILL.md`.
2. Add an entry to `marketplace.json` with `"skills": ["./skills/<name>"]`.
3. Keep frontmatter to the spec fields (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`) so the skill also uploads to claude.ai and the API.

## License

[MIT](LICENSE)

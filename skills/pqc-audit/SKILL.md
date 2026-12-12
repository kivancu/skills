---
name: pqc-audit
description: Post-quantum cryptography (PQC) readiness and crypto-hygiene audit for a codebase and the services it runs, in three gated phases - measure, plan, then fix with approval. Measures hybrid ML-KEM (X25519MLKEM768) on inbound TLS, CA chains hit by Chrome's 2027-03-15 ECDSA P-256 CA distrust, the OpenSSL each runtime image links, datastore and broker links, disabled certificate verification, plaintext tokens at rest, weak primitives and SSH key exchange. Delivers an evidence-backed findings table, a prioritized plan and one PR per approved item. Use whenever the user mentions post-quantum, PQC, quantum-safe or quantum-resistant crypto, ML-KEM, Kyber, harvest-now-decrypt-later, Q-Day, CNSA 2.0, NIST IR 8547, a crypto inventory or CBOM, crypto agility, the joint industry PQC statement, or asks whether their stack, TLS or certificates are ready for the PQC transition - even a bare 'are we affected?'. Also for 'PQC hazırlığı', 'kuantum sonrası kriptografi'.
license: MIT
compatibility: Needs shell access. Bundled scripts need Python 3.8+; live TLS probes need an OpenSSL 3.5+ CLI or Docker. Facts are dated 2026-12-12; re-verify dates before quoting them.
metadata:
  author: kivancu
  version: "1.0.0"
  facts-as-of: "2026-12-12"
---

# PQC readiness audit

Find out how far a codebase and the services it runs are from the post-quantum transition, fix what matters first, and prove each fix with the same measurement that found the problem.

The work runs in three phases with a stop for the user's approval after each:

- **A. Inventory and measure** (read-only) → findings report → stop
- **B. Plan** (read-only) → prioritized plan and open decisions → stop
- **C. Implement** approved items, one PR each, each proven by re-measuring

Start with Phase A unless the user names a phase or a list of approved items ("Phase B", "Phase C: 1, 3").

## Why this order

- **Harvest now, decrypt later.** TLS traffic recorded today can be decrypted once a cryptographically relevant quantum computer exists. Key exchange is therefore the urgent part, and the fix is cheap and mainstream: the hybrid TLS 1.3 group `X25519MLKEM768` (RFC 10024), which OpenSSL 3.5+, Go 1.24+, current Node, BoringSSL, all major browsers and most CDNs already negotiate by default.
- **Signatures can wait, dated rules cannot.** A quantum computer has to exist before anyone can forge a signature, so certificates and JWTs mostly need an inventory now. The exception is dated rules. Chrome stops trusting CA chains that contain an ECDSA P-256 CA key on **2027-03-15**, and NIST deprecates RSA and ECC after 2030 and disallows them after 2035.
- **Fix today's holes first.** An audit like this usually also finds problems that can be exploited now: certificate verification turned off, tokens stored in plaintext, live credentials in sample files. These come before any quantum work.

Dates, sources and the per-runtime facts are in `references/timeline.md` and `references/runtimes.md`. They are dated 2026-12-12. Before you put a date or version into a deliverable, re-check it if you have web access; otherwise write "as of 2026-12-12".

## Ground rules (every phase)

- **Read-only until Phase C.** Phases A and B change no code, config, infrastructure, DNS, certificate, secret or data. Each phase ends with a report and a stop, because the user decides what gets fixed and in what order.
- **Probe only what the project owns or operates.** That means its own domains and endpoints, plus one well-known public endpoint for the outbound test. A probe is one or a few TLS handshakes or one GET. No port scans, no load and no fuzzing. If the user has not said which hosts are theirs, derive the list from config and DNS and show it in the report.
- **Never surface secret values.** Do not print them, log them, paste them into a report or a ticket, or commit them. Name the key and its location; `scripts/scan_repo.py` masks values for you. Ask before you read a secret store, vault or Kubernetes secret, or touch production, even read-only. Use read-only credentials where they exist.
- **Evidence for every claim.** Back each claim with `file:line` or with the command you ran plus the relevant output line. Label anything else as a hypothesis. A scanner hit is a lead until you have opened the line.
- **Prefer "not measured" to a guess.** Write "not measured: <reason>" rather than guessing. First look for a direct behavioral test. For example, connecting with `sslmode=disable` shows whether a database actually enforces TLS.
- **The project's own rules win.** Read AGENTS.md, CLAUDE.md, CONTRIBUTING, ADRs and branch/PR conventions first. They override this skill on specifics.
- **Retry a failing command at most twice.** After that, record the failure and move on.
- **Delegate wide exploration if you can.** If you can run subagents, split broad discovery by surface. Merge their results yourself and confirm each delegated claim with one piece of direct evidence before reporting it.

## Phase A: Inventory and measure

### 1. Orient (about 10 minutes of reading, not a crawl)

- Read the project's agent and contributor instructions.
- Map the deployment: Dockerfiles, compose, Kubernetes/Helm, Terraform/CloudFormation/CDK, CI workflows.
- Write down every runtime image, where TLS terminates for each public hostname (CDN, load balancer, ingress or the app), and every datastore, broker and external API the code talks to.

### 2. Static scan

```bash
python3 <skill-dir>/scripts/scan_repo.py <repo-root>            # markdown summary + leads
python3 <skill-dir>/scripts/scan_repo.py <repo-root> --only tls-verify-off,secret-storage --json
```

It reports leads by rule:

- `tls-verify-off`, `tls-config-pin`, `datastore-plain`
- `base-image`, `bundled-tls`
- `weak-crypto`, `at-rest-crypto`, `secret-storage`, `sample-secret`
- `pq-vulnerable-sig`

Each lead is tagged code, test or doc. Triage every high and medium lead by opening the line. `references/surfaces.md` lists, per surface, what counts as a real finding and the common false positives: MD5 used as a cache key, `redis://localhost` in CI, `verify=False` in a test double.

### 3. Measure each surface

Use `references/measurement.md` for the exact commands and how to read their output. Cover each of these surfaces, or say why you could not:

1. **Inbound TLS.**
   - Run `python3 scripts/tls_probe.py host …`. It reports the negotiated group and whether the server accepts hybrid PQ.
   - It also lists every certificate's key with flags: `no-hybrid-pq`, `ca-key-ec-p256`, `not-tls1.3` and others.
   - Attribute each result to the component that terminates TLS, because that is where the fix goes.
2. **Outbound TLS, per runtime image.**
   - Run `scripts/outbound_kex.py` with the interpreter inside each image (the app, workers, cron jobs, ML jobs, sidecars).
   - For non-Python runtimes, use the one-liners in `references/measurement.md`.
   - Note any dependency that bundles its own TLS stack (binary DB drivers, gRPC, JVM, Go, Node). For those clients the system OpenSSL is not the answer.
3. **Internal links: datastores, brokers, caches, internal services.** For each one, answer four questions:
   - Is TLS on?
   - Is the certificate verified?
   - Does the server refuse plaintext?
   - Could the link negotiate a hybrid PQ group? For example, PostgreSQL 18's `ssl_groups` defaults to classical groups only.
4. **Disabled certificate verification.** For each real hit, test whether the target verifies with the standard CA bundle. Usually it does, and the disable is historical.
5. **Data at rest.**
   - Which fields are encrypted, with which algorithm and key handling? Is there a key version, and can keys rotate?
   - Which tokens or secrets sit in plaintext columns or plaintext JSON?
6. **Sample and fixture secrets.** Find real-looking credentials in `.env.example`, fixtures and seeds. Report the key name and location only.
7. **SSH and signatures (inventory only).**
   - OpenSSH versions and any `KexAlgorithms` overrides.
   - JWT/JWS algorithms, OIDC/SAML signing, webhook HMACs, code and image signing, deploy keys.
8. **Build and CI.**
   - Base images and their digests.
   - Distro names hard-coded in workflows (apt sources, security mirrors).
   - Lock-refresh jobs.
   - EOL distros. Debian 11 LTS ended 2026-08-31; OpenSSL 1.1.1 and 3.0 are out of upstream support.

### 4. Pitfalls that produce wrong findings

- **Laptop OpenSSL ≠ image OpenSSL ≠ the TLS stack your client uses.** Measure on the running stack. `openssl s_client` tells you about the CLI, not about your HTTP client.
- **macOS ships LibreSSL as `openssl`**, which cannot negotiate ML-KEM. Use a Homebrew OpenSSL 3.5+ or a container for probes.
- **The leaf key does not decide the Chrome rule; the CA keys do.** A P-256 leaf under a P-384 chain is fine, and a P-384 leaf under a P-256 intermediate is not.
- **A DNS record does not mean a host is live.** Show that it answers, and say whether it serves traffic, before you rank it.
- **"The link is unencrypted" needs a server-side test**, because the server may enforce TLS that the client config does not show.
- **One base image ≠ all images.** Worker and ML images often lag the main one.
- **Pinned group lists silently disable PQ.** Watch for nginx `ssl_ecdh_curve`, Go `CurvePreferences`, Node `ecdhCurve`, `jdk.tls.namedGroups`, PostgreSQL `ssl_groups`, AWS listener policies set in infrastructure-as-code, and curl `--curves`.
- **Grep counts are leads, not measurements.** Use word boundaries and open a sample of hits before quoting a number.

### 5. Phase A report, then stop

Use exactly this structure:

```markdown
# PQC readiness: Phase A findings (<repo>, <date>)

## Summary
<3-5 sentences: overall posture, the most urgent items, the dated deadline that applies>

## Findings
| # | Surface | Finding | Evidence | Risk class | Deadline | Priority | Effort |
|---|---|---|---|---|---|---|---|
| 1 | Outbound TLS | Worker image links OpenSSL 3.0.13 → classical key exchange only | `docker/worker.Dockerfile:1` (ubuntu:24.04); `outbound_kex.py`: `group: X25519` | HNDL | none (CNSA 2.0 prefers by 2025) | P1 | M |

## Measured and clean
<one line per surface that was checked and is fine, with the evidence>

## Not measured
<what, why, and what access would settle it>

## Assumptions and hypotheses

## Next
Reply "Phase B" for a remediation plan, or say which findings to drop.
```

Risk classes:

- **Exploitable now**: verification off, plaintext secrets, live credentials in the repo.
- **Dated deadline**: Chrome P-256 CA, an EOL OS or OpenSSL.
- **HNDL**: classical key exchange on traffic that carries data worth decrypting later.
- **Agility**: algorithm or key choices that make a future switch expensive.
- **Watch**: signatures and PKI; inventory only.

## Phase B: Plan (after approval, still read-only)

If you are planning from an earlier findings report rather than from this session's Phase A, re-open every line it cites first. A report is a snapshot: line numbers drift, and items listed as "clean" can be wrong. Correct the report where it is wrong and say so.

Order the work by these priorities:

- **P0: Exploitable now.** Turn TLS verification back on, encrypt stored tokens, remove real credentials. Rotating a leaked credential is the user's job; say so and do not do it.
- **P1: Dated deadlines and HNDL exposure.** Move off P-256 CA chains before 2027-03-15 (mobile apps that pin an intermediate need an app release first). Upgrade runtime images to a TLS stack that negotiates hybrid PQ. Enable hybrid PQ at the edge. Fix plaintext or unverified links that cross untrusted networks.
- **P2: Agility.** Keep a single crypto access point. Store an algorithm and key version with every ciphertext. Use AES-256 for long-lived data at rest (CNSA 2.0). Make key rotation testable.
- **P3: Watch.** Keep an inventory of signatures and PKI (ML-DSA migration when your IdP, CA and libraries support it), and a cryptographic bill of materials if the org wants one.

P0 items land before P1 work starts. If a long P0 item, such as a staged data migration, would hold up P1 for weeks, you may run them in parallel. Say so explicitly in the plan and give the reason.

For each item, write:

- the target state
- the files and systems that change
- the long-term-correct approach and why (not the quickest patch)
- rollout and rollback
- tests
- the **"done" proof**: the measurement that showed the problem, re-run, showing it fixed
- dependencies
- effort
- any decision the user must make

`references/remediation.md` has playbooks for the common items: edge PQ, CA chain replacement, base-image upgrade, re-enabling verification, encrypting tokens at rest, datastore TLS, SSH.

If an item moves data, sequence it as expand → dual-write → backfill (idempotent, resumable) → read with fallback → enforce → clean up. Every step must be deployable and reversible on its own.

End Phase B with at most five open decisions, each with your recommendation and why. If the user named an issue tracker and approves, open one ticket per item following the project's ticket conventions, then read each ticket back to confirm it was created as intended. Then stop.

## Phase C: Implement (approved items only, in order)

- Follow the project's branch, commit and PR conventions. Default to one item per branch and PR.
- Show red first. Reproduce the problem with a test or the measurement, make the change, then show the same check green. Put the before and after in the PR description.
- Run the narrowest tests that cover the change. Leave full-suite runs to CI.
- Stop and ask before any of these:
  - adding a dependency
  - a schema change or migration
  - deleting files
  - rotating a key or secret
  - changing DNS, CDN or certificates
  - writing to production
  - disabling or skipping a test or check
  - force-pushing or merging
  - a heavy image build on a shared machine
- After each step, print one line: `✅ <what is done>: <evidence>`.
- An item is **done** when three things hold: the re-run measurement shows the fixed state, the tests are green, and the PR is open with a "How to test" section.

## Reference files

Read these as needed; each one is self-contained:

- `references/surfaces.md`: what to inventory per surface, and how to triage each scanner rule (real finding vs false positive). Read it during Phase A step 2.
- `references/measurement.md`: commands per surface and how to read their output. Covers inbound, outbound per runtime (Python, Node, Go, Java, curl), PostgreSQL/Redis/MySQL/Kafka, SSH, and cloud load-balancer policies. Read it during Phase A step 3.
- `references/runtimes.md`: which stacks negotiate hybrid PQ by default, distro OpenSSL versions, and managed edge and load-balancer support. Read it when you interpret outbound results or choose an upgrade target.
- `references/remediation.md`: playbooks for Phases B and C.
- `references/timeline.md`: dated facts with primary sources (Chrome, NIST, CNSA 2.0, EO 14412, the 2026-12-02 joint industry statement). Read it before you write a deadline into any deliverable.

Bundled scripts (stdlib Python; run them with `-h` for usage):

- `scripts/scan_repo.py`: static leads with `file:line`; masks secret values.
- `scripts/tls_probe.py`: inbound TLS group, hybrid-PQ acceptance and chain key types. Needs OpenSSL 3.5+.
- `scripts/outbound_kex.py`: run inside a runtime image to see the key exchange its Python negotiates.

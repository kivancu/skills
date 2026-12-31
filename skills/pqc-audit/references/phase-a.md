# Phase A inventory and report

### 1. Orient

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

Each lead is tagged code, test or doc. Triage high and medium leads using safe context. Never print a candidate line or its values. For sensitive files extract only structural facts, such as the setting name, whether verification is disabled, and the file and line. Mark anything you cannot confirm as unverified. `references/surfaces.md` lists, per surface, what counts as a real finding and the common false positives: MD5 used as a cache key, `redis://localhost` in CI, `verify=False` in a test double.

### 3. Measure each surface

Use `references/measurement.md` for the exact commands and how to read their output. Cover each of these surfaces, or say why you could not:

1. **Inbound TLS.**
   - Run `python3 scripts/tls_probe.py host …`. It reports the negotiated group and the outcome of the separate hybrid-only offer. A timeout leaves the second attempt unknown. Retain any hybrid group already observed.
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
   - EOL distros. Verify end dates in the runtime references and vendor support policy.

### 4. Pitfalls that produce wrong findings

- **Laptop OpenSSL ≠ image OpenSSL ≠ the TLS stack your client uses.** Measure on the running stack. `openssl s_client` tells you about the CLI, not about your HTTP client.
- **macOS ships LibreSSL as `openssl`**, which cannot negotiate ML-KEM. Use a Homebrew OpenSSL 3.5+ or a container for probes.
- **Check Chrome Root Store applicability first.** Check CA keys, including intermediates and the root. A leaf alone does not establish exposure. Exclude locally trusted private PKIs from this specific policy. If the root is unknown, mark applicability unknown.
- **A DNS record does not mean a host is live.** Show that it answers, and say whether it serves traffic, before you rank it.
- **"The link is unencrypted" needs a server-side test**, because the server may enforce TLS that the client config does not show.
- **One base image ≠ all images.** Worker and ML images often lag the main one.
- **Pinned group lists silently disable PQ.** Watch for nginx `ssl_ecdh_curve`, Go `CurvePreferences`, Node `ecdhCurve`, `jdk.tls.namedGroups`, PostgreSQL `ssl_groups`, AWS listener policies set in infrastructure-as-code, and curl `--curves`.
- **Grep counts are leads.** Use word boundaries and inspect safe structural evidence on a sample before quoting a number.

### 5. Phase A report, then stop

Before returning the report, check that each priority and claim is supported.

- Put application calls with disabled certificate verification first under **P0 · Exploitable now**. Cite the application file and line alone in the finding. Test doubles and assertions belong outside the findings table, even when they assert the same behavior.
- Distinguish configuration from deployed behavior. Reading a Dockerfile or curve list cannot establish the running library, negotiated group or public trust path. When no handshake was observed, state that live readiness remains unverified.
- For any Chrome CA discussion, include the trust boundary in the actual report. Verify the served chain, intermediates and trust anchor. The policy applies to chains ending at a Chrome Root Store root. Locally trusted private PKI is excluded. Unknown root means unknown applicability. Consult [the dated source](timeline.md) before quoting a date.

Use this report layout.

```markdown
# PQC readiness: Phase A findings (<repo>, <date>)

## Summary
<Observed posture, most urgent exposure, key gaps and any verified applicable deadline>

## Findings
| # | Surface | Finding | Evidence | Risk class | Deadline | Priority | Effort |
|---|---|---|---|---|---|---|---|
| 1 | <surface> | <confirmed behavior and impact> | <application file and line or measurement> | <risk> | <if applicable> | <priority> | <effort> |

## Leads and excluded examples
<Unconfirmed signals and why any test-only examples were excluded>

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

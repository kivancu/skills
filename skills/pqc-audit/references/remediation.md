# Remediation playbooks

Each playbook gives:
- the **long-term-correct** change
- the order that keeps every step deployable and reversible
- the **"done" proof**, which is the measurement that found the problem, re-run

Adapt to the project's own conventions. They win.

## Contents
1. Re-enable TLS verification (P0)
2. Encrypt tokens and secrets at rest (P0)
3. Remove real credentials from sample files (P0)
4. Replace a P-256 CA chain (P1 for in-scope chains, see [timeline](timeline.md))
5. Upgrade runtime images to a PQ-capable TLS stack (P1)
6. Turn on hybrid PQ at the edge (P1)
7. Datastore and broker links (P1/P2)
8. SSH (P1/P2)
9. Crypto agility and at-rest algorithm (P2)
10. Signatures and PKI (P3)

## 1. Re-enable TLS verification
1. For each real hit, find out why it was disabled (`git log -S 'verify=False' -- <file>`) and whether the target now verifies with standard CAs (`tls_probe.py target`). It usually does.
2. Fix it in one of three ways:
   - remove the flag
   - for a private CA, pass that CA's bundle explicitly (`verify="/etc/ssl/private-ca.pem"`, `RootCAs`, a truststore)
   - fix the hostname mismatch at its source

   Never trade one disable for another, such as a broader `CERT_NONE` or a monkeypatch.
3. Remove the warning suppression that hid it (`urllib3.disable_warnings`).
4. **Guard.** Add a test or lint that fails when verification is disabled in non-test code, scoped the same way the scanner's `tls-verify-off` rule is. A one-time fix regresses; a guard does not.
5. **Done** when the scanner shows no `tls-verify-off` lead in code, the call works against the real endpoint, and the guard test is green.

## 2. Encrypt tokens and secrets at rest
**Target.** Every token or secret column is written only as ciphertext. Each ciphertext carries an algorithm and key-version prefix, and one accessor is the only code that encrypts or decrypts.

**Choices to put to the user (with a recommendation):**
- **A transparent encrypted field type** (encrypts on save, decrypts on load). Callers stay unchanged; best when many call sites read the value.
- **An explicit accessor** (`get_token()` / `set_token()`). More visible; best when there are few call sites.
- Either way, keys come from KMS or a secret manager (envelope encryption), not a hard-coded constant.

**Sequence (each step ships on its own):**
1. **Expand.** Add the encrypted column, or teach the field to read both formats: detect ciphertext by its prefix, otherwise treat the value as legacy plaintext.
2. **Dual-write.** During mixed deployments keep the new ciphertext and legacy columns in sync. Test both reader versions. For an in-place migration deploy readers for both formats everywhere before enabling ciphertext writes.
3. **Backfill.** Encrypt legacy rows in resumable batches without overwriting newer writes. Log counts only. A second pass over the same completed batch must change zero rows.
4. **Switch reads.** Prefer ciphertext and allow fallback only for unmigrated rows. Test legacy reads and rejection of tampered ciphertext. Monitor fallback counts and keep the previous compatible reader available.
5. **Enforce.** Once missing ciphertext and fallback counts are zero for all populated fields, stop legacy writes and reads. Test a ciphertext-only write with the rollback reader.
6. **Clean up.** Retire plaintext columns after the rollback window. Verify a round-trip and key rotation under a new key version.

**Tests:** round-trip; legacy plaintext is still read during migration; tampered ciphertext is rejected; logs and errors never include the value.

**Done** when the plaintext count is 0, every writer goes through the accessor (grep shows no direct writes), and the rotation test is green.

## 3. Remove real credentials from sample files
1. Replace the value with a placeholder such as `changeme` or `<set-in-secret-manager>`, and document where the real value lives.
2. Tell the owner the value must be **rotated**, because it is in git history. Do not rotate it yourself. Rewriting history is the owner's decision.
3. Add a secret scanner (gitleaks, trufflehog, or the host's push protection) to CI if there is none.
4. **Done** when the current-tree scan clears the named setting and the owner confirms the old key ID is revoked and the replacement passes an authorized service check. A clean file alone cannot prove revocation.

## 4. Replace a P-256 CA chain
1. For each `ca-key-ec-p256` lead, complete the [current policy and chain checks](timeline.md) first. Stop at evidence collection unless both confirm an affected host. Keep unverified deadlines and certificate changes out of the plan.
2. **Find who controls issuance.** A CDN-managed edge certificate (Cloudflare, CloudFront/ACM, Google-managed) follows the provider's own migration; check their notice and whether a certificate-authority setting exists. ACME automation can switch to a chain or CA whose intermediate and root are P-384 or RSA. Manually bought certificates need a reissue.
3. **Pinned clients first.** Ship app or SDK releases that accept the new chain before you switch, or pin the SPKI of a stable non-P-256 root.
4. **Switch staging first, then production.** Roll back only to a chain still trusted by the affected clients.
5. **Done** when `tls_probe.py HOST` shows a verified chain and a fresh Chrome path check confirms a trusted root with no affected CA keys for every targeted hostname. Re-check after automated renewals because some providers alternate chains.

## 5. Upgrade runtime images to a PQ-capable TLS stack
**Target.** Every runtime negotiates `X25519MLKEM768` on outbound TLS. See `runtimes.md` for targets: Debian 13 trixie, Ubuntu 26.04, Alpine 3.25, RHEL 10.1, Go ≥ 1.24, Node ≥ 22.20/24.5, JDK 27, rustls ≥ 0.23.27 with aws-lc-rs.

**Steps:**
1. In one PR, change every `FROM` line (with its digest), every hard-coded distro name (apt sources, security mirrors in CI, lock-refresh base tags, devcontainers), and any second or third Dockerfile (workers, ML).
2. Rebuild. If builds are heavy and the machine is shared, ask before building locally; CI may be the right place.
3. Diff the packages that matter: libssl/openssl, libpq, glibc, ca-certificates, and anything that changed soname. Debian 13 brought the 64-bit `time_t` transition, which renamed many `lib*t64` packages.
4. Rebuild or re-lock native wheels and modules against the new base. Decide what to do with bundled stacks (psycopg-binary, grpcio) explicitly: keep them (their own TLS version) or switch to system builds.
5. Run the narrow tests for the touched services, then `outbound_kex.py` (or the per-runtime one-liner) **inside the new image**.
6. Roll out with a canary. Rollback means redeploying the previous image digest.
7. Remove pinned group lists that exclude `X25519MLKEM768`: Go `CurvePreferences`, Node `ecdhCurve`, `jdk.tls.namedGroups`.

**Done** when each rebuilt image passes its service tests and its runtime reports the expected hybrid group against an approved hybrid peer. Record each digest and group separately. A missing group leaves that image unmeasured.

## 6. Turn on hybrid PQ at the edge
- **Managed CDN or load balancer.**
  - Cloudflare, CloudFront viewer, GCP and Azure Front Door defaults already include it. Check that nobody overrode them.
  - On AWS ALB/NLB, set a `ELBSecurityPolicy-TLS13-*-PQ-*` policy **explicitly in infrastructure-as-code**, because the IaC default is not PQ.
- **Self-run nginx, HAProxy or Envoy.** Run on a base whose OpenSSL is 3.5+ (or BoringSSL/AWS-LC), and remove pinned curve lists or put `X25519MLKEM768` first. Keep TLS 1.3 enabled.
- **Origin legs.** CDN→origin is a separate TLS connection with its own settings. Measure it from the CDN's documented origin-TLS settings, or from a host with the same stack.
- **Done** when `tls_probe.py` shows `X25519MLKEM768` negotiated on every public hostname.

## 7. Datastore and broker links
- **PostgreSQL.**
  - Client: `sslmode=verify-full` with the provider's CA bundle. For RDS, the regional bundle is at `https://truststore.pki.rds.amazonaws.com/<region>/<region>-bundle.pem`.
  - Server: enforcement (`rds.force_ssl=1`, `hostssl` in `pg_hba.conf`).
  - Pooler: set both legs, `client_tls_*` and `server_tls_sslmode`.
  - Hybrid PQ: PostgreSQL 18 `ssl_groups = 'X25519MLKEM768:X25519:prime256v1'`, with OpenSSL ≥ 3.5 on both ends.
- **Redis/Valkey.** Use `rediss://` and enable TLS on the server. Managed in-transit encryption (for example ElastiCache) often requires a new cluster, so plan a cutover.
- **Kafka** `SASL_SSL`/`SSL`; **MongoDB** `tls=true`; **ClickHouse** 8443/9440 with `secure=True`; **AMQP** `amqps://`.
- **Inside a cluster,** service-mesh mTLS is an alternative to per-client TLS. Record which one you chose.
- **Database proof.** Use the application session view (`pg_stat_ssl` or `Ssl_version`) to confirm TLS. Verify that a wrong hostname and a plaintext connection fail in the enforcement test.
- **Broker proof.** Repeat a client operation on each broker using its real client configuration. For Redis, expect `PING` over verified TLS to return `PONG`. An untrusted CA must fail verification and a plaintext client must be refused once enforcement is enabled.

## 8. SSH
- Run OpenSSH ≥ 10.0 on clients, bastions, CI runners and servers you control.
- Remove `KexAlgorithms` overrides that exclude `mlkem768x25519-sha256` and `sntrup761x25519-sha512`.
- **Done** when `ssh -v` shows a PQ key exchange to every host you manage.

## 9. Crypto agility and the at-rest algorithm
- Route all symmetric encryption through one module that writes `alg:keyversion:ciphertext` (or a structured envelope).
- Move long-lived data to AES-256-GCM (or a vetted construct such as AES-GCM-SIV) when the policy calls for CNSA-style strength. Rotate by re-encrypting under the new version.
- A cryptographic bill of materials (CycloneDX CBOM) is the inventory format to use if the org asks for one.

## 10. Signatures and PKI (watch)
- Make sure JWT/JWS keys rotate by `kid` without downtime, and that verifiers accept a key set rather than a single key.
- Track ML-DSA support in your IdP, CA, signing tools and libraries. When it lands, the switch should be configuration plus a key rollover, not a redesign.

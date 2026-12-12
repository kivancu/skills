# Surfaces: what to inventory and how to triage scanner leads

`scripts/scan_repo.py` reports **leads**. Open each high or medium lead before you call it a finding. The scanner tags every lead `code`, `test` or `doc`. A lead in tests or docs is rarely a finding, unless that file ships with the product (an example config users copy) or is a fixture loaded into a real environment.

## Contents
1. Inbound TLS
2. Outbound TLS
3. Internal links (datastores, brokers, caches, service-to-service)
4. Disabled certificate verification (`tls-verify-off`)
5. Pinned groups and protocols (`tls-config-pin`)
6. Data at rest (`at-rest-crypto`, `secret-storage`)
7. Credentials in samples and fixtures (`sample-secret`)
8. Weak primitives (`weak-crypto`)
9. Signatures, PKI and SSH (`pq-vulnerable-sig`)
10. Build and CI (`base-image`, `bundled-tls`)

## 1. Inbound TLS
- **Hostnames.** Look in DNS zone files and Terraform, ingress and route definitions, CORS/CSRF trusted-origin lists, OAuth redirect URIs, mobile app base URLs, and any webhook endpoints you hand to third parties.
- **Where TLS terminates.**
  - A CNAME to a CDN (Cloudflare, CloudFront, Akamai, Fastly) means the CDN terminates TLS.
  - Kubernetes ingress annotations such as `alb.ingress.kubernetes.io/ssl-policy` or `service.beta.kubernetes.io/aws-load-balancer-ssl-negotiation-policy` point to a cloud load balancer.
  - An `nginx.conf`, `haproxy.cfg` or Envoy listener means TLS terminates at your own proxy.
  - The fix lives at the terminator. The app behind it usually does not matter for inbound PQ.
- **Certificate chains.** Record the key type of every CA certificate (Chrome P-256 rule) and whether the certificate is issued by ACME automation or bought manually. A manual purchase means a longer lead time to replace it.
- **Pinning.** Mobile apps, SDKs or partners that pin a leaf, an intermediate or an SPKI hash. Changing the chain breaks them, so this sets the order of work.

## 2. Outbound TLS
- **Every runtime image.** Include the API, workers, schedulers and cron jobs, ML and batch jobs, sidecars and init containers, and serverless functions (each function has its own runtime).
- **For each image, record:**
  - the base OS and its version
  - the TLS library and version the client uses (see `runtimes.md`, including bundled stacks)
  - the key exchange actually negotiated (from `outbound_kex.py` or the per-runtime one-liners)
- **Which external APIs carry sensitive data.** Payment, identity, ad and analytics APIs, LLM APIs, partner webhooks. HNDL exposure is highest where long-lived personal or financial data crosses the internet.

## 3. Internal links
For each datastore, broker, cache or internal service, answer four questions:

1. **Is TLS on?** Check the connection URL and settings: `sslmode`, `rediss://` vs `redis://`, `amqps://`, `tls=true`, Kafka `SSL`/`SASL_SSL`, ClickHouse 8443/9440 vs 8123/9000.
2. **Is the certificate verified?** For example `verify-full` or `verify-ca` rather than `require`, or a CA bundle passed explicitly.
3. **Does the server refuse plaintext?** For example RDS `rds.force_ssl`, `hostssl` lines in `pg_hba.conf`, ElastiCache in-transit encryption, or a broker listener without a plaintext port.
4. **Which network does it cross?** Same pod, same VPC, a peered VPC, a VPN, or the public internet.

How to read the answers:
- A plaintext link that stays inside one VPC is a lower priority than one crossing networks. Record it anyway: cloud providers increasingly expect TLS everywhere, and an attacker inside the VPC sees everything.
- A connection pooler (pgbouncer, ProxySQL) has two legs, client→pooler and pooler→database. Measure both.

## 4. `tls-verify-off`
A **real finding** is a non-test code path that ships and disables certificate or hostname checks:
- `verify=False`, `CERT_NONE`, `check_hostname=False`
- `InsecureSkipVerify: true`, `rejectUnauthorized: false`
- a trust-all `TrustManager`, `danger_accept_invalid_certs(true)`
- `curl -k` in deploy scripts that handle secrets

Also flag `urllib3.disable_warnings(InsecureRequestWarning)`, which usually hides one of the above.

**False positives:**
- test doubles and assertions about the flag
- docs that describe the rule
- `verify=False` with an explanatory comment pointing at a test-only local host

For each real hit, record:
- **Target host.** Probe it with `tls_probe.py`. Does it verify with the standard bundle? It usually does.
- **Why it was disabled.** Check `git log -S` for the line.
- **Fix.** The fix is almost always to remove the flag, or to pass the correct CA bundle.

## 5. `tls-config-pin`
**Real** when a group or curve list omits `X25519MLKEM768` on a stack that could otherwise negotiate it. Common forms:
- `ssl_ecdh_curve X25519:prime256v1`
- Go `CurvePreferences: []tls.CurveID{tls.X25519}`
- Node `ecdhCurve: 'X25519'`
- `-Djdk.tls.namedGroups=x25519,secp256r1`
- PostgreSQL `ssl_groups` left at its default
- `KexAlgorithms` without `mlkem768x25519-sha256`

Also real: protocol floors below TLS 1.2, such as `ssl_protocols TLSv1 TLSv1.1` or `MinVersion: tls.VersionTLS10`.

## 6. Data at rest
- **`at-rest-crypto` (inventory).** Record the algorithm and mode, where the key comes from (environment variable, KMS, vault), whether each ciphertext stores a key id or version, and whether a rotation path exists.
  - `Fernet` is AES-128-CBC + HMAC-SHA256: acceptable today, since NIST rates AES-128 as Category 1. Long-lived data under CNSA-style policies should move to AES-256 (an agility item, not an emergency).
  - A single key read from an environment variable, with no version stored next to the ciphertext, is the classic agility gap.
- **`secret-storage`.** A column or field named like a token or secret, typed as plain text or JSON, is a **lead**. Confirm three things:
  - whether every writer encrypts before saving (look for a custom field type, a `save()` override, a serializer, or a single accessor)
  - whether readers parse it as plaintext (`json.loads(row.token_blob)` is strong evidence of plaintext)
  - what is actually in a row: count rows that parse as plaintext JSON, without printing any value
  - Watch for docstrings that claim encryption without code that does it.

## 7. `sample-secret`
- The scanner flags secret-named keys holding long, mixed values in `.env.example` and similar sample files, plus known key formats in fixtures and tests.
- Before you call a value live, check its shape without revealing it: the provider's key format, its length, and whether the same value appears in deployment config.
- Report the key name and line only. Recommend removing it and **telling the owner to rotate it**. Do not rotate it yourself.

## 8. `weak-crypto`
- **MD5 and SHA-1** are findings only where security depends on them: password hashing, signatures, HMAC-like integrity checks against an adversary, token generation. Cache keys, ETags, deduplication and checksums are fine. A Python call with `usedforsecurity=False` is skipped automatically.
- **ECB, DES/3DES, RC4, Blowfish, RSA ≤ 1024, static IVs or nonces with CBC/GCM**: findings whenever they protect data.
- **`random.*` or `Math.random()` producing passwords, tokens, OTPs or salts**: a finding. Fix with `secrets`, `crypto.randomBytes`, `crypto/rand`, or `SecureRandom`.
- **`==` on secrets, signatures or HMACs**: a low-severity finding (timing). Fix with `hmac.compare_digest`, `crypto.timingSafeEqual`, or `subtle.ConstantTimeCompare`.

## 9. Signatures, PKI and SSH
Inventory only (P3), unless a dated rule applies. Record:
- JWT/JWS algorithms (RS256, ES256, EdDSA) and who issues and verifies them
- the JWKS rotation mechanism (is there a `kid`?)
- OIDC and SAML signing
- webhook signature schemes
- code and image signing (Sigstore/cosign, GPG)
- SSH: client and server OpenSSH versions, any `KexAlgorithms` override, bastions, CI runners and Git hosts

The goal is that, when ML-DSA becomes available in your IdP, CA and libraries, the switch is a configuration change.

## 10. Build and CI
- **Every `FROM` line.** Note the distro codename and digest pin, and multi-stage builds where the runtime stage differs from the build stage.
- **Distro names hard-coded elsewhere.** apt source lines, security-mirror URLs in workflows, lock-refresh base tags, devcontainers. An image upgrade has to change all of them in one PR.
- **`bundled-tls` leads.** Each one is a client whose TLS answer will not match the system OpenSSL (see `runtimes.md`).

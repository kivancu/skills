# PQC readiness: Phase A findings (shopfront, 2026-12-12)

## Summary
Shopfront has three problems that are exploitable today (payment calls skip certificate verification, marketplace OAuth tokens are stored in plaintext, and a real-looking payment secret sits in `.env.example`) plus a predictable password-reset token. Neither runtime image can negotiate hybrid post-quantum key exchange: the API image is on Debian 12 (OpenSSL 3.0) and the worker image is on Debian 11 (OpenSSL 1.1.1, end of life). nginx pins classical curves, so the edge could not offer X25519MLKEM768 even on a newer OpenSSL.

## Findings
| # | Surface | Finding | Evidence | Risk class | Deadline | Priority | Effort |
|---|---|---|---|---|---|---|---|
| 1 | Outbound TLS | Payment client disables certificate verification and silences the warning | `shopfront/payments/client.py:9`, `:18` (`verify=False`) | Exploitable now | none | P0 | S |
| 2 | Data at rest | Marketplace OAuth tokens stored in plaintext; docstring claims encryption | `shopfront/integrations/models.py:11-12` (TextField); `oauth.py:15-16` writes raw token JSON; `oauth.py:24` reads it with `json.loads` | Exploitable now | none | P0 | M |
| 3 | Samples | Real-looking secret in sample env file | `.env.example:4` `PAYMENT_API_SECRET` (40 hex chars, value masked) | Exploitable now | none | P0 | S |
| 4 | Weak primitive | Password-reset token from `random.choice` | `shopfront/accounts/reset.py:7` | Exploitable now | none | P0 | S |
| 5 | Outbound TLS | API image `python:3.12-slim-bookworm` → OpenSSL 3.0 → classical key exchange only | `Dockerfile:1`; derived from base image (Docker daemon unavailable, not measured) | HNDL | none | P1 | M |
| 6 | Outbound TLS | Worker image `python:3.11-bullseye` → OpenSSL 1.1.1, Debian 11 LTS ended 2026-08-31 | `worker/Dockerfile:1` | Dated deadline | already EOL | P1 | M |
| 7 | Inbound TLS | nginx pins `ssl_ecdh_curve X25519:prime256v1` → X25519MLKEM768 can never be offered | `deploy/nginx.conf:7` | HNDL | none | P1 | S |
| 8 | Internal links | Postgres `sslmode=prefer` (no verification, silent plaintext fallback); Redis broker `redis://` without TLS | `shopfront/settings.py:13`, `:17` | HNDL | none | P1 | M |
| 9 | Signatures | JWTs signed RS256 (quantum-vulnerable; NIST deprecates after 2030) | `shopfront/auth/jwt_tokens.py:5` | Watch | 2030 | P3 | S |

## Measured and clean
- MD5 in `shopfront/utils/cache.py:6` is a non-security cache key (`usedforsecurity=False`).
- `verify=False` in `tests/test_payments.py:10` is a test assertion, not shipped code.

## Not measured
- `api.shopfront-demo.test` and `api.payments-partner.test` do not resolve from here; inbound chain and negotiated group need a host on the deployment network.
- Postgres and Redis server-side enforcement: no network path to `shop-db.internal` / `cache.internal`.

## Assumptions and hypotheses
- psycopg2-binary bundles its own libssl; its version was not measured.

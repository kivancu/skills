# Which TLS stacks negotiate hybrid PQ by default

As of 2026-12-12. The question to ask for any client or server is not which language it is written in, but **which TLS library does the handshake and which version**. Use this to read outbound measurements and to pick upgrade targets.

## Contents
- Distro OpenSSL versions
- Language runtimes and libraries
- Managed edges and load balancers
- Bundled TLS stacks that ignore the system OpenSSL

## Distro OpenSSL versions (decides Python, Ruby, PHP, libpq, curl, nginx… that link the system library)

| Distro | OpenSSL | Hybrid PQ by default | Notes |
|---|---|---|---|
| Debian 11 bullseye | 1.1.1w | no | LTS ended 2026-08-31, so this is end-of-life |
| Debian 12 bookworm | 3.0.x | no | LTS to 2028-06-30, but OpenSSL 3.0 itself is out of upstream support |
| **Debian 13 trixie** | 3.5.x | **yes** | the usual upgrade target for `python:*-slim-*` and `node:*-*` images |
| Ubuntu 22.04 / 24.04 | 3.0.2 / 3.0.13 | no | |
| **Ubuntu 26.04** | 3.5.x | **yes** | |
| **Alpine 3.25** | 3.5.x | **yes** | |
| RHEL 9.7+ | 3.5 | opt-in | PQ only via crypto-policy, and not in the FIPS provider |
| **RHEL 10.1** | 3.5 | **yes** | the DEFAULT crypto policy prefers PQ (it was a tech preview in 10.0) |

Sources:
- https://qa.debian.org/madison.php?package=openssl
- https://wiki.debian.org/LTS
- https://pkgs.alpinelinux.org
- https://www.redhat.com/en/blog/whats-new-post-quantum-cryptography-rhel-101

## Language runtimes and libraries (client side)

| Stack | Hybrid PQ by default from | Notes |
|---|---|---|
| Python `ssl` (and requests, httpx, aiohttp, urllib3) | the OpenSSL it links ≥ 3.5 | `SSLSocket.group()` reports the negotiated group from **Python 3.15**. Older versions need `outbound_kex.py`'s trace fallback |
| Go `crypto/tls` | **Go 1.24** | Setting `CurvePreferences` explicitly without `X25519MLKEM768` turns it off. `GODEBUG=tlsmlkem=0` also turns it off |
| Node.js | **22.20.0** (OpenSSL 3.5.2) and **24.5.0** (OpenSSL 3.5.1) | Node bundles its own OpenSSL, so the distro is irrelevant. Setting `ecdhCurve` can turn PQ off |
| Java (JSSE) | **JDK 27** (JEP 527) | JDK 24 added ML-KEM APIs (JEP 496/497) but no hybrid TLS by default. **LTS releases 21 and 25 do not hybridize**, so check `jdk.tls.namedGroups` |
| Rust `rustls` | 0.23.27 prefers it (supported from 0.23.22) | aws-lc-rs provider only; ring is deprecated for this. Rust's `native-tls` follows the OS library |
| .NET | follows the OS | Windows SChannel hybrid shipped in 2026 but is **off by default** (Group Policy or `Enable-TlsEccCurve`). On Linux it follows OpenSSL |
| curl | its TLS backend's defaults | `curl -V` shows the backend. `--curves` overrides the defaults |
| BoringSSL, Chrome 131+, Firefox, Apple URLSession/Network (iOS/macOS 26) | yes | browsers are not your problem; your servers and clients are |

Sources:
- https://go.dev/doc/go1.24
- https://nodejs.org/en/blog/release/v24.5.0
- https://openjdk.org/jeps/527
- https://github.com/rustls/rustls/releases
- https://docs.python.org/3.15/library/ssl.html
- https://support.apple.com/en-us/122756

## Managed edges and load balancers (server side, facing clients)

| Edge | Status | Watch out |
|---|---|---|
| Cloudflare | On for all TLS 1.3 visitors | Origin connections are a separate setting |
| AWS CloudFront | Viewer side on by default | Origin side was not available at time of writing |
| AWS ALB/NLB | PQ policies `ELBSecurityPolicy-TLS13-*-PQ-*` | The **console** defaults to a PQ policy, but the **CLI, CloudFormation and CDK default to `ELBSecurityPolicy-2016-08`**, which has no PQ. Infrastructure-as-code must name the PQ policy |
| Google Cloud Load Balancing | On by default since October 2026, client-facing | The `DEFERRED` setting opts out until October 2027 |
| Azure Front Door | The default "Standard" key-exchange policy includes `X25519MLKEM768` | |
| nginx, HAProxy, Envoy (self-run) | Need OpenSSL ≥ 3.5 (or BoringSSL/AWS-LC) **and no pinned curve list** | Remove `ssl_ecdh_curve X25519:prime256v1`-style pins, or put `X25519MLKEM768` first |

Sources:
- https://developers.cloudflare.com/ssl/post-quantum-cryptography/
- https://aws.amazon.com/security/post-quantum-cryptography/
- https://docs.aws.amazon.com/elasticloadbalancing/latest/application/describe-ssl-policies.html
- https://cloud.google.com/load-balancing/docs/ssl-policies-concepts
- https://learn.microsoft.com/en-us/azure/frontdoor/tls-key-exchange-policy

## Bundled TLS stacks that ignore the system OpenSSL

These clients report a different answer from `openssl version` in the same image:

- **Python binary DB drivers.** `psycopg[binary]`/`psycopg-binary` and `psycopg2-binary` ship their own libpq and libssl inside the wheel. Check the version they report, for example `psycopg.pq.version()` and the wheel's bundled libssl, or move to the non-binary build against the system libpq.
- **gRPC** (`grpcio`) uses BoringSSL.
- **Node, Go, the JVM and rustls** bring their own stacks (see the table above).
- **Statically linked binaries** (CLIs, sidecars, agents) carry whatever they were built with.

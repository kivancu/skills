# Dated facts and primary sources

The standards and software notes below are a **2026-12-12** snapshot. Recheck each primary source and its scope before assigning a deadline. Where that is impossible, leave the deadline pending.

## Chrome public TLS policy

1. Check the [Chrome Root Program notice](https://groups.google.com/a/ccadb.org/g/public/c/E4M_IG6VT_o), its follow-ups and the [Chrome Security announcement](https://blog.google/security/keeping-https-connections-safe-in-chrome/) for revisions. Record the current source URL, when you checked it, the affected releases and whether enforcement is proposed or in effect. A cached report or this snapshot cannot establish the current schedule.
2. For each authorized hostname, verify the path Chrome builds from the served chain. Record the trust anchor, its Chrome Root Store membership and the key types of all intermediates and the root. Look for ECDSA P-256 CA keys. Exclude locally trusted private PKI. A leaf key, a negotiated TLS group or a successful local OpenSSL check alone cannot decide applicability.
3. Only for a verified affected path under a verified policy, cite the applicable effective time with timezone, release and source. For confirmed unaffected paths say why. If policy or chain evidence is missing, report **Chrome deadline pending verification** with the missing check. Omit dates, countdowns and requests to replace certificates in that case.

## Other transition schedules

| When | What | Who it hits | Source |
|---|---|---|---|
| after **2030** / after **2035** | NIST IR 8547 (final, October 2026). ECDSA, EdDSA, RSA signatures, finite-field and elliptic-curve DH/MQV, and RSA key transport are **deprecated after 2030 and disallowed after 2035**, at every security strength. 112-bit symmetric algorithms are disallowed in 2030; AES-128 and stronger remain acceptable. | Anyone following NIST guidance, and federal suppliers. | https://doi.org/10.6028/NIST.IR.8547 |
| **2030-12-31** / **2031-12-31** | Executive Order 14412 and OMB M-26-15, as cited in NIST IR 8547. The government's most sensitive systems (high-value assets, high-impact systems) must use PQC for key establishment by 2030-12-31 and for digital signatures by 2031-12-31. | US federal systems and their vendors. | NIST IR 8547 §1 |
| 2025 → 2033 | NSA CNSA 2.0. Web browsers, servers and cloud services: support and prefer by 2025, use exclusively by 2033. Networking equipment: 2026 / 2030. Software and firmware signing: 2025 / 2030. New National Security Systems (NSS) acquisitions must comply from 2027-01-01. Requires AES-256, ML-KEM-1024 and ML-DSA-87. | National Security Systems and their vendors; widely used as a benchmark. | https://media.defense.gov/2022/Sep/07/2003071836/-1/-1/0/CSI_CNSA_2.0__FAQ_v2.2.PDF |

## Standards

- **FIPS 203 (ML-KEM), FIPS 204 (ML-DSA), FIPS 205 (SLH-DSA):** final on 2024-08-13. https://csrc.nist.gov/pubs/fips/203/final
- **FIPS 206 (FN-DSA / Falcon):** not published as of 2026-12. NIST still plans a draft.
- **HQC:** selected as a backup KEM on 2025-03-11; its standard is in development.
- **RFC 10024** (August 2026), "Post-Quantum Traditional (PQ/T) Hybrid Key Agreement Mechanisms for TLS 1.3": defines `X25519MLKEM768`, codepoint 0x11EC (4588). Cite this RFC rather than the earlier IETF draft. https://www.rfc-editor.org/rfc/rfc10024

## Industry signal

- **"Joint statement on transition to post-quantum cryptography"** (2026-12-02), signed by Amazon, Anthropic, Apple, Cloudflare, Google, Meta, Microsoft, OpenAI and Oracle. https://www.anthropic.com/news/joint-statement-post-quantum-cryptography
- The same day, ONCD, NSA and CISA published a "Joint Statement on Recent Advances in Cryptographic and Cybersecurity Capabilities". https://www.cisa.gov/news-events/news/joint-statement-recent-advances-cryptographic-and-cybersecurity-capabilities

## Software milestones (detail in `runtimes.md`)

- **OpenSSL 3.5.0** (2025-04-08; supported until 2030-04-08) is the first release with ML-KEM, ML-DSA and SLH-DSA. Its default keyshares are `X25519MLKEM768` and `X25519`. OpenSSL 1.1.1 and 3.0 are out of upstream support.
- **OpenSSH:**
  - 9.0 (2022-04-08) made `sntrup761x25519-sha512` the default key exchange.
  - 10.0 (2025-04-09) made `mlkem768x25519-sha256` the default.
  - 10.1 (2025-10-06) warns when a non-PQ key exchange is negotiated (`WarnWeakCrypto`).
  - https://www.openssh.com/releasenotes.html
- **PostgreSQL 18** renamed `ssl_ecdh_curve` to `ssl_groups`. The default `X25519:prime256v1` contains **no PQ group**, so you must set it explicitly even with OpenSSL 3.5. https://www.postgresql.org/docs/current/runtime-config-connection.html

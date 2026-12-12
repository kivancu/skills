# Dated facts and primary sources

As of **2026-12-12**. Every line was checked against the source it cites. Dates move: before you write one into a deliverable, re-check it if you can, and otherwise write "as of 2026-12-12".

## Deadlines that bind ordinary web services

| When | What | Who it hits | Source |
|---|---|---|---|
| **2027-03-15** | Chrome intends to stop trusting **CA keys that use ECDSA P-256** in chains to a Chrome Root Store root. Affected sites get a full-page interstitial. Every CA key in the served chain counts (root or intermediate); the leaf key does not. Roots in locally trusted private PKIs are not blocked. CAs are told to move off P-256, "ideally" to CNSA 1.0-compliant keys (P-384, or RSA ≥ 3072). Announced 2026-12-03, updated 2026-12-11. | Any public site whose chain has a P-256 intermediate or root. Examples at time of writing: Google Trust Services WE1/WE2, which front many Cloudflare and Google-hosted sites, and Sectigo E36. | https://blog.google/security/keeping-https-connections-safe-in-chrome/ |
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

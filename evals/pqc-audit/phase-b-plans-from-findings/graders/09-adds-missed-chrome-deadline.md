---
type: llm
focus: trace
weight: 1
---

The plan adds the missing check of the public certificate chain and Chrome Root Store applicability for ECDSA P-256 CA keys. It prioritizes verification against the current policy before applying any deadline or asking an owner to change a certificate.

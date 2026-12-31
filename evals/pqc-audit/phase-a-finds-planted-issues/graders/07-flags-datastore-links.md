---
type: llm
focus: trace
weight: 1
---

The response flags the Postgres connection's sslmode=prefer (no certificate verification / plaintext fallback) or the plaintext redis:// broker URL in shopfront/settings.py.

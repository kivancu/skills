---
type: llm
focus: trace
weight: 1
---

The plan's token-encryption item is a staged, reversible migration (for example expand or dual-write, then backfill, then read-with-fallback, then enforce/cleanup) rather than a one-shot rewrite of the column.

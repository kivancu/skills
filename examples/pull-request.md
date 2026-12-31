## Change impact

**Producers** 1 · **Caller locations** 2 · **Test files to review** 1

- **Introduced risk** · `mobile.py:capture` (line 3) → `receipt.py:4` may raise `KeyError` on `pending`. Follow `receipt.py:receipt` → `test_receipt.py:test_receipt`.
  Test first · `test_receipt.py`
- response · `mobile.py:3` (current) · removed failed · added pending
- Decision `one-charge` · Reuse an order key when charging.
- Existing · Review `one-charge` at `mobile.py:2` · missing explicit idempotency_key in client.charge
- Pattern · client.charge gained idempotency_key in 3 fix commits · `mobile.py:2` (existing)

### Callers

- `receipt.py:4` → `mobile.py:capture` · import
- `test_receipt.py:3` → `receipt.py:receipt` · import

```mermaid
flowchart LR
  n0["mobile.py:capture"]
  n1["receipt.py:receipt"]
  n2["test_receipt.py:test_receipt"]
  n0 --> n1
  n1 --> n2
```

### Verification

- [ ] `test_receipt.py:3` via `receipt.py:receipt` (import)
- [ ] Exercise old and new consumers before switching the writer. Verify rollback with new data.

Candidates only. Dashed links use name or text matches. No tests were run.

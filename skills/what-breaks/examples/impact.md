## Change impact

**Producers** 1 · **Caller locations** 2 · **Test files to review** 1

- **Introduced risk** · `checkout.py:capture_status` (line 2) → `receipt.py:6` may raise `KeyError` on `pending`. Follow `receipt.py:receipt_message` → `receipt.py:checkout_receipt`.
- response · `checkout.py:2` (current) · removed failed · added pending

### Callers

- `receipt.py:10` → `checkout.py:capture_status` · import
- `test_checkout.py:5` → `checkout.py:capture_status` · import

```mermaid
flowchart LR
  n0["checkout.py:capture_status"]
  n1["receipt.py:checkout_receipt"]
  n2["test_checkout.py:test_success"]
  n0 --> n1
  n0 --> n2
```

### Verification

- [ ] `test_checkout.py:5` via `checkout.py:capture_status` (import)
- [ ] Exercise old and new consumers before switching the writer. Verify rollback with new data.

Candidates only. Dashed links use name or text matches. No tests were run.

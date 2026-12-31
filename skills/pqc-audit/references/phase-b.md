# Phase B · Plan after approval, read-only

Deliver a short execution plan tied to current evidence. Keep each change traceable to a confirmed finding. Put missing evidence in a verification row. Leave unrelated improvements out.

## 1. Correct the evidence first

Recheck the earlier report against current code, including every “clean” claim. Summarize corrections with file and line, actual behavior and consequence. Keep values private. Label observations from configuration separately from live measurements.

For tests, inspect what the assertion requires. A test double can safely simulate a failure. An assertion requiring an unsafe production setting locks in the defect. Explicitly retract any clean classification for that test and change the assertion in the same PR as the implementation. Check for contradictions between this summary and the plan.

For public TLS include a **Chrome Root Store applicability** check even when the old report omitted it. Verify [Chrome's current policy](https://blog.google/security/keeping-https-connections-safe-in-chrome/), compare the chain's trust anchor to the Chrome Root Store and inspect the root and intermediates for ECDSA P-256 CA keys. A leaf key or local verification result alone is insufficient. Locally trusted private PKI is excluded. If the policy or chain is unverified, collect evidence first and leave any deadline or certificate change conditional.

## 2. Schedule the work

Write an explicit start order using the action IDs.

- **P0 · Immediate exposure.** Start fixes for disabled verification, exposed credentials, unsafe token generation and plaintext sensitive data before image upgrades or edge changes. Leave credential rotation to the owner.
- **P1 · Deadlines and long-lived data exposure.** Address affected image builds, TLS termination, verified internal links and applicable certificate changes. Identify the actual target for every affected runtime. If urgent work must overlap an extended migration, name both actions, state when each starts and explain why the overlap is safe.
- **P2 · Agility and P3 · Inventory.** Keep algorithm and key version choices with the migration they support. Leave future signature or PKI concerns in a watch list unless action is justified.

## 3. Make completion verifiable

| ID and priority | Evidence and target | Owner, dependencies and effort | Rollout and rollback | Verification and passing result |
|---|---|---|---|---|
| <ID> | <file or service, change and reason> | <owner and prerequisites> | <reversible steps> | <specific test, query or measurement to repeat and expected result> |

For a credential in a committed file, include an explicit owner handoff in that row. Name the setting and location only. Explain that Git history retains the old value after file cleanup, so the owner must rotate and revoke any exposed credential. If authenticity is uncertain, have the owner establish prior use privately. Never restore the leaked value on rollback. Require a clean scan of the current tree and owner confirmation that the old credential no longer works.

Check every row, including owner and conditional work, for an independently repeatable proof. Name the exact check and passing condition. A database TLS query cannot verify the broker. Verify each endpoint separately. Use [the relevant playbook](remediation.md) for concrete checks.

Keep watch-only observations outside the action table. A future review date is a reminder. If you propose a change, give it its own test even at low priority. For example, a signing-key rollover test must demonstrate acceptance of both allowed keys during overlap and rejection of the retired key afterwards.

For data migrations show expand → dual-write → resumable, idempotent backfill → read with fallback → enforce → clean up. Give each stage an exit check and recovery path. Propose checks without claiming execution.

## 4. End with open decisions

Place owner actions and proposed next steps before this section. Create tickets only on explicit request and verify each one after creation.

End with at most five decisions. Give each a concrete recommendation and reason, even if ownership or topology is uncertain. State what would change the recommendation. If nothing is open, say so. Stop here.

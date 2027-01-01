# Phase B · Plan after approval, read-only

Deliver a short execution plan tied to current evidence. Keep each change traceable to a confirmed finding. Put missing evidence in a verification row. Leave unrelated improvements out.

## 1. Correct the evidence first

Recheck the earlier report against current code, including every “clean” claim. Summarize corrections with file and line, actual behavior and consequence. Keep values private. Label observations from configuration separately from live measurements.

For tests, inspect what the assertion requires. A test double can safely simulate a failure. An assertion requiring an unsafe production setting locks in the defect. Explicitly retract any clean classification for that test and change the assertion in the same PR as the implementation. Check for contradictions between this summary and the plan.

For public TLS always add a **Chrome Root Store applicability** row, even if the report omitted it. Make verification the first action in that row.

- First check [the current policy and any revisions](timeline.md). Then verify each real served chain against the Chrome Root Store. Check the root and every intermediate for ECDSA P-256 CA keys. Exclude locally trusted private PKI. Leaf keys and hybrid negotiation cannot establish applicability.
- **Proof** for this check is a repeatable comparison of the current notice (URL, checked time, release and enforcement status) with the validated path (hostname, Chrome trust anchor, CA keys and affected or unaffected verdict). A placeholder hostname or missing root leaves it open.
- When either check is unavailable, write **Chrome deadline pending verification** and specify how to collect the missing evidence. Leave all Chrome dates, countdowns and reissue requests out of the plan and decisions. Schedule a certificate change only after both checks confirm exposure.

## 2. Schedule the work

Write an explicit start order using the action IDs. Start all P0 items before any image or edge work.

- **P0 · Immediate exposure.** Start fixes for disabled verification, exposed credentials, unsafe token generation and plaintext sensitive data before image upgrades or edge changes. Leave credential rotation to the owner.
- **P1 · Deadlines and long-lived data exposure.** Address affected image builds, TLS termination, verified internal links and applicable certificate changes. Identify the actual target for every affected runtime. If urgent work must overlap an extended migration, name both actions, state when each starts and explain why the overlap is safe.
- **P2 · Agility and P3 · Inventory.** Keep algorithm and key version choices with the migration they support. Leave future signature or PKI concerns in a watch list unless action is justified.

## 3. Give every action its own proof

Use one row per independently verifiable target. Include owner tasks and conditional checks. Keep watch-only observations outside the action list. State which checks are proposed and which were actually run.

| ID and priority | Evidence and target | Owner, dependencies and effort | Rollout and rollback | Proof |
|---|---|---|---|---|
| <ID> | <file or service, change and reason> | <owner and prerequisites> | <reversible steps> | <command, query or named test to rerun> on <target> → <observable pass condition> |

For each reported repository secret use this handoff in its action row, filling in the actual setting name from the redacted report.

> Owner must rotate `<SETTING>` from `<path:line>` and revoke the old credential because deleting it from the file can leave it in Git history.

If history is unavailable, mark history unverified and retain the precaution above. Have the owner establish prior use privately when authenticity is uncertain. Never restore a leaked value on rollback.

For data migrations show expand → dual-write → resumable, idempotent backfill → read with fallback → enforce → clean up. Give each stage an exit check and recovery path.

Adapt these examples to confirmed findings. Label new tests as proposed. Run probes only when authorized.

| Target | Example proof to include in that row |
|---|---|
| TLS client | Rerun the corrected assertion and `test_rejects_untrusted_ca`. Trusted fixture succeeds and invalid chain fails. |
| Stored tokens | Count missing ciphertext and remaining plaintext per field after cleanup → both zero. Rerun round-trip and fallback tests at the relevant stages. |
| Exposed setting | `scan_repo.py REPO --only sample-secret --json` → no lead for that setting. Owner checks provider key status → old ID revoked, replacement works. |
| Reset tokens | `test_reset_token_source` exercises the generator with the legacy RNG blocked → secure generator called and the token works once. |
| Each runtime image | Name the target (e.g. Debian 13 trixie with OpenSSL 3.5+). Rerun `outbound_kex.py --host HOST` inside each Python image against an approved hybrid peer → `X25519MLKEM768` per image. Unavailable group reporting stays unmeasured. |
| Each edge | `tls_probe.py HOST` → default handshake negotiates `X25519MLKEM768` and certificate verification succeeds. |
| PostgreSQL | `SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()` on the app connection → true. Plaintext fails in the enforcement test. |
| Redis broker | `test_broker_tls` with the worker client → verified TLS `PING` returns `PONG`, wrong CA and plaintext fail. |
| Signing key rollover, if proposed | `test_key_overlap` → both allowed keys work during overlap, retired key fails afterwards. |

Before sending, match each action ID to a repeatable check and a passing result. Split combined database and broker changes. Fill gaps even for follow-ups and owner handoffs. A reminder or a general request to check TLS cannot close an action.

## 4. End with open decisions

Keep owner tasks in their action rows. Consolidate choices in one final numbered list, including any approvals. Create tickets only on explicit request and verify each one after creation.

End with at most five decisions. For each use **Decision → recommended choice → reason → what would change it**. Where the owner is unknown, recommend a role and explain why, e.g. “Start with the platform team because it manages the ingress. Transfer to the CDN owner if TLS terminates upstream.” Keep factual unknowns that need measurement in the action rows. If nothing is open, say so. Stop here.

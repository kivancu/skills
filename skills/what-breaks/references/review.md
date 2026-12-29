# Reviewing a change

For each area record `affected` with citations, `none_found` with the search boundary, or `unknown` with a concrete follow-up. Distinguish observations from inferred failures. Confidence depends on coverage and direct evidence. Risk depends on consequence and reversibility.

| Area | Follow the change to |
|---|---|
| `api_consumer` | API clients, callers, CLI flags, old mobile builds, installers |
| `data_schema` | Stored rows, serialized events, migrations, backfills and old readers |
| `state_cache` | State transitions, cache keys, invalidation, retries and idempotency |
| `jobs_events` | Producers, queues, schedules, delayed deliveries and reconciliation |
| `config_secrets` | Config names, defaults, environment differences and deployment order |
| `security_privacy` | Access checks, tenant boundaries and sensitive output |
| `observability` | Metrics, log fields, alerts and how to tell success from silent loss |
| `rollout_rollback` | Mixed versions, staged rollout, abort signal and rollback ordering |
| `tests` | Existing coverage, missing cases and a test that fails before the fix |

Use low risk for localized, reversible behavior, medium for coordinated changes with a known recovery, high for significant outages or unresolved dependencies and critical for irreversible loss or crossing a trust boundary. Explain any recommendation to delay release. The human owner decides whether to proceed.

## Evidence format

Use [the example](../examples/report.json) as a template. Give each source a unique `ref_id`. File locators are relative to `--repo` and may include a one-based line or inclusive range such as `app/view.py:12-18`. Paths must stay inside the checkout and avoid symlinks. Add `revision` for an older Git file or `sha256` to check the complete file bytes. For a committed diff use `artifact_type` of `diff` and a `git:BASE..HEAD` locator. Use a local, sanitized snapshot for a ticket. Keep unavailable remote evidence in `unknowns`.

Review the summary against the affected areas. A release-blocking question must also block the summary. Give each verification item an objective, an action and an expected result. Running the validator does not run the tests or establish that a release is safe.

# Payment provider timeout handling

Risk **high** · Release blocked **yes**

Return pending when a payment times out.
Checkout, receipt rendering and the single local test. The payment worker is external.
Update readers first and confirm who reconciles pending payments.

## api_consumer · affected (medium)

The receipt renderer has no label for pending.
- observation `checkout.py:1-2`
- observation `receipt.py:1-10`
- Risk · A pending receipt raises KeyError.

## data_schema · none_found (medium)

No persistence layer appears in the two source modules.

## state_cache · affected (high)

The function returns pending on timeout.
- observation `checkout.py:1-2`

## jobs_events · unknown (low)

The reconciliation worker lives outside this example.
- Check · Locate the reconciliation job and retry policy.

## config_secrets · none_found (medium)

Neither module reads configuration.

## security_privacy · none_found (low)

There are no account or permission checks in the changed function.

## observability · none_found (medium)

No logging or counters appear in these files.

## rollout_rollback · affected (medium)

Deploying checkout first could break existing receipts.
- inference `checkout.py:1-2`
- inference `receipt.py:1-10`

## tests · affected (high)

The checkout test covers successful payments only.
- observation `test_checkout.py:4-5`

## Verification
- [ ] A timeout shows a waiting message. (required) — Run checkout_receipt(True). Confirm the UI offers no second payment.
- [ ] Old clients handle the transition. (required) — Ship the reader first and check paid, failed and pending before changing the writer.

## Unresolved
- Which job reconciles timed-out captures? — payments job inventory

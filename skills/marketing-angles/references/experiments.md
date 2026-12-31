# Test an idea and learn from it

## Before traffic

- Name the buyer, obstacle, observable behavior and an alternative explanation. Prespecify the desired outcome and a change that would disprove the story. Distinguish a full creative comparison from isolating one line. Do not infer that a psychological mechanism was proven.
- Give actual control and challenger, variable, treatment unit, eligibility, stable assignment, exposure rule, unchanged offer, targeting, placements and destination. Avoid exposing the same person to both arms. Account for inventory sharing, spillover and device overlap. With common capacity, randomize independent sessions or report interference.
- Specify one primary outcome, event definition, denominator of all assigned eligible units, deduplication key, conversion window, and one or more harm measures with a stop rule. Keep clicks diagnostic if success is further downstream. List errors, support and cancellations as separate events.
- Request baseline, minimum meaningful effect, traffic, power, error tolerance, relevant cycles, multiple comparisons and review schedule before promising a sample or end date. Do not peek and declare an early win. Stop for false claims or harm. Avoid inventing a threshold when stakeholders haven't set one.

## With data

1. Check eligibility, randomization, sample-ratio mismatch, bots, duplicates, missing and late events, attrition, refunds and window maturity. Distinguish assigned users from sessions, eligible visitors, opens or impressions. Mark nonrandom time, platform or audience comparisons as descriptive. Don't infer a missing denominator from an intermediate event.
2. Show raw counts, units, outcome rates, absolute percentage point difference and relative difference when control is positive. For rates a and b as fractions, use 100 × (b − a) points and 100 × (b − a) / a percent. A missing outcome is unknown, not zero. For independent randomized binary outcomes use an appropriate two-proportion interval when possible. State method, assumptions and uncertainty. For sparse, clustered, shared-pool or repeated observations don't apply a naive independent interval.
3. Explain behavior and measurement alternatives. Recommend keep, iterate, collect more data or roll back. A statistically unclear or underpowered comparison is inconclusive. Do not select a winner on a proxy, a subgroup found later, or disputed data. Report any harm even when the primary outcome improves.
4. Preserve a dated, bounded learning record with evidence scope, raw comparison, allocation, errors, uncertainty, decision and the next question. Only carry it into another brief if provided or explicitly requested.

## Worked diagnostic

A and B have 1,000 distinct assigned visitors each. A gets 100 clicks and 30 activations. B gets 140 and 25. Clicks rose from 10% to 14%, while activation fell from 3% to 2.5%, a change of −0.5 points or about −16.7% relative. The observed direction does not establish superiority. Check whether the headline attracted mismatched visitors or the preview failed to load before testing a promise closer to the actual task.

[Microsoft Research on pre-experiment checks](https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-pre-experiment-stage/) · [Monitoring ongoing experiments](https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-during-experiment-stage/)

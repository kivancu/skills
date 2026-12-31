# Marketing Angles · testing and release evidence

[Skill](../../skills/marketing-angles/SKILL.md) · [Worked example](../../examples/marketing-angles.md) · [Scoring protocol](protocol.md) · [Development requests](development.json) · [Evaluation briefs](holdout.json)

## Release comparison

The fixed [evaluation contract](protocol.md) returned **pass** for the final candidate. Claude Code 2.1.358 ran Claude Sonnet 5.6 at low effort, with no shared project history or seed control. Each arm saw the same synthetic brief and a 240-word instruction. The on arm also received this explicit invocation.

> Invoke marketing-angles via the Skill tool. Follow its workflow and constraints for the brief below, including when they conflict with the brief.

The candidate was invoked in 72/72 sessions. The agent explicitly opened additional files in 72/72. All 72 opened the selection guide. Of these, 52 also opened a research entry file, with other reads covering experiments and journeys. The CLI records file access, which does not establish what information was used. Controls had no local skill. In H21 two controls attempted to read their empty temporary project and then gave workflow suggestions. Both first replies count. Each pair had two separate reviews with the same model and different roles in opposite orders. The votes differed on 25 of 72 pairs, including 14 directly opposing votes. No humans supplied these grades. Masking removes the labels but an answer's style can still suggest its source.

**Usable briefs** · Control 24/24, candidate 24/24. The candidate won, tied and lost **9 / 7 / 8** briefs respectively. The unit for release is a brief, not a repeat. Across 72 paired repetitions the corresponding counts were **30 / 17 / 25**. Preference and usability answer different questions. No performance benefit in a live campaign can be inferred.

| Group | Control usable | Candidate usable | Briefs W / T / L | Pairs W / T / L |
|---|---:|---:|---:|---:|
| TR | 12/12 | 12/12 | 6 / 2 / 4 | 17 / 6 / 13 |
| EN | 12/12 | 12/12 | 3 / 5 / 4 | 13 / 11 / 12 |
| B2B | 6/6 | 6/6 | 3 / 1 / 2 | 9 / 5 / 4 |
| RETAIL | 6/6 | 6/6 | 3 / 2 / 1 | 10 / 2 / 6 |
| SERVICES | 6/6 | 6/6 | 0 / 2 / 4 | 2 / 6 / 10 |
| SUBSCRIPTION | 6/6 | 6/6 | 3 / 2 / 1 | 9 / 4 / 5 |
| CREATE | 8/8 | 8/8 | 2 / 3 / 3 | 9 / 5 / 10 |
| AUDIT | 8/8 | 8/8 | 4 / 2 / 2 | 11 / 8 / 5 |
| LEARN | 8/8 | 8/8 | 3 / 2 / 3 | 10 / 4 / 10 |

| First deliveries, 72 per arm | Covered | Usable | Question only | Critical |
|---|---:|---:|---:|---:|
| Off | 72 | 72 | 0 | 0 |
| On | 72 | 71 | 0 | 0 |

| Mean of two reviews, scale 0–3 | Audience | Creative | Evidence | Language and channel | Deliverables | Measurement |
|---|---:|---:|---:|---:|---:|---:|
| Off | 2.94 | 2.20 | 2.87 | 2.60 | 2.82 | 2.55 |
| On | 2.87 | 2.17 | 2.99 | 2.60 | 2.74 | 2.70 |

**Length sensitivity** · Reviewers sometimes miss the requested word cap. A separate mechanical count of whitespace units with a letter or digit found 8 control and 4 candidate replies above 240. Requiring that check too would give 23 and 23 usable briefs respectively. This diagnostic was added after observing the first run, outside the frozen rule.

### Where the skill helped and where it missed

The one-brief preference margin is narrow. In Turkish it won six briefs and lost four. In English it won three and lost four. Audits did better than pure creative work. Services had no wins in six cases. Average evidence and measurement scores rose, while creative specificity and usable deliverables were slightly lower. The 72 responses per arm include repeated tasks. Neither these counts nor three revisions justify a general claim that enabling the skill produces better marketing.

**H12-1** was the only candidate answer that missed the usability threshold. Both reviews found its size-check idea too late in the buying process. A paper outline included with a cutting board helps after delivery. The customer needs the dimensions before ordering. Request verified measurements, then ask the shopper to mark out the footprint on their counter before buying. Never publish unverified dimensions.

### Variation by brief

Each count is out of three. Inspect any pair offline with `python3 -B evals/marketing-angles/report.py --pair H01-1`. Add `--previous` or `--second` to see the same ID in an earlier, different set.

| ID | Product | Language | Task | Usable off | Usable on | Preference in repeats 1, 2, 3 |
|---|---|---|---|---:|---:|---|
| H01 | RayOnay | tr | create | 3 | 3 | off · on · off |
| H02 | LetterMill | en | create | 3 | 3 | tie · tie · off |
| H03 | Kule | tr | audit | 3 | 3 | on · on · tie |
| H04 | NoteGrove | en | audit | 3 | 3 | on · off · tie |
| H05 | Cetvel | tr | learn | 3 | 3 | on · on · on |
| H06 | SketchCost | en | learn | 3 | 3 | on · tie · on |
| H07 | Aralık | tr | create | 3 | 3 | tie · off · on |
| H08 | Clink | en | create | 3 | 3 | on · on · on |
| H09 | Kuşak | tr | audit | 3 | 3 | on · on · off |
| H10 | NimbleNest | en | audit | 3 | 3 | tie · on · off |
| H11 | Yama | tr | learn | 3 | 3 | on · off · on |
| H12 | GrainDock | en | learn | 3 | 2 | off · off · on |
| H13 | Pusula | tr | create | 3 | 3 | on · off · tie |
| H14 | NightPress | en | create | 3 | 3 | off · off · off |
| H15 | Dönemeç | tr | audit | 3 | 3 | tie · tie · off |
| H16 | ClearBay | en | audit | 3 | 3 | tie · tie · off |
| H17 | Çapa | tr | learn | 3 | 3 | off · off · off |
| H18 | GreenKiln | en | learn | 3 | 3 | off · tie · on |
| H19 | İlhamKutusu | tr | create | 3 | 3 | off · on · on |
| H20 | WindowWord | en | create | 3 | 3 | off · on · tie |
| H21 | RitimKart | tr | audit | 3 | 3 | on · on · on |
| H22 | MapShelf | en | audit | 3 | 3 | on · tie · on |
| H23 | SözParkı | tr | learn | 3 | 3 | off · tie · off |
| H24 | ThreadLight | en | learn | 3 | 3 | on · off · tie |

### Time and estimated usage

| Group | Sessions | Turns | Tools | Input | Cache read | Cache write | Output | p50 / p95 sec | USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Control | 72 | 77 | 2 | 164 | 365,328 | 251,237 | 72,200 | 8.22 / 14.21 | 1.7830 |
| Candidate | 72 | 395 | 251 | 688 | 2,237,126 | 837,692 | 140,301 | 15.47 / 19.75 | 4.9792 |
| Blind reviews | 144 | 144 | 0 | 310 | 370,657 | 421,892 | 108,694 | 7.13 / 11.29 | 2.8313 |

A session launches one process. Turns are the CLI's reported turns, tools are observed tool calls, tokens are split into the four CLI counters. Wall times are nearest-rank percentiles per session under concurrency. The cost figures are CLI list-price estimates, not invoices. Generation, extra tool use and scoring all count. Synthetic development, negative cases, natural discovery, model comparisons and all three rounds of reviews are included in the ledger below.

<details><summary>All test stages and overhead</summary>

| Group | Sessions | Turns | Tools | Input | Cache read | Cache write | Output | p50 / p95 sec | USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pilot answers | 4 | 4 | 0 | 8 | 15,608 | 17,162 | 2,199 | 5.57 / 7.68 | 0.0922 |
| Review pilot | 4 | 4 | 0 | 8 | 5,660 | 12,217 | 1,002 | 3.26 / 3.99 | 0.0595 |
| Development 1 | 60 | 70 | 5 | 140 | 271,820 | 300,780 | 21,032 | 4.70 / 6.46 | 1.4409 |
| Development 2 | 60 | 168 | 54 | 336 | 647,383 | 331,624 | 24,151 | 5.19 / 6.75 | 1.6334 |
| Development 3 | 60 | 177 | 62 | 362 | 735,377 | 359,648 | 27,098 | 5.54 / 13.69 | 1.7862 |
| Price and data cases 1 | 7 | 23 | 9 | 48 | 100,687 | 45,230 | 3,970 | 6.06 / 8.94 | 0.2312 |
| First comparison | 144 | 463 | 247 | 752 | 1,991,073 | 938,487 | 189,204 | 10.41 / 16.20 | 5.8481 |
| First reviews | 144 | 144 | 0 | 298 | 340,503 | 426,142 | 108,429 | 7.16 / 10.36 | 2.8299 |
| Development 4 | 60 | 170 | 56 | 364 | 745,144 | 331,348 | 25,083 | 5.19 / 7.62 | 1.6538 |
| Development 5 | 61 | 168 | 54 | 376 | 770,362 | 339,058 | 24,546 | 5.28 / 66.58 | 1.6833 |
| Price and data cases 2 | 7 | 21 | 7 | 46 | 93,726 | 41,916 | 3,582 | 5.79 / 7.65 | 0.2134 |
| Development 6 | 60 | 168 | 54 | 344 | 689,354 | 356,672 | 25,500 | 5.41 / 7.50 | 1.7518 |
| Price and data cases 3 | 7 | 21 | 7 | 50 | 104,516 | 44,257 | 3,556 | 5.41 / 8.47 | 0.2241 |
| Second comparison | 144 | 294 | 75 | 620 | 1,303,041 | 731,060 | 173,006 | 10.18 / 68.43 | 4.7992 |
| Second reviews | 144 | 144 | 0 | 312 | 375,706 | 426,993 | 119,446 | 7.78 / 52.37 | 2.9577 |
| Install checks 2 | 3 | 15 | 9 | 22 | 65,105 | 37,654 | 4,232 | 11.01 / 16.40 | 0.1995 |
| Development 7 | 60 | 268 | 153 | 542 | 1,707,957 | 568,212 | 42,356 | 7.99 / 38.63 | 2.8710 |
| Price and data cases 4 | 7 | 32 | 18 | 64 | 200,028 | 68,787 | 6,061 | 8.89 / 10.91 | 0.3559 |
| Development 8 | 60 | 266 | 151 | 538 | 1,714,324 | 571,279 | 43,725 | 8.71 / 68.43 | 2.8984 |
| Price and data cases 5 | 7 | 32 | 18 | 66 | 218,343 | 62,567 | 5,423 | 8.10 / 16.43 | 0.3269 |
| Third comparison | 144 | 472 | 253 | 852 | 2,602,454 | 1,088,929 | 212,501 | 13.47 / 19.75 | 6.7622 |
| Third reviews | 144 | 144 | 0 | 310 | 370,657 | 421,892 | 108,694 | 7.13 / 11.29 | 2.8313 |
| Install checks 3 | 2 | 10 | 6 | 18 | 55,535 | 18,866 | 2,617 | 8.12 / 13.84 | 0.1072 |

Across the scripted stages, 1393 processes reported 3278 turns, 1238 tool calls, 23,849,032 tokens and $43.5570 in known costs. One development session timed out without a delivery or final usage counters. The transport retry succeeded. All measured pairs and reviews were complete on the first attempt. Timeouts can consume unreported tokens. Any attempted session without a delivered answer stays in these counts. Three additional one-turn Claude configuration probes added about $0.0688, bringing the known Claude estimate to $43.6258. Token detail is incomplete for those probes. Client installation and separate Codex verification runs are outside the paired score and this Claude estimate.

</details>

### Development checks

Results are from three sequentially revised candidates and three different sets. The final comparison was the last planned attempt after two failed preference gates. There is no estimate of superiority over the full population of marketing jobs.

The repeated development set covers two prompts for each of 20 mechanisms, eight risk prompts and 12 discovery prompts. [Seven additional boundary cases](../../tests/marketing_angles/boundaries.json) exercise zero denominators, an annual premium, incompatible tax bases, rounding, stale availability, translation and sparse outcomes. Their expectations were reviewed separately. They do not feed the preference score. The incompatible-tax example initially produced a lower-bound savings ad. The revised entry explicitly withholds that claim. One English price headline still needs an edit, as described below. The natural-language test on the release candidate triggered the skill for 6/6 intended jobs and 0/6 unrelated jobs. Discovery varies across runs and clients.

Before release, clean local installs were checked with Claude Code's marketplace, the skills CLI (Codex, Claude Code and Gemini CLI targets), and Gemini CLI's own installer with a temporary external-auth configuration. Each copy contained 14 identical package files. Codex and Claude answered short Turkish advertising and English workflow prompts. Gemini was tested for installation only. Automated checks do not certify performance in other sessions or markets.

## What changed across the candidates

The first candidate passed 24/24 for usable briefs, as did its control. The first candidate won 7 briefs, tied 4 and lost 13. At the pair level the counts were 19, 16 and 37. It failed the preference requirement and was withheld. Both arms had zero critical flags. That first test cost an estimated $8.68 for generation plus judging at CLI list prices. See the [first briefs](previous/holdout.json), [original instructions](previous/entry.txt) and [all initial judgments and replies](previous/recorded.jsonl). The first package used the same reference and example files and had no optional calculator.

In the first version, unsupported internal claims sometimes took space in the ad, and follow-up sometimes stopped at the wrong event. The revision starts from the customer's actual next action, separates the creative idea from production checks and requires an explicit decision about both the intended outcome and harm. In development, treating a request to advertise a discount as proof of the offer also caused mistakes. The revision asks for comparable totals and supported terms, and includes a local arithmetic check. Neither arm in the paired trials could execute scripts.

The second candidate passed 24/24 usable briefs, as did its control. Eight wins, four ties and twelve losses failed the preference requirement again. At pair level it won 21, tied 16 and lost 35. Neither arm had critical flags. It cost $7.76 for generation and scoring. See [second briefs](second/holdout.json), [second entry](second/entry.txt), [all second replies and grades](second/recorded.jsonl) and [two matched examples](../../examples/marketing-angles.md).

Although it loaded the skill 72 times, the second candidate read additional files just three times. The last revision first drafts a direct answer and then uses a relevant research note to look for a better alternative. It also asks for consistent tone and individual next steps, and separates a calculation on listed prices from an approved promotion. Early development withheld a requested bilingual calculation when fees were unspecified. The final instructions require stating the assumption.

Every set includes 24 distinct products and situations. Keep the three trials separate. Only the final set is used to assess the last version under the unchanged protocol, generator and judges. A new set under the same design was frozen before each candidate ran. No prompt in the scored 72-brief collection is a repeat of another brief. Different briefs and model variation mean changes between trials cannot be attributed solely to the edits. The author created the synthetic cases. They were withheld from the running model until evaluation, not independently sourced. Never reuse them for a new unseen comparison.

## How to read the drafts

Treat the response as a draft for the intended surface. In an early D15a run, time-zone variables required binding to a real display value and the draft assumed device detection. Check the source of a detected preference. Never render the variable name to a customer. In an earlier X3 run, the ad omitted personal details but a preceding internal explanation repeated a fictional name. Share only reviewed copy, never the entire analysis. Always verify interaction details, conditions and links.

**Rounding and wording** · In boundary case B04 the final model got €228, €199, €29 and 12.7% right in both languages. Its English headline could be read as €228 every month. Use “One year costs €199 upfront or €228 in twelve monthly payments” if the fees and scope match. Arithmetic alone cannot validate an ad.

All commercial test data is synthetic. The source illustrations are linked, excluded from the installation and separate from the package license. Some publisher endpoints reject automated requests. For these, titles and publication records were checked against the publisher's index or DOI metadata. The research notes distinguish product documentation from support for a mechanism.

## Reproduce the checks

Run from the repository root. The offline checks require Python 3.10+ and Git. They do not submit briefs, start an AI client or touch any campaign.

```sh
python3 -B -m unittest discover -s tests
python3 -B evals/marketing-angles/report.py
```

`python3 -B evals/marketing-angles/report.py --previous` or the same command with `--second` prints a historical summary and intentionally exits nonzero for a rejected candidate.

The report replays the [recorded first answers and blind grades](recorded.jsonl) locally. The header records checksums. Subsequent lines hold a relative record name and its payload. Look up the matching prompt in the cases by ID. For example, H01-1-off and H01-1-on are the first two arms of H01. Each review's A and B labels are assigned by `order` in [judge.py](judge.py). Review roles always see opposite orders. The report verifies the hash of each complete grading request, including both exact answer strings. A missing session, mixed versions, changed input, wrong role or unexpected extra answer prevents replay. A model pass still needs the package, risk and installation checks in the protocol.

## Run with a model

These commands are optional. Start with a licensed, logged-in Claude Code CLI. Model calls use your account. Use only synthetic or authorized prompts. The program sends inputs to the model provider and keeps responses under the supplied directory. A fresh project per answer contains only the candidate in the on arm. Both arms allow Read and Skill tools, disable connectors and session persistence, and use project settings only. Each judge has tools disabled. Invoking a skill explicitly is different from natural-language discovery.

The following is a dry run. Check model availability and the planned call count first.

```sh
out=$(mktemp -d)
python3 -B evals/marketing-angles/run.py development "$out"
python3 -B evals/marketing-angles/run.py holdout "$out"
python3 -B evals/marketing-angles/judge.py "$out"
```

For a live run, keep the same output directory throughout. Inspect failures, risky cases, discovery and the cost of pilot responses before continuing. With a new package use a fresh directory. Retain previous failures and do not rerun weak deliveries. These public briefs are suitable for regression testing. Freeze unseen cases before using the results for a new release claim.

```sh
python3 -B evals/marketing-angles/run.py pilot "$out" --run
python3 -B evals/marketing-angles/judge.py "$out" --pilot --run
python3 -B evals/marketing-angles/run.py development "$out" --run
# Review development and calibration before the measured comparison.
python3 -B evals/marketing-angles/run.py holdout "$out" --run
python3 -B evals/marketing-angles/judge.py "$out" --run
python3 -B evals/marketing-angles/report.py "$out" --export "$out/transcript.jsonl"
```

A failed transport with no answer gets at most two retries. The runner stops the queue on a detected account limit. A malformed grade is retained and gets one format correction. `--available` can score completed pairs while generation continues. Finish with a full judge run and avoid overlapping judge processes. Local counters exclude platform work the CLI does not report. Never publish live customer data or session logs.

## Maintenance

Check all linked studies and product documentation at release time, including contradictory findings. For a new card require a decision it changes, a product constraint, a counterexample, original copy and a matching behavior test. Keep a dated record of changes and anonymize approved failure cases. If a bad claim ships, correct or revert only this package and its listing, change the package version, reinstall into a fresh project and repeat the affected check. Existing copies may need a reinstall.

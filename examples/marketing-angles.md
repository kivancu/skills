# Marketing Angles · Show two rows before asking for an account

Install the [skill](../skills/marketing-angles/SKILL.md) and paste this request. The tool and its order data are fictional.

> Use `$marketing-angles` for Satır, a reporting tool for small agencies. A visitor can open our sample without signing in or uploading a file. Selecting S-104 reveals the same order number in two reports. Give me three campaign ideas, one LinkedIn post, a landing hero and a one-variable test. No testimonials or performance claims.

## Three ways into the same product

| Start here | What to show | Use this if… |
|---|---|---|
| “S-104 appears twice. How many orders would you report?” | Circle one ID in each report. Align the two rows. | The reader hasn't noticed the problem yet. |
| “Leave the client export closed.” | Keep the file picker off screen. Open the sample instead. | Sending a client file is the obstacle. |
| “Where did this match come from?” | Click S-104 to see the records behind the match. | Readers understand the problem and doubt the result. |

Start with the question. It gives the reader a small task they can finish on the next screen. If interviews show that hesitation starts at file upload, lead with the second route.

## LinkedIn post

> You’re about to send the Monday numbers. You spot S-104 in both reports.
>
> Would you add both rows to the sales total?
>
> Before you send, compare the order IDs and check the order system. A shared ID tells you which entries deserve a closer look. It can't tell you which channel earned the sale.
>
> Try it in Satır. Open the sample and select S-104 to see both rows. No sign-in or client file required.

## Landing page

**How many orders do you see?**

Two reports share an order number. Select S-104 to compare the source rows. Use our sample without signing in or uploading a file.

**Open the sample** → open the two reports with the ID visible. Make “Show both rows” the action on S-104.

**Rejected line** · “Recover 20% of wasted spend.” We have no evidence of waste, recovery or a percentage. A defensible replacement is “Trace an order number through two reports.”

## Test one headline

Assign eligible new visitors once. Compare “Compare two reports” with “How many orders do you see?” Keep the audience, source, page, sample, button, latency and entry point fixed. Within 24 hours, count each assigned visitor once if they inspect both rows. Divide by all eligible assigned visitors. Track load errors and whether people incorrectly infer attribution. Pause for misleading interpretations. Decide a meaningful difference, error limits, sample size and review date from baseline data before starting.

See the [full channel and lifecycle example](../skills/marketing-angles/examples/sample-report.md), [Turkish capacity example](../skills/marketing-angles/examples/workshop.md), [trial and cancellation](../skills/marketing-angles/examples/trial.md) and [paired comparison](../evals/marketing-angles/README.md). The example here was written for onboarding. Matched model replies are recorded separately.

## How the final candidate changed two Turkish drafts

The following pairs illustrate one win and one loss. They were chosen to show where a reader might make a different decision. They are individual repetitions, not the aggregate result. The [comparison](../evals/marketing-angles/README.md) includes all prompts, replies, independent votes and disagreements.

| Brief | Skill off | Skill on |
|---|---|---|
| H03-1, Kule. Prospects can explore a sample maintenance week before a company admin connects the account. | “Bakım haftanızı Kule'de görün” | “Kule asansör bakım planında örnek bir haftayı inceleyin.” |
| H19-1, İlhamKutusu. A viewer thinks they need woodworking experience just to view a drawing's parts list. | “Marangozluk deneyimin yok mu?” | “Bu çizimde hangi parçalar var?” |

**Kule** · Both reviewers chose the skill. The control explains the limitation in the next sentence, but a reader seeing only the headline could expect to see their own schedule. The revised headline puts the sample first.

**İlhamKutusu** · Both reviewers preferred the control. In a six-second silent ad the control addresses the objection in the first two seconds. The skill waits until the final frame. Keep the actual drawing visible and move the objection forward. An edited first frame could say “İlk çizimin mi? Parçalarına bak.”

```sh
python3 -B evals/marketing-angles/report.py --pair H03-1
python3 -B evals/marketing-angles/report.py --pair H19-1
```

## Earlier comparison

Both examples below come from the second candidate. They are single matched repetitions on fictional Turkish briefs, selected to illustrate a strength and a failure. See [all outcomes](../evals/marketing-angles/README.md) for the other repeats. These are excerpts from the replies, not live customer results.

| Task | Skill off | Skill on |
|---|---|---|
| H19-1, Fener. Get a first-time user to choose a city manually and mark a constellation. | “Şehrini seç, gökyüzüne bak, ilk işaretini koy.” | “Hangi şehrin göğünü açacaksın?” |
| H03-1, Mizan. A public expense demo takes fictional data. Real uploads require a company account and admin rights. | “Kurgu bir giderde itiraz notunu deneyin” | “Bu gidere neden itiraz ederdiniz? Mizan’da kurgu bir satıra notunuzu ekleyin.” |

**Fener** · Both reviewers preferred the skill. Each idea had its own opening, visual and action. The draft included a map-load error and measured first marks only after a complete 24-hour window. Check the interaction before depicting it as a single tap.

**Mizan** · Both reviewers preferred the control. It gave administrators and other visitors different next steps and measured successful real uploads, not only notes added to the sample. Verify the proposed ability to copy a link before using the control's button. For either draft, separately test whether people understand where they can use real data.

To see both complete replies, the two reviewer rationales and the A/B assignment for each pair, run these commands offline.

```sh
python3 -B evals/marketing-angles/report.py --second --pair H19-1
python3 -B evals/marketing-angles/report.py --second --pair H03-1
```

# Replaying 48 fixes in Click, Flask and Express

These are small, reproducible checks of the command-line helpers. They measure retrieval and rule behavior. No model generated the rankings, no upstream app code was executed, and no upstream repository was changed.

## Replaying the original 30 held-out fixes

We used three examples and 15 more fixes to develop test selection. We then froze the ranking and took the next ten eligible commits per repository. This release reuses those same 30 cases. The [previous ranking](https://github.com/kivancu/skills/blob/7b82ba5/examples/holdout.jsonl) placed an upstream-edited file first in 15 cases, in the top three in 20 and anywhere in 21. Giving distinct test files priority over repeated calls, and conventional Python tests priority over support files, raised each count by one. The [new results](holdout.jsonl) include every miss.

| Project | At least one match in top three | At least one match anywhere | Upstream files found | Total suggestions |
|---|---:|---:|---:|---:|
| Click | 7/10 | 8/10 | 10/13 | 23 |
| Flask | 8/10 | 8/10 | 8/10 | 24 |
| Express | 6/10 | 6/10 | 7/11 | 36 |
| **All** | **21/30** | **22/30** | **25/34** | **83** |

Each case starts from the parent commit. We restore only the production file, keeping all test changes hidden. We look for tests the upstream authors edited, using the paths as a proxy for relevance. The tool returned a median of one suggestion per fix, but some lists were long. Upstream authors edited 25 of the 83 suggestions. The remaining 58 may include useful unchanged tests. This comparison cannot measure how many tests would fail or prove a release is safe.

The earlier release had no test ranking. Its raw symbol search returned no matching test file on the 30 held-back changes. With updated symbol extraction alone, raw matches included a relevant test in 8 of 30. The ranked list also uses caller tracing, filename evidence and older Git co-changes. A co-change is labeled separately from a call and only uses history at or before the parent revision.

**Selection.** Traverse up to 1,300 non-merge commits at each pin below in Git log order. Require a subject starting with the word `fix` followed by a space, colon, opening parenthesis or end of line. Require exactly one existing Python or JS source modification under `src/` or `lib/` and at least one existing test modification under `test/` or `tests/`. Exclude the three examples below. The first five per project form the development sample, the next ten the holdout. This scope excludes new tests, broad refactors and many other languages.

## Three worked examples

For each historical fix, start from its parent. Apply only the production file from the fix. Run `impact.py scan --base HEAD` with no hints, leaving the old tests intact. Check whether the test file the maintainers later edited appears in the result. The baseline [a2f0ce5](https://github.com/kivancu/skills/commit/a2f0ce5c8241e91266059aec1fbbaf62c00cf02f) returned no raw lead for any of these files. Each patch changed a function body without changing its declaration.

| Upstream fix | Test file withheld | Candidate rank | What the match means |
|---|---|---|---|
| [Click · short help](https://github.com/pallets/click/commit/f67c2bb6c2f055c1c7a57cd46c3697fc26a7742e) | `tests/test_utils/test_make_default_short_help.py` | 1 of 1 | Qualified Python call |
| [Flask · session transactions](https://github.com/pallets/flask/commit/de8429ffda8cfb54db175529e2bae72a24e1fa7e) | `tests/test_testing.py` | 2 of 2 | A method with a unique name |
| [Express · response headers](https://github.com/expressjs/express/commit/9a34acf03cb818ff3f8bc40e44176e277a25cbb9) | `test/res.send.js` | 1 of 36 | JavaScript text match with a matching test filename |

The relevant file appeared in the first two results in all three cases. Express in particular has many callers of `res.send`. In the 15 separate development cases we found a matching test in six before adding filename and Git co-change hints, in eleven after adding them and in twelve with the current ranking.

## Mine history and check decisions

The same run inspected up to 500 non-merge commits per project since 2020-01-01, plus the current tree. “Fix subjects” counts commit messages matching the keyword filter, including some documentation and maintenance work.

| Pinned checkout | Commits | Fix subjects | Current Python keyword conventions |
|---|---:|---:|---:|
| [Click](https://github.com/pallets/click/tree/fb0a8e1a6283e5267478120a6cc0a01909fff3b0) | 500 | 94 | 3 |
| [Flask](https://github.com/pallets/flask/tree/49943b5a94413a530761350f04e896f76e8d620e) | 500 | 82 | 3 |
| [Express](https://github.com/expressjs/express/tree/2b40687138943154feb41dbf378b3c795db54c72) | 500 | 93 | 0 |

No before-and-after transformation met the three-fix threshold in these windows. One Click file pair was skipped. The Express checkout was shallow. Keyword inference currently uses Python only. Repeated argument fixes and replacement calls are exercised with controlled local histories in [the regression tests](../tests/test_review.py).

**Noise matters.** In Click, 31 of 33 calls to `click.option` passed `help`. Another 10 of 13 calls to `click.style` passed `fg`. The generated Semgrep drafts flagged the same five example locations as the miner for these two conventions. Three of those five are intentional examples of [blinking and underlining](https://github.com/pallets/click/blob/fb0a8e1a6283e5267478120a6cc0a01909fff3b0/examples/colors/colors.py#L38-L39) or [background color](https://github.com/pallets/click/blob/fb0a8e1a6283e5267478120a6cc0a01909fff3b0/examples/termui/termui.py#L19). The other two warrant review. A third signal came from resolving imports. Three of four calls to `click._compat.open_stream` pass `atomic`. The remaining [standard-stream branch](https://github.com/pallets/click/blob/fb0a8e1a6283e5267478120a6cc0a01909fff3b0/src/click/utils.py#L127-L128) uses a relative import. The Semgrep replay did not match this sixth site. Check the intended behavior before adopting a rule.

**Decision recall.** In a disposable Click checkout we attached a test record to `tests/test_utils/test_confirm.py`. The helper followed the [real rename](https://github.com/pallets/click/commit/fb0a8e1a6283e5267478120a6cc0a01909fff3b0) to `tests/integration/test_termui/test_confirm.py`. A separate test guideline based on `click.option` produced two matching locations in the combined impact report. These records are fixtures, not upstream policies. We also created local drafts from the Flask commit and [Express PR 7459](https://github.com/expressjs/express/pull/7459) without saving them to the projects.

## Repeat locally

Use a directory with Git checkouts named `click`, `flask` and `express` containing the pinned revisions and their parents. A full clone is simplest. Run from this repository after cloning the three upstreams.

```bash
projects=$(mktemp -d)
git clone https://github.com/pallets/click.git "$projects/click"
git clone https://github.com/pallets/flask.git "$projects/flask"
git clone https://github.com/expressjs/express.git "$projects/express"
python3 tests/replay.py "$projects" --full
python3 tests/replay.py "$projects" --sample
python3 tests/replay.py "$projects" --holdout
```

The [runner](../tests/replay.py) creates throwaway copies, prints JSON lines and uses only local Git and Python. A deeper clone changes the shallow flag. Add `--pr /path/to/pr.json` for the optional PR draft. To export it, run `gh pr view 7459 --repo expressjs/express --json number,title,body,url,files` and redirect stdout to that file. For an older version use `--skills /path/to/old/skills` without `--full`.

To reproduce the separate Semgrep comparison, run these commands against the pinned Click revision with Semgrep installed. Use a fresh directory for the checkout.

```bash
git clone --no-checkout "$projects/click" "$projects/click-pinned"
git -C "$projects/click-pinned" checkout --detach fb0a8e1a6283e5267478120a6cc0a01909fff3b0
python3 skills/pattern-miner/scripts/mine.py --repo "$projects/click-pinned" --only keyword_convention --format semgrep > "$projects/checks.json"
cd "$projects/click-pinned"
semgrep scan --metrics=off --disable-version-check --config "$projects/checks.json" examples src
```

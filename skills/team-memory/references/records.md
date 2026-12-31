# Decision records

One record lives at `docs/memory/entries/<team>/YYYY-MM-<id>.md`. Shared and tier-zero decisions use `shared`. Metadata between the two `---` lines is JSON. The body is plain Markdown. Keep the record and its generated views in the same review.

| Field | Use |
|---|---|
| `id`, `summary`, `body`, `source` | Required. Use a stable lowercase hyphenated slug, a one-line summary, rationale and a traceable source. |
| `topics`, `paths` | At least one topic slug. Add repository paths or globs. A single star matches one segment and `**` can cross directories. |
| `exclude_paths` | Exact repository-relative file exceptions from reviewed guidance. Recheck ownership after renames. |
| `kind`, `priority` | Default `decision` and `normal`. Other kinds are `guideline`, `note`, `spike` and `thread`. Use `high` for a priority entry. |
| `decided_on`, `review_by` | ISO dates. Decision date defaults to today. Review date is optional. |
| `teams`, `ratified_by` | Slug lists. Record approvals only when a named team has actually agreed. Multi-team and core decisions carry a pending label until ratified. |
| `tier` | 0 for agreed project-wide decisions, 1 for scoped recall, 2 for detail. Core records need at least one named team. |
| `risk` | One line about a remaining consequence. Matching risks survive the recall limit. |
| `conflicts_with`, `depends_on` | Lists of existing IDs. A conflict is visible from both sides. Recall also follows immediate dependencies. |
| `supersedes` | ID of an active predecessor. Include the prior core or multi-team decision's teams and their approvals. The original stays in history. |
| `status` | Active by default. An explicitly retired record can be marked `archived` in a reviewed edit. |
| `pattern_id`, `rule` | Optional link to a reviewed pattern and a scoped call check. A rule with `"binding": "import"` requires a resolved Python import, including aliases. Without it, a literal call spelling can also match. See [checks and drafts](workflows.md). |

## Maintenance

Location and topic matches, recency, priority and team membership determine recall order. The default limit is five plus core decisions, matching risks, conflicts and their context. Use `--json` for structured results. Increase `--limit` to inspect additional IDs.

The original entries are authoritative. After manual edits to entries, such as recording an actual ratification, preview `python3 scripts/memory.py index --repo /path/to/repo`. Add `--write` after review. This rebuilds `CORE.md`, `INDEX.md` and `RISKS.md`. The helper refuses to replace a manually edited view. Preserve the edits in a record and resolve the view diff before regenerating. Use `doctor` to check for drift or broken references.

To use an existing collection with different metadata, inspect it first. This helper expects its own record format. Keep unrelated files and unrecognized entries intact.

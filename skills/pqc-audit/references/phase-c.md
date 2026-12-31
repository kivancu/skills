# Phase C · Implement (approved items only, in order)

- Follow the project's branch, commit and PR conventions. Default to one item per branch and PR.
- Show red first. Reproduce the problem with a test or the measurement, make the change, then show the same check green. Put the before and after in the PR description.
- Run the narrowest tests that cover the change. Leave full-suite runs to CI.
- Stop and ask before any of these:
  - adding a dependency
  - a schema change or migration
  - deleting files
  - changing DNS, CDN or certificates
  - writing to production
  - disabling or skipping a test or check
  - force-pushing or merging
  - a heavy image build on a shared machine
- Record the evidence for each step.
- Leave key and secret rotation to the owner. Verify the resulting state without printing the value.
- Report measurement results, tests and any outstanding owner action separately. If a PR was requested, include a "How to test" section.

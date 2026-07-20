---
paths:
  - "corpus/**"
---

# Corpus rules

- These files are assignment-supplied and read-only forever. Hooks and
  checksums enforce it; do not attempt workarounds.
- The corpus is the single source of product truth. Two product lines exist
  (Home R1/N1 vs Pro R5/N5 Pro) with conflicting semantics, and
  `firmware-archive.md` is intentionally outdated — see the `corpus-map` skill
  before reasoning about content.
- If a document appears wrong, contradictory, or corrupted, stop and report it
  to the user; never "fix" it, and never paper over it in application code.
- Tests and evals that need modified documents use copies in
  `tests/fixtures/`, keyed to the same manifest schema.

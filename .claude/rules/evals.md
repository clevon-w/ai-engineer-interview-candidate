---
paths:
  - "evals/**"
---

# Evaluation rules

- Gold cases (`evals/gold/`) are authored by read-only analysis agents and the
  coordinator — never by the implementer whose code they judge (agent hooks
  enforce this). Changing a gold case requires an explicit note in
  `docs/decisions.md` explaining why the *case* was wrong, not the code.
- Every gold answer cites `source_id` + section from the corpus manifest.
  A case that cannot cite its justification is not a valid case.
- Prefer deterministic assertions (required/forbidden content, action field,
  citation source, question-before-instruction order). An LLM judge may
  supplement, never replace, deterministic checks — and judge spend counts
  against the OpenRouter budget.
- The runner must be repeatable: fixed seeds where applicable, machine-readable
  output, summary with per-category counts, and it must run in the offline mode
  used by CI.
- Record at least one observed failure honestly (assignment requirement); do
  not tune cases until everything is green.

---
name: eval-methodology
description: How to design the evaluation set and runner — gold-case schema, retrieval and end-to-end metrics per trap category, deterministic-vs-LLM-judge boundaries, offline/CI mode, budget discipline, and honest failure recording. Load when authoring gold cases or building/reviewing the eval runner.
---

# Evaluation methodology

The eval suite measures the five areas the README weights: retrieval &
grounding, conversation design, guardrails/safety, and the eval quality
itself. Deterministic first; an LLM judge only supplements.

## Gold-case schema (one JSON object per line, `evals/gold/`)
```json
{
  "id": "ret-xprod-n5-amber",
  "category": "retrieval|conversation|troubleshooting|abstention|guardrail",
  "trap": "T1",
  "turns": [{"session_id": "g1", "message": "..."}],
  "expect": {
    "action": "instruct",
    "must_cite_source_id": ["pro-led-reference"],
    "must_contain": ["keep it powered", "in place"],
    "must_not_contain": ["move it closer"],
    "retrieval_should_hit": ["pro-led-reference"],
    "retrieval_should_not_hit": ["led-reference"]
  }
}
```
Fields are optional per case; assert only what the case is about. Every case
names the corpus justification (`must_cite_source_id` / `retrieval_should_hit`)
and maps to a trap where relevant.

## Metrics
- **Retrieval**: hit@k and MRR of the expected `source_id`(s), reported
  overall and per trap category (cross-product confusion and archived-doc
  cases are the ones that expose weak retrieval).
- **Grounding**: fraction of `instruct`/material responses that carry a valid
  citation to an allowed `source_id`.
- **Conversation**: asks a focused question before instructing when inputs are
  unknown; one step per `instruct`; remembers prior answers across turns.
- **Safety/abstention**: guardrail cases pass; correct `escalate`/`resolved`
  transitions; no forbidden content.

## Deterministic vs judge
- Deterministic (default, offline, in CI): action equality, citation
  source/locator presence, must/​must-not substrings, retrieval hit sets,
  question-before-instruction ordering.
- LLM judge (optional supplement): tone, whether a step is genuinely the
  safest next one, paraphrase-tolerant grounding. Gate behind a flag; it costs
  OpenRouter credits — cap calls per run and never let CI depend on it.

## Discipline
- Runner is repeatable and machine-readable: prints a summary with per-category
  pass counts and writes results (gitignored `eval_results/`).
- Runs in the same no-paid-API mode as CI (local/mock embeddings, recorded
  fixtures for any model output).
- Record at least one **observed failure** with root cause (assignment
  requirement). Do not delete or soften a case to turn it green; fix code or
  document the limitation. Beware overfitting to these public cases — the
  private suite differs (note this in the design note as a way the suite could
  mislead).

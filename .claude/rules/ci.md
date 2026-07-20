---
paths:
  - ".github/**"
---

# CI & release rules

- The workflow triggers when `corpus/**` or ingestion code changes (plus PRs to
  `main`) and runs ingestion, retrieval, and evaluation checks **without paid
  credentials**: local/mock embeddings or recorded fixtures and an ephemeral
  store. Document the offline mode in the README.
- CI includes a job that verifies protected files are pristine —
  `shasum -a 256 -c .claude/checksums/protected.sha256` — and scans the tree
  for secrets (`sk-or-` keys, populated `OPENROUTER_API_KEY=`). This is the
  backstop for changes made outside Claude Code entirely.
- CI runs the guard unit tests: `python3 .claude/tests/test_guards.py`.
- Everything CI runs must be deterministic and reproducible. No test may depend
  on network access or a paid model in the default path.
- Release verification is a clean-room replay of the documented interface from a
  fresh checkout of `main`; it fixes nothing and returns evidence-backed
  PASS/FAIL. It must confirm the contract, stdout/stderr discipline, session
  continuity and isolation, pristine protected files, and no tracked secrets.

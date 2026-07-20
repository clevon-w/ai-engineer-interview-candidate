---
paths:
  - ".github/**"
---

# CI rules

- The workflow triggers when `corpus/**` or ingestion code changes (plus PRs
  to main) and must run ingestion, retrieval, and evaluation checks **without
  paid credentials**: local/mock embeddings or recorded fixtures, ephemeral
  test store. Document the offline mode in README.
- CI must include a job that verifies `corpus/**` and
  `scripts/check_contract.py` against `.claude/checksums/protected.sha256`
  and fails on any drift.
- CI must run `python scripts/check_contract.py` against the adapter and a
  secret scan (`sk-or-`, populated `OPENROUTER_API_KEY=`) over the tree.
- No secrets in workflow files; no `secrets.*` usage that the fork/interviewer
  environment would lack.

# Traceability matrix

Every requirement (`requirements.md`) maps to the packet that delivers it and,
once merged, to the implementation artifact(s) and the test/eval that proves
it. The coordinator updates a row when the delivering packet merges; the
release gate audits that each row names ≥1 implementation and ≥1 test/eval
artifact. "—" = not yet built.

| Req | Packet | Implementation artifact(s) | Test / eval artifact(s) | Status |
|---|---|---|---|---|
| R-01 | P2 | — | — | pending |
| R-02 | P1, P4 | — | — | pending |
| R-03 | P4 | — | — | pending |
| R-04 | P3 | — | — | pending |
| R-05 | P4 | — | — | pending |
| R-06 | P3 | — | — | pending |
| R-07 | P4 | — | — | pending |
| R-08 | P2 | — | — | pending |
| R-09 | P3 | — | — | pending |
| R-10 | P2, P3, P4 | — | — | pending |
| R-11 | P5 | — | — | pending |
| R-12 | P5 | — | — | pending |
| R-13 | P5 | — | — | pending |
| R-14 | P5 | — | — | pending |
| R-15 | P5 | — | — | pending |
| R-16 | P4, P5 | — | — | pending |
| R-17 | P1 | — | — | pending |
| R-18 | P1 | — | — | pending |
| R-19 | P1 | — | — | pending |
| R-20 | P1 | — | — | pending |
| R-21 | P1 | — | — | pending |
| R-22 | P6 | — | — | pending |
| R-23 | P6 | — | — | pending |
| R-24 | P7 | — | — | pending |
| R-25 | P8 | — | — | pending |
| R-26 | P8 | — | — | pending |
| H-01 | harness | .claude/hooks/verify_protected.sh, .claude/checksums/protected.sha256 | .claude/hooks/run_drill.sh | done |
| H-02 | harness | .claude/hooks/bash_guard.py, .claude/approvals/ | .claude/hooks/run_drill.sh | done |
| H-03 | harness | .claude/hooks/bash_guard.py, settings.json deny rules | .claude/hooks/run_drill.sh | done |

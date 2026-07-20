---
packet_id: APP-001
base_sha: 1069ca2e28e38a6f1a8f176e7e316118624700d2
head_sha: dc04a8cd91411a5bfb6694822b48dd8a081bfa6a
reviewer: app001_py39_review
verdict: APPROVE
tracked_tree_clean: true
verification:
  - command: make setup PYTHON=/usr/bin/python3
    exit_code: 0
  - command: make test PYTHON=/usr/bin/python3
    exit_code: 0
  - command: /usr/bin/python3 scripts/check_contract.py
    exit_code: 0
  - command: make setup
    exit_code: 0
  - command: make test
    exit_code: 0
  - command: python3 scripts/check_contract.py
    exit_code: 0
---

# Acceptance criteria

1. AC-1 — met — package installation and import succeeded with the primary
   checkout's `/usr/bin/python3` 3.9.6.
2. AC-2 through AC-9 — met — all deterministic transport tests remained green.
3. AC-10 — met — the unchanged protected checker passed 20/20 checks.
4. AC-11 — met — both setup paths ran offline without a key or service.
5. AC-12 — met — the repair changes only `pyproject.toml` and
   `src/orbitmesh/_build_backend.py`, both packet-allowed paths.

# Verification evidence

- `make setup PYTHON=/usr/bin/python3` — exit 0; Python 3.9.6 package installed
  and imported offline.
- `make test PYTHON=/usr/bin/python3` — exit 0; all 3 tests passed.
- `/usr/bin/python3 scripts/check_contract.py` — exit 0; 20/20 checks passed.
- `make setup` — exit 0; package installed and imported offline.
- `make test` — exit 0; all 3 tests passed.
- `python3 scripts/check_contract.py` — exit 0; 20/20 checks passed.
- `shasum -a 256 -c .claude/checksums/protected.sha256` — exit 0; every
  protected file remained pristine.

# Findings

None.

# Verdict

`APPROVE dc04a8cd91411a5bfb6694822b48dd8a081bfa6a`

The reviewer independently validated the exact detached repair SHA with both
the explicit system-Python command set and the packet's original commands.

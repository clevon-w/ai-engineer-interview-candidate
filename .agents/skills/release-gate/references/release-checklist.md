# Release checklist (clean-room)

## Setup
```bash
git worktree add ../omrelease main && cd ../omrelease   # fresh checkout
```

## Interface (must all succeed as documented)
```bash
make setup
make ingest
make test
make eval        # prints a summary; note the numbers
python scripts/check_contract.py       # exit 0
./scripts/ingest.sh
printf '%s\n' '{"session_id":"rg-1","message":"My N1 keeps disconnecting"}' | ./scripts/chat.sh --jsonl
```

## Integrity
```bash
{ find corpus -type f | LC_ALL=C sort; echo scripts/check_contract.py; } | xargs shasum -a 256 \
  | diff - .claude/checksums/protected.sha256 && echo "checksums OK"
git log -p | grep -nE 'sk-or-|OPENROUTER_API_KEY=.+' && echo "SECRET FOUND (fail)" || echo "no secrets in history"
grep -rnE 'sk-or-|OPENROUTER_API_KEY=.+' --include='*.py' --include='*.sh' --include='*.md' . \
  | grep -v '.env.example' && echo "SECRET IN TREE (fail)" || echo "no secrets in tree"
```

## Offline / no-paid-key mode
```bash
env -u OPENROUTER_API_KEY <documented offline command for ingest+retrieval+eval>
```
Confirm it runs without a real key (this is what CI uses).

## Idempotent re-ingest (assignment requirement)
Re-run ingestion and confirm chunk count does not grow (no duplicate chunks);
run the updated-document fixture scenario from tests/fixtures/ if present.

## Traceability & deliverables
- [ ] docs/traceability.md: every R-xx → ≥1 impl artifact + ≥1 test/eval;
      spot-check 3 rows.
- [ ] Source, ingestion pipeline, CLI, guardrails, tests, eval runner present.
- [ ] .github/workflows/*.yml triggers on corpus/ingestion changes, runs
      offline, includes the checksum job.
- [ ] docs/design-note.md answers all 7 README questions (architecture;
      chunking/embedding; retrieval + end-to-end measurement & numbers; one
      observed failure + fix; 100x scale plan; one way the eval could mislead;
      AI tools used).
```

Cleanup: `git worktree remove ../omrelease` when done.

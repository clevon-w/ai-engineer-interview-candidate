# Review checklist

## Correctness
- [ ] Each AC verified by your own command run or direct file inspection.
- [ ] Edge cases of the packet's interfaces handled (empty input, malformed
      JSON line, unknown session_id, missing index, absent API key).
- [ ] Errors go to stderr; stdout stays pure JSONL in adapter paths.

## Tests
- [ ] New/changed behavior has tests in this diff; tests fail if the feature
      is reverted (spot-check one by reading, not trusting names).
- [ ] Default test run is offline; paid-API tests are opt-in and marked.
- [ ] No test reads or copies from `evals/gold/`.

## Grounding & domain
- [ ] No OrbitMesh product facts, procedures, or safety text hardcoded in
      src/ (mechanisms fine, facts not) — rules/python.md.
- [ ] Anything touching retrieval/guardrails is consistent with the
      corpus-map trap register (product-line conditioning, archived docs).

## Hygiene
- [ ] Diff contains no changes under corpus/, scripts/check_contract.py,
      .claude/, evals/gold/, or any .env*.
- [ ] No secrets (sk-or-, populated OPENROUTER_API_KEY=) anywhere in the diff.
- [ ] Commits follow `PNN:` convention; no unrelated drive-by changes.
- [ ] Budget: no code path silently calls OpenRouter in dev/test defaults.

## Traceability
- [ ] The packet's R-xx claims are actually advanced by this diff.
- [ ] Deviations declared in the handoff report are acceptable and recorded.

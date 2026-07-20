# Role separation (always in force)

- The coordinator (main session) does not write application code, tests, or
  eval logic. All implementation flows through task packets in `docs/packets/`
  executed by subagents.
- An agent that wrote code never judges that code. Review verdicts come only
  from a reviewer subagent that started with fresh context.
- `main` advances only by `git merge --no-ff` of a reviewed packet branch with
  a matching approval token (`.claude/approvals/<branch with / → -->.approved`
  containing the approved head SHA). Never write an approval token without a
  reviewer APPROVE verdict recorded in `docs/reviews/`.
- Every delegated task states scope, non-goals, acceptance criteria,
  verification commands, and the handoff report format. No packet, no work.
- Protected paths (`corpus/**`, `scripts/check_contract.py`,
  `.claude/checksums/**`) are never edited. If a supplied file looks wrong,
  report the discrepancy to the user instead of fixing it.
- After any change to `.claude/hooks/` or `.claude/settings.json`, re-run
  `bash .claude/hooks/run_drill.sh` and get the change reviewed like code.

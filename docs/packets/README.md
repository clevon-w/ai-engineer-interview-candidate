# Task packets

One file per delegated unit of work: `P-<nn>-<slug>.md`, authored by the
coordinator from `.claude/skills/packet-authoring/references/packet-template.md`.

A packet is the complete context an implementer receives (plus CLAUDE.md,
rules, and preloaded skills). Lifecycle: `ready → in-progress → in-review →
approved → merged`, mirrored in `docs/status.md`. Review verdicts are saved to
`docs/reviews/P-<nn>.md`; on APPROVE the coordinator writes the approval token
in `.claude/approvals/` and performs the gated merge.

No packets exist yet — they are created starting in Phase 3.

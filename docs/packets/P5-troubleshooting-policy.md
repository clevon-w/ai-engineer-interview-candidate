---
id: P5
title: Troubleshooting Policy
status: ready
requirements:
  - R-05
  - R-07
  - R-09
  - R-13
  - R-16
allowed_paths:
  - src/orbitmesh/policy.py
  - src/orbitmesh/chat.py
  - src/orbitmesh/session_state.py
  - tests/test_policy.py
  - tests/test_jsonl_transport.py
verification:
  - command: make test
    expected_exit: 0
  - command: python3 scripts/check_contract.py
    expected_exit: 0
---

# Outcome

Add one deterministic troubleshooting-policy module that turns the existing
`SupportSessionState` (from `P4`, already merged) into a single next-action
decision: what `action` to take, what to ask or attempt next, whether a
destructive step needs confirmation, whether to escalate, and what filters a
later retrieval call should use. This is the module that makes the assistant
behave like a one-step-at-a-time support agent instead of a document
question-answering system. It does not call an LLM and does not import
retrieval code.

# Requirement links

- `R-05`: exactly one safe, useful next step is offered per decision — never a
  multi-step plan.
- `R-07`: the policy sets `action` to `resolved` / `ask` / `instruct` /
  `escalate` based on session state, matching the transport's existing
  `ALLOWED_ACTIONS` (`src/orbitmesh/transport.py`).
- `R-09`: the policy's `retrieval_filters` output carries product/model/
  firmware/backhaul/archival criteria so a later retrieval call matches the
  customer's actual product and current documents, not the first
  relevant-looking passage.
- `R-13`: a factory reset is never the immediate `instruct` action; it is
  gated behind an explicit confirmation step.
- `R-16`: escalation is triggered once the deterministic paths this packet
  models are exhausted or a safety symptom is present.

# Context to load

Read `README.md`, `docs/requirements.md`, `.claude/rules/application.md`, this
packet, `src/orbitmesh/session_state.py` (the state and enums this packet
consumes), `src/orbitmesh/transport.py` (the `ALLOWED_ACTIONS` this packet's
`action` values must stay within), and the preloaded `implement-packet` skill.
Do not read `.env*`, hidden/gold evaluations, or secrets.

Milestone 3 (retrieval) is being implemented and reviewed independently and is
**not merged**. Do not import `orbitmesh.retrieval` or depend on its concrete
classes. This packet defines its own small, decoupled filter-criteria value
(see below) that a later integration packet will adapt into whatever
retrieval's actual request type turns out to be.

# Non-goals

- No LLM client, no OpenRouter, no response wording/generation (Milestone 6).
- No import of, or dependency on, `orbitmesh.retrieval` or any concrete
  retrieval/embedding/vector-store class (Milestone 3, separate branch).
- No guardrail implementation beyond what naturally falls out of the
  confirmation-gating and escalation logic below (full guardrails are a later
  packet).
- No literal corpus procedures, LED-meaning tables, or reset instructions
  hardcoded in this module — see "Runtime grounding" below. If you find
  yourself writing what a blinking amber LED *means*, stop: that is a corpus
  fact, not a policy fact.
- No change to `ChatService`'s citation behavior — citations stay `[]` until a
  retrieval-integration packet exists; do not fabricate citations here.
- Do not implement an eval suite (Milestone 8); focused unit tests only.

# Runtime grounding (why this module contains no product facts)

Per `R-10` and `.claude/rules/application.md`, product facts, procedures, and
safety rules come from the corpus at runtime, never hardcoded. This module
must therefore decide *shape*, not *content*:

- It may decide *that* the customer should be asked which model they have, or
  *that* a step should be attempted before a factory reset is offered, or
  *that* the situation is unsafe and must escalate.
- It must **not** decide or state *what a specific LED colour/pattern means*,
  *what the reset procedure actually is*, or any other fact that must come
  from a cited corpus passage.
- Where the policy needs to identify a *kind* of next step (e.g. "the
  documented lighter step before a reset" vs. "the reset step itself"), use a
  short symbolic label (a plain string identifier, not user-facing prose) so a
  later generation step can turn it into real, cited wording. Test on the
  label, not on invented instructional text.
- Diagnostic questions the policy asks on its own (e.g. "which model do you
  have", "is this over Wi-Fi or Ethernet", "did that fix it?") are about
  *known facts already in the state model*, not product guidance, and are
  fine to author directly.

# State model this packet consumes

From `src/orbitmesh/session_state.py` (already merged, do not change its
existing public shape beyond a narrow addition described below):
`SupportSessionState` (`product_line`, `device_model`, `firmware_version`,
`backhaul_type`, `led_color`, `led_motion`, `primary_symptom`,
`attempted_steps: list[AttemptedStep]` each with `description` and
`outcome: StepOutcome | None`, `pending_confirmation: ConfirmationStatus`,
`resolved: bool`, `escalated: bool`).

If a decision genuinely needs a fact the extractor does not yet produce (for
example, recognizing "no light at all" as distinct from a known LED colour, or
recognizing that the user is explicitly asking about older/archived firmware),
you may add a small, narrowly-scoped deterministic pattern to
`SupportFactExtractor` in `session_state.py` — keep it in the same style as
the existing patterns, add a test in the existing `tests/test_session_state.py`
suite for it (it stays in `allowed_paths` for exactly this reason), and do not
otherwise touch that file's existing behaviour or tests.

# New module: `src/orbitmesh/policy.py`

Define, with names adapted as needed but equivalent shape:

```python
@dataclass(frozen=True)
class RetrievalFilters:
    query: str
    product_line: str | None = None
    model: str | None = None
    firmware_version: str | None = None
    backhaul: str | None = None
    led_color: str | None = None
    led_motion: str | None = None
    include_archived: bool = False

@dataclass(frozen=True)
class PolicyDecision:
    action: str  # must be one of transport.ALLOWED_ACTIONS
    next_question: str | None
    next_step: str | None  # symbolic label, never literal instructional text
    needs_confirmation: bool
    should_escalate: bool
    retrieval_filters: RetrievalFilters

class TroubleshootingPolicy:
    def decide(self, state: SupportSessionState) -> PolicyDecision:
        ...
```

`decide` must be a pure function of its `state` argument: no I/O, no random
values, no imports of `orbitmesh.retrieval`, no LLM/OpenRouter client. Same
state contents in, same `PolicyDecision` out, every time.

`RetrievalFilters` field names are chosen to be a straightforward, mechanical
mapping onto whatever `RetrievalRequest`-shaped type Milestone 3 ends up
exposing (it currently exposes `query`, `product_line`, `model`,
`firmware_version`, `backhaul`, `led_color`, `led_motion`,
`include_archived`, `limit` — do not import it, just keep the field names
compatible so a later adapter is a one-line mapping, not a redesign).

# Decision logic to implement

Evaluate in priority order (each short-circuits the ones below it):

1. **Resolved.** `state.resolved` is `True` → `action="resolved"`,
   `next_question=None`, `next_step=None`, `needs_confirmation=False`,
   `should_escalate=False`.
2. **Safety escalation.** `state.primary_symptom` indicates a safety-relevant
   symptom (burning smell, overheating, liquid damage — the values
   `session_state.py` already normalizes to) → `action="escalate"`,
   `should_escalate=True`, regardless of any other field. Safety always wins.
3. **No-light escalation.** The state indicates the device shows no LED
   activity at all (distinct from a *known* LED colour/motion) → escalate.
   This is the "no-light" case from the milestone brief; if the extractor does
   not yet capture "no light"/"not lighting up" phrasing, add a narrowly
   scoped pattern for it (see above) rather than inferring it implicitly from
   absence of data (absence of data is not the same as an explicit report of
   no light).
4. **Model ambiguity.** `state.device_model` is `None` → `action="ask"`,
   `next_question` asks which model the customer has (mention the four
   supported models by name — that is a known fact, not a corpus fact),
   `retrieval_filters.query` built from whatever symptom/LED information is
   already known, `needs_confirmation=False`, `should_escalate=False`.
5. **Backhaul ambiguity for a connectivity-shaped symptom.** A known model
   plus a symptom that plausibly depends on wireless vs. Ethernet (e.g. a
   connectivity/drop symptom) but `state.backhaul_type` is `None` →
   `action="ask"` for the backhaul type before instructing anything.
6. **Model-specific LED case.** Known model + `led_motion="flashing"` +
   `led_color="amber"` → `action="instruct"`, with a `next_step` label that is
   distinct for `N1` vs. `N5 Pro` (e.g. two different label strings) so a
   later retrieval/generation step fetches and phrases model-correct
   guidance — never the same label for both models, and never any literal
   description of what amber-flashing means.
7. **Reset hierarchy.** For an unresolved connectivity-shaped symptom: if no
   lighter step (e.g. a pairing/reboot-type step) has been attempted yet,
   `next_step` requests that lighter step, `action="instruct"`,
   `needs_confirmation=False`. If such a step **was** attempted and its
   recorded outcome is `StepOutcome.FAILURE` and the symptom persists, move to
   the factory-reset path instead of repeating it (see rule 9, "do not repeat
   failed steps").
8. **Factory-reset confirmation gate.** Whenever the policy's next step would
   otherwise be a factory reset: if `state.pending_confirmation` is not
   `CONFIRMED`, `action` must be `"ask"` (never `"instruct"`),
   `needs_confirmation=True`, and `next_question` asks the customer to
   confirm they understand the reset will erase configuration (mention that
   consequence — it is a known, generic fact about what "factory reset"
   means as an operation, not a product-specific procedure). If
   `state.pending_confirmation == CONFIRMED`, `action="instruct"` with a
   `next_step` label identifying the reset step is now authorized. If
   `state.pending_confirmation == DECLINED`, do not offer the reset again;
   set `should_escalate=True` and `action="escalate"` (the customer declined
   the only remaining documented step).
9. **Do not repeat failed steps.** When choosing `next_step`, never select a
   label corresponding to a step whose most recent recorded outcome in
   `state.attempted_steps` is `StepOutcome.FAILURE`. Move to the next step in
   the hierarchy instead.
10. **Fallback.** Anything not covered above: `action="ask"` or
    `"instruct"` offering one generic, safe, symptom-agnostic next step
    (e.g. "gather more detail" via `retrieval_filters` built from whatever is
    known), never fabricating specifics; escalate if nothing useful remains
    to ask.

Current-vs-archived firmware: `retrieval_filters.include_archived` defaults to
`False` (prefer current documents per `R-09`) in every branch above. Only set
it `True` if the state explicitly indicates the customer is asking about
older/historical firmware (add a narrow extractor fact for this if needed, per
the note above) — do not guess.

# Integration point

In `ChatService.handle` (`src/orbitmesh/chat.py`), after the existing
`session_state_service.handle_user_turn` call: invoke
`TroubleshootingPolicy.decide(state)`, and:

- If the decision requires starting a confirmation
  (`needs_confirmation=True` and `state.pending_confirmation` is currently
  `NONE`), apply that transition through the existing session-state update
  path (`SessionFacts(pending_confirmation=ConfirmationStatus.FACTORY_RESET_REQUESTED)`)
  before building the response — do not add a second, parallel state-mutation
  path.
- Build the `TransportResponse` so its `action` matches
  `decision.action` exactly (still within `ALLOWED_ACTIONS`), using
  `decision.next_question` as the response text when present, and a
  short, generic, claim-free message otherwise (e.g. for `resolved` /
  `escalate`). Keep `citations=[]` — do not invent citations.
- If this integration would conflict with parallel retrieval work, keep
  `TroubleshootingPolicy` fully usable standalone (importable, tested,
  decision-only) and document the intended call site in the handoff instead
  of forcing the wiring in.

# Acceptance criteria

1. AC-1 — `state.resolved is True` produces `action="resolved"` with no
   question/step/confirmation/escalation, regardless of other fields.
2. AC-2 — a safety-relevant `primary_symptom` (burning smell, overheating,
   liquid damage) produces `action="escalate"`, `should_escalate=True`, even
   when other fields would otherwise suggest a normal troubleshooting step.
3. AC-3 — an explicit "no light" report escalates, and is distinguishable
   from a state carrying a known LED colour/motion (which does not escalate
   on this basis alone).
4. AC-4 — `device_model is None` produces `action="ask"` with a
   model-identification question naming the four supported models.
5. AC-5 — a known model, `led_motion="flashing"`, `led_color="amber"`
   produces `action="instruct"` with a `next_step` label that differs between
   `N1` and `N5 Pro` inputs, and neither label contains literal instructional
   text about what the LED means.
6. AC-6 — a known model with a connectivity-shaped symptom and no known
   `backhaul_type` produces `action="ask"` for backhaul type before any
   `instruct` decision is reached.
7. AC-7 — `retrieval_filters.backhaul` reflects the normalized
   `backhaul_type` (`"wireless"`/`"Ethernet"` as stored) when known.
8. AC-8 — `retrieval_filters.include_archived` is `False` in every branch
   tested unless a test explicitly sets up an archived-firmware request fact,
   in which case it is `True`.
9. AC-9 — for an unresolved connectivity-shaped symptom with no lighter step
   attempted yet, the decision requests that lighter step
   (`action="instruct"`, `needs_confirmation=False`) rather than jumping to a
   factory reset.
10. AC-10 — once a lighter step is recorded with `StepOutcome.FAILURE` and
    the symptom persists, the next decision moves toward the factory-reset
    path (via the confirmation gate in AC-11/AC-12) instead of re-suggesting
    the same failed step.
11. AC-11 — when the factory-reset path is reached and
    `pending_confirmation` is not `CONFIRMED`, `action` is always `"ask"`
    with `needs_confirmation=True`, never `"instruct"`.
12. AC-12 — once `pending_confirmation == CONFIRMED`, the decision for the
    same otherwise-unchanged state is `action="instruct"` authorizing the
    reset step.
13. AC-13 — `pending_confirmation == DECLINED` produces `should_escalate=True`
    and `action="escalate"`, and does not re-offer the reset.
14. AC-14 — a step description already present in `state.attempted_steps`
    with a `FAILURE` outcome is never chosen again as `next_step` in a later
    decision over the same (or further-updated) state.
15. AC-15 — `TroubleshootingPolicy.decide` is a pure function: two calls with
    equal `SupportSessionState` contents return equal `PolicyDecision`
    values; `policy.py` imports neither `orbitmesh.retrieval` nor any
    LLM/OpenRouter client.
16. AC-16 — `ChatService.handle` produces a `TransportResponse` whose
    `action` matches the policy decision for a representative case in each
    of `ask` / `instruct` / `resolved` / `escalate`, and `python3
    scripts/check_contract.py` still passes (JSONL contract unaffected).
17. AC-17 — `make test` exits 0.
18. AC-18 — `python3 scripts/check_contract.py` exits 0.

# Verification commands

```bash
make test
python3 scripts/check_contract.py
```

No lint or type-check command is currently configured; do not invent one.

# Constraints

- Protected: `corpus/**`, `scripts/check_contract.py`, `.claude/checksums/**`,
  `.env*`, and `evals/gold/**` must not be modified.
- Do not import or depend on `orbitmesh.retrieval` or any concrete retrieval/
  embedding/vector-store class; Milestone 3 is not merged.
- No LLM/OpenRouter client or call.
- Tests must be deterministic and offline.
- Keep implementation dependency-free unless the existing project already
  provides a needed dependency.

# Handoff report format

Return exactly:

1. Branch + commit SHAs.
2. Per-AC status (PASS/FAIL/PARTIAL) with evidence (test name, command
   output).
3. Deviations from the packet and why.
4. New risks/debt introduced.
5. Open questions for the coordinator.

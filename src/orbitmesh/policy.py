"""Deterministic troubleshooting policy: state in, one next action out.

This module decides *shape* (what kind of next step to take), never
*content* (what a specific LED colour means or what a reset procedure says).
Literal product facts and procedures come from the corpus at runtime via a
later retrieval/generation step; this module only ever emits short symbolic
``next_step`` labels for that later step to resolve, plus self-contained
diagnostic questions about facts already present in the session state model
(which model the customer has, which backhaul they use, whether they
understand what a factory reset does as a generic operation).

``TroubleshootingPolicy.decide`` is a pure function of its ``state`` argument:
no I/O, no randomness, no imports of ``orbitmesh.retrieval`` or any
LLM/OpenRouter client.
"""

from __future__ import annotations

from dataclasses import dataclass

from orbitmesh.session_state import (
    AttemptedStep,
    ConfirmationStatus,
    StepOutcome,
    SupportSessionState,
)

# Product symptom values that `SupportFactExtractor` already normalizes to
# a safety-relevant `primary_symptom`. Kept in sync with
# `SupportFactExtractor._SYMPTOM_PATTERNS` in `session_state.py` — these are
# internal category identifiers, not corpus content.
SAFETY_SYMPTOMS = frozenset({"burning smell", "overheating", "liquid damage"})

# `led_color` sentinel `SupportFactExtractor` assigns when the customer
# explicitly reports no LED activity at all (distinct from an unset/unknown
# LED, which is simply `None`).
NO_LIGHT_SENTINEL = "none"

# The four OrbitMesh models supported by this assistant. Naming them is a
# known product-line fact (not a corpus procedure), and is exactly what
# `session_state.SupportFactExtractor` already recognizes in user text.
SUPPORTED_MODELS = ("N1", "N5 Pro", "R1", "R5 Pro")

MODEL_QUESTION = (
    "Which OrbitMesh model do you have — N1, N5 Pro, R1, or R5 Pro?"
)
BACKHAUL_QUESTION = (
    "Is the device connected over Wi-Fi (wireless), or a wired Ethernet "
    "connection?"
)
RESET_CONFIRM_QUESTION = (
    "The next step is a factory reset, which will erase the device's current "
    "configuration and cannot be undone. Do you want to proceed?"
)

# Symbolic next-step labels. A later generation step resolves each label into
# real, cited wording — none of these strings are user-facing prose.
NEXT_STEP_LIGHTER_RECOVERY = "attempt_lighter_recovery_step"
NEXT_STEP_FACTORY_RESET = "factory_reset_step"
NEXT_STEP_LED_AMBER_FLASHING_N1 = "led_amber_flashing_guidance_n1"
NEXT_STEP_LED_AMBER_FLASHING_N5_PRO = "led_amber_flashing_guidance_n5_pro"
NEXT_STEP_LED_AMBER_FLASHING_DEFAULT = "led_amber_flashing_guidance_default"

_LED_AMBER_FLASHING_LABELS = {
    "N1": NEXT_STEP_LED_AMBER_FLASHING_N1,
    "N5 Pro": NEXT_STEP_LED_AMBER_FLASHING_N5_PRO,
}

# Free-text keyword fingerprints used only to tell *which generic kind* of
# already-attempted step a customer described (lighter recovery vs. a reset),
# never to describe what either step actually does.
_LIGHTER_STEP_KEYWORDS = (
    "reboot",
    "restart",
    "power cycle",
    "power-cycle",
    "re-pair",
    "repair",
    "unplug",
)
_RESET_STEP_KEYWORDS = ("factory reset", "reset")


@dataclass(frozen=True)
class RetrievalFilters:
    """Criteria a later retrieval call should use, mechanically mapped onto
    whatever `RetrievalRequest`-shaped type Milestone 3 exposes."""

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
    """One deterministic next-action decision derived from session state."""

    action: str  # one of orbitmesh.transport.ALLOWED_ACTIONS
    next_question: str | None
    next_step: str | None  # symbolic label, never literal instructional text
    needs_confirmation: bool
    should_escalate: bool
    retrieval_filters: RetrievalFilters


class TroubleshootingPolicy:
    """Turn `SupportSessionState` into a single, safe next-action decision."""

    def decide(self, state: SupportSessionState) -> PolicyDecision:
        """Return the next `PolicyDecision` for `state`. Pure: no I/O."""
        filters = self._build_filters(state)

        # 1. Resolved.
        if state.resolved:
            return self._decision("resolved", filters=filters)

        # 2. Safety escalation — always wins.
        if state.primary_symptom in SAFETY_SYMPTOMS:
            return self._decision("escalate", should_escalate=True, filters=filters)

        # 3. No-light escalation (explicit report, not absence of data).
        if state.led_color == NO_LIGHT_SENTINEL:
            return self._decision("escalate", should_escalate=True, filters=filters)

        # 4. Model ambiguity.
        if state.device_model is None:
            return self._decision(
                "ask", next_question=MODEL_QUESTION, filters=filters
            )

        # 5. Backhaul ambiguity for a connectivity-shaped symptom. The
        # extractor currently only distinguishes safety symptoms from
        # everything else, so any unresolved, non-safety case reaching this
        # point is treated as connectivity-shaped by default.
        if state.backhaul_type is None:
            return self._decision(
                "ask", next_question=BACKHAUL_QUESTION, filters=filters
            )

        # 6. Model-specific LED case.
        if state.led_motion == "flashing" and state.led_color == "amber":
            label = _LED_AMBER_FLASHING_LABELS.get(
                state.device_model, NEXT_STEP_LED_AMBER_FLASHING_DEFAULT
            )
            return self._decision("instruct", next_step=label, filters=filters)

        # 7–9. Reset hierarchy: try the lighter step before ever reaching a
        # reset, never repeat a step whose latest recorded outcome failed.
        lighter_outcome = self._latest_outcome(state.attempted_steps, _LIGHTER_STEP_KEYWORDS)
        if lighter_outcome is None:
            return self._decision(
                "instruct", next_step=NEXT_STEP_LIGHTER_RECOVERY, filters=filters
            )

        reset_outcome = self._latest_outcome(state.attempted_steps, _RESET_STEP_KEYWORDS)
        if reset_outcome == StepOutcome.FAILURE:
            # The only documented step in this hierarchy already failed.
            return self._decision("escalate", should_escalate=True, filters=filters)

        # 8. Factory-reset confirmation gate.
        if state.pending_confirmation == ConfirmationStatus.DECLINED:
            return self._decision("escalate", should_escalate=True, filters=filters)
        if state.pending_confirmation == ConfirmationStatus.CONFIRMED:
            return self._decision(
                "instruct", next_step=NEXT_STEP_FACTORY_RESET, filters=filters
            )
        return self._decision(
            "ask",
            next_question=RESET_CONFIRM_QUESTION,
            needs_confirmation=True,
            filters=filters,
        )

    def _decision(
        self,
        action: str,
        *,
        filters: RetrievalFilters,
        next_question: str | None = None,
        next_step: str | None = None,
        needs_confirmation: bool = False,
        should_escalate: bool = False,
    ) -> PolicyDecision:
        return PolicyDecision(
            action=action,
            next_question=next_question,
            next_step=next_step,
            needs_confirmation=needs_confirmation,
            should_escalate=should_escalate,
            retrieval_filters=filters,
        )

    def _latest_outcome(
        self, attempted_steps: list[AttemptedStep], keywords: tuple[str, ...]
    ) -> StepOutcome | None:
        matched: AttemptedStep | None = None
        for step in attempted_steps:
            description = step.description.lower()
            if any(keyword in description for keyword in keywords):
                matched = step
        return matched.outcome if matched else None

    def _build_filters(self, state: SupportSessionState) -> RetrievalFilters:
        query_parts = [
            part
            for part in (
                state.primary_symptom,
                f"{state.led_color} LED" if state.led_color else None,
                f"{state.led_motion} LED" if state.led_motion else None,
            )
            if part
        ]
        query = " ".join(query_parts) if query_parts else "general troubleshooting"
        return RetrievalFilters(
            query=query,
            product_line=state.product_line,
            model=state.device_model,
            firmware_version=state.firmware_version,
            backhaul=state.backhaul_type,
            led_color=state.led_color,
            led_motion=state.led_motion,
            include_archived=bool(state.requests_archived_firmware),
        )

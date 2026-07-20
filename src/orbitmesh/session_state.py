"""Typed, process-local support session state and shallow fact extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class StepOutcome(str, Enum):
    """User-reported outcome for an attempted support step."""

    SUCCESS = "success"
    FAILURE = "failure"


class ConfirmationStatus(str, Enum):
    """Pending confirmation state used by later policy code."""

    NONE = "none"
    FACTORY_RESET_REQUESTED = "factory_reset_requested"
    CONFIRMED = "confirmed"
    DECLINED = "declined"


@dataclass
class AttemptedStep:
    """One support step the user reports having attempted."""

    description: str
    outcome: StepOutcome | None = None


@dataclass
class AttemptedStepFact:
    """Extracted attempted-step fact before it is merged into session state."""

    description: str
    outcome: StepOutcome | None = None


@dataclass
class SupportSessionState:
    """Compact state retained across turns for one support session."""

    session_id: str
    product_line: str | None = None
    device_model: str | None = None
    firmware_version: str | None = None
    backhaul_type: str | None = None
    led_color: str | None = None
    led_motion: str | None = None
    primary_symptom: str | None = None
    attempted_steps: list[AttemptedStep] = field(default_factory=list)
    pending_confirmation: ConfirmationStatus = ConfirmationStatus.NONE
    resolved: bool = False
    escalated: bool = False
    requests_archived_firmware: bool = False


@dataclass
class SessionFacts:
    """Explicit facts extracted from a single user turn."""

    product_line: str | None = None
    device_model: str | None = None
    firmware_version: str | None = None
    backhaul_type: str | None = None
    led_color: str | None = None
    led_motion: str | None = None
    primary_symptom: str | None = None
    attempted_steps: list[AttemptedStepFact] = field(default_factory=list)
    reported_outcome: StepOutcome | None = None
    pending_confirmation: ConfirmationStatus | None = None
    resolved: bool | None = None
    escalated: bool | None = None
    requests_archived_firmware: bool | None = None


class SessionStore:
    """In-memory support-session store keyed by validated session IDs."""

    def __init__(self) -> None:
        self._sessions: dict[str, SupportSessionState] = {}

    def get_or_create(self, session_id: str) -> SupportSessionState:
        """Return the existing state or create a typed default state."""
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty string")
        key = session_id.strip()
        state = self._sessions.get(key)
        if state is None:
            state = SupportSessionState(session_id=key)
            self._sessions[key] = state
        return state

    def update(self, session_id: str, facts: SessionFacts) -> SupportSessionState:
        """Merge explicit facts into a session without clearing omitted fields."""
        state = self.get_or_create(session_id)
        for field_name in (
            "product_line",
            "device_model",
            "firmware_version",
            "backhaul_type",
            "led_color",
            "led_motion",
            "primary_symptom",
        ):
            value = getattr(facts, field_name)
            if value is not None:
                setattr(state, field_name, value)

        for step_fact in facts.attempted_steps:
            self._merge_attempted_step(state, step_fact)

        if facts.reported_outcome is not None and not facts.attempted_steps:
            self._attach_outcome_to_latest_step(state, facts.reported_outcome)

        if facts.pending_confirmation is not None:
            state.pending_confirmation = facts.pending_confirmation
        if facts.resolved is not None:
            state.resolved = facts.resolved
        if facts.escalated is not None:
            state.escalated = facts.escalated
        if facts.requests_archived_firmware is not None:
            state.requests_archived_firmware = facts.requests_archived_firmware
        return state

    def _merge_attempted_step(
        self, state: SupportSessionState, step_fact: AttemptedStepFact
    ) -> None:
        key = _normalize_step_key(step_fact.description)
        for existing in state.attempted_steps:
            if _normalize_step_key(existing.description) == key:
                if step_fact.outcome is not None:
                    existing.outcome = step_fact.outcome
                return
        state.attempted_steps.append(
            AttemptedStep(description=step_fact.description, outcome=step_fact.outcome)
        )

    def _attach_outcome_to_latest_step(
        self, state: SupportSessionState, outcome: StepOutcome
    ) -> None:
        if state.attempted_steps:
            state.attempted_steps[-1].outcome = outcome


class SupportFactExtractor:
    """Extract obvious support facts from a user turn without using an LLM."""

    _MODEL_PATTERNS = (
        (re.compile(r"\bN5\s+Pro\b", re.IGNORECASE), "N5 Pro", "N"),
        (re.compile(r"\bR5\s+Pro\b", re.IGNORECASE), "R5 Pro", "R"),
        (re.compile(r"\bN1\b", re.IGNORECASE), "N1", "N"),
        (re.compile(r"\bR1\b", re.IGNORECASE), "R1", "R"),
    )
    _BACKHAUL_PATTERNS = (
        (re.compile(r"\b(?:wi-?fi|wifi|wireless)\b", re.IGNORECASE), "wireless"),
        (re.compile(r"\b(?:ethernet|wired)\b", re.IGNORECASE), "Ethernet"),
    )
    _LED_COLOR_PATTERNS = (
        (
            re.compile(
                r"\b(?:no\s+light(?:s)?\s+at\s+all|no\s+light(?:s)?\s+on|"
                r"not\s+lighting\s+up|no\s+led(?:s)?\s+at\s+all|"
                r"led(?:s)?\s+(?:is|are)\s+completely\s+off|"
                r"light(?:s)?\s+(?:is|are)\s+completely\s+off)\b",
                re.IGNORECASE,
            ),
            "none",
        ),
        (re.compile(r"\bwhite\b", re.IGNORECASE), "white"),
        (re.compile(r"\bblue\b", re.IGNORECASE), "blue"),
        (re.compile(r"\b(?:amber|orange)\b", re.IGNORECASE), "amber"),
        (re.compile(r"\bred\b", re.IGNORECASE), "red"),
        (re.compile(r"\bgreen\b", re.IGNORECASE), "green"),
        (re.compile(r"\bpurple\b", re.IGNORECASE), "purple"),
    )
    _ARCHIVED_FIRMWARE_PATTERN = re.compile(
        r"\b(?:archived|archive|legacy|older|old|historical|previous|"
        r"out-of-support)\s+firmware\b|\bfirmware\s+archive\b",
        re.IGNORECASE,
    )
    _LED_MOTION_PATTERNS = (
        (re.compile(r"\bsolid\b", re.IGNORECASE), "solid"),
        (re.compile(r"\b(?:flashing|blinking)\b", re.IGNORECASE), "flashing"),
        (re.compile(r"\bpulsing\b", re.IGNORECASE), "pulsing"),
    )
    _SYMPTOM_PATTERNS = (
        (re.compile(r"\bburning smell\b", re.IGNORECASE), "burning smell"),
        (re.compile(r"\boverheating\b", re.IGNORECASE), "overheating"),
        (re.compile(r"\bliquid damage\b", re.IGNORECASE), "liquid damage"),
    )
    _FIRMWARE_PATTERN = re.compile(
        r"\b(?:firmware\s+|fw\s+|version\s+)?v?(\d+\.\d+\.\d+)\b",
        re.IGNORECASE,
    )
    _STEP_PATTERN = re.compile(
        r"\b(?:i\s+)?(?:already\s+)?"
        r"(?:tried|attempted|performed|completed|ran)\s+([^.;\n]+)",
        re.IGNORECASE,
    )
    _FAILURE_PATTERN = re.compile(
        r"\b(?:did not work|didn't work|does not work|no change|failed|failure|"
        r"not fixed|problem persists|still broken|still not working)\b",
        re.IGNORECASE,
    )
    _SUCCESS_PATTERN = re.compile(
        r"\b(?:that worked|it worked|fixed|resolved|working now|works now|"
        r"back to normal|normal operation|success)\b",
        re.IGNORECASE,
    )
    _DECLINE_PATTERN = re.compile(
        r"\b(?:no|decline|declined|cancel|cancelled|canceled|do not|don't)\b",
        re.IGNORECASE,
    )
    _CONFIRM_PATTERN = re.compile(
        r"\b(?:yes|confirm|confirmed|proceed|go ahead)\b",
        re.IGNORECASE,
    )

    def extract(self, user_text: str, state: SupportSessionState) -> SessionFacts:
        """Return explicit facts found in one user message."""
        facts = SessionFacts()
        text = user_text if isinstance(user_text, str) else ""

        model_match = self._last_model_match(text)
        if model_match is not None:
            facts.device_model = model_match[0]
            facts.product_line = model_match[1]
        facts.backhaul_type = _last_pattern_value(text, self._BACKHAUL_PATTERNS)
        facts.led_color = _last_pattern_value(text, self._LED_COLOR_PATTERNS)
        facts.led_motion = _last_pattern_value(text, self._LED_MOTION_PATTERNS)
        facts.primary_symptom = _last_pattern_value(text, self._SYMPTOM_PATTERNS)
        facts.firmware_version = self._last_firmware_version(text)
        if self._ARCHIVED_FIRMWARE_PATTERN.search(text):
            facts.requests_archived_firmware = True

        outcome = self._reported_outcome(text)
        facts.reported_outcome = outcome
        facts.attempted_steps = self._attempted_steps(text, outcome)
        if outcome is StepOutcome.SUCCESS:
            facts.resolved = True

        if state.pending_confirmation is ConfirmationStatus.FACTORY_RESET_REQUESTED:
            if self._DECLINE_PATTERN.search(text):
                facts.pending_confirmation = ConfirmationStatus.DECLINED
            elif self._CONFIRM_PATTERN.search(text):
                facts.pending_confirmation = ConfirmationStatus.CONFIRMED
        return facts

    def _last_model_match(self, text: str) -> tuple[str, str] | None:
        matches: list[tuple[int, str, str]] = []
        for pattern, model, product_line in self._MODEL_PATTERNS:
            matches.extend(
                (match.start(), model, product_line)
                for match in pattern.finditer(text)
            )
        if not matches:
            return None
        _, model, product_line = max(matches, key=lambda item: item[0])
        return model, product_line

    def _last_firmware_version(self, text: str) -> str | None:
        matches = list(self._FIRMWARE_PATTERN.finditer(text))
        if not matches:
            return None
        return matches[-1].group(1)

    def _reported_outcome(self, text: str) -> StepOutcome | None:
        if self._FAILURE_PATTERN.search(text):
            return StepOutcome.FAILURE
        if self._SUCCESS_PATTERN.search(text):
            return StepOutcome.SUCCESS
        return None

    def _attempted_steps(
        self, text: str, outcome: StepOutcome | None
    ) -> list[AttemptedStepFact]:
        steps: list[AttemptedStepFact] = []
        for match in self._STEP_PATTERN.finditer(text):
            description = _clean_step_description(match.group(1))
            if description:
                steps.append(AttemptedStepFact(description=description, outcome=outcome))
        return steps


class SessionStateService:
    """Facade that loads, extracts, and updates support state for each turn."""

    def __init__(
        self,
        store: SessionStore | None = None,
        extractor: SupportFactExtractor | None = None,
    ) -> None:
        self._store = store or SessionStore()
        self._extractor = extractor or SupportFactExtractor()

    def get_or_create(self, session_id: str) -> SupportSessionState:
        """Return the current state for a session."""
        return self._store.get_or_create(session_id)

    def handle_user_turn(self, session_id: str, user_text: str) -> SupportSessionState:
        """Extract facts from one user turn and merge them into session state."""
        state = self._store.get_or_create(session_id)
        facts = self._extractor.extract(user_text, state)
        return self._store.update(session_id, facts)

    def apply_facts(self, session_id: str, facts: SessionFacts) -> SupportSessionState:
        """Merge explicit, already-known facts through the same update path."""
        return self._store.update(session_id, facts)


def _last_pattern_value(
    text: str, patterns: tuple[tuple[re.Pattern[str], str], ...]
) -> str | None:
    matches: list[tuple[int, str]] = []
    for pattern, value in patterns:
        matches.extend((match.start(), value) for match in pattern.finditer(text))
    if not matches:
        return None
    return max(matches, key=lambda item: item[0])[1]


def _clean_step_description(description: str) -> str:
    cleaned = re.split(
        r"\s+(?:and|but|then)\s+(?:it|that|there|the\s+issue|the\s+problem|problem)\b",
        description,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    cleaned = re.sub(
        r"\b(?:did not work|didn't work|does not work|no change|failed|failure|not fixed)\b.*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return " ".join(cleaned.strip(" ,").lower().split())


def _normalize_step_key(description: str) -> str:
    return " ".join(description.lower().split())

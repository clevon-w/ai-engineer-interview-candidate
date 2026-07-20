"""Deterministic tests for the troubleshooting-policy decision module."""

from __future__ import annotations

import unittest
from pathlib import Path

from orbitmesh.chat import ChatService
from orbitmesh.policy import (
    NEXT_STEP_FACTORY_RESET,
    NEXT_STEP_LIGHTER_RECOVERY,
    PolicyDecision,
    RetrievalFilters,
    TroubleshootingPolicy,
)
from orbitmesh.session_state import (
    AttemptedStep,
    ConfirmationStatus,
    SessionStateService,
    StepOutcome,
    SupportSessionState,
)
from orbitmesh.transport import ALLOWED_ACTIONS


def _state(**overrides: object) -> SupportSessionState:
    fields = {"session_id": "policy-test"}
    fields.update(overrides)
    return SupportSessionState(**fields)  # type: ignore[arg-type]


class TroubleshootingPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = TroubleshootingPolicy()

    # AC-1
    def test_resolved_state_produces_resolved_action_with_no_further_prompts(self) -> None:
        state = _state(
            resolved=True,
            device_model="N1",
            led_color="amber",
            led_motion="flashing",
            backhaul_type=None,
        )

        decision = self.policy.decide(state)

        self.assertEqual(decision.action, "resolved")
        self.assertIsNone(decision.next_question)
        self.assertIsNone(decision.next_step)
        self.assertFalse(decision.needs_confirmation)
        self.assertFalse(decision.should_escalate)

    # AC-2
    def test_safety_symptom_always_escalates_regardless_of_other_fields(self) -> None:
        for symptom in ("burning smell", "overheating", "liquid damage"):
            with self.subTest(symptom=symptom):
                state = _state(
                    primary_symptom=symptom,
                    device_model="N1",
                    backhaul_type="wireless",
                    led_color="green",
                    led_motion="solid",
                )

                decision = self.policy.decide(state)

                self.assertEqual(decision.action, "escalate")
                self.assertTrue(decision.should_escalate)

    # AC-3
    def test_explicit_no_light_report_escalates_distinct_from_a_known_led_colour(
        self,
    ) -> None:
        no_light = _state(led_color="none")
        decision = self.policy.decide(no_light)
        self.assertEqual(decision.action, "escalate")
        self.assertTrue(decision.should_escalate)

        known_colour = _state(led_color="blue", led_motion="solid")
        decision_known = self.policy.decide(known_colour)
        self.assertNotEqual(decision_known.action, "escalate")
        self.assertFalse(decision_known.should_escalate)

    # AC-4
    def test_unknown_model_asks_a_model_identification_question(self) -> None:
        state = _state()

        decision = self.policy.decide(state)

        self.assertEqual(decision.action, "ask")
        assert decision.next_question is not None
        for model_name in ("N1", "N5 Pro", "R1", "R5 Pro"):
            self.assertIn(model_name, decision.next_question)

    # AC-5
    def test_amber_flashing_led_case_differs_by_model_and_carries_no_literal_text(
        self,
    ) -> None:
        n1_state = _state(
            device_model="N1",
            backhaul_type="wireless",
            led_motion="flashing",
            led_color="amber",
        )
        n5pro_state = _state(
            device_model="N5 Pro",
            backhaul_type="wireless",
            led_motion="flashing",
            led_color="amber",
        )

        n1_decision = self.policy.decide(n1_state)
        n5pro_decision = self.policy.decide(n5pro_state)

        self.assertEqual(n1_decision.action, "instruct")
        self.assertEqual(n5pro_decision.action, "instruct")
        self.assertIsNotNone(n1_decision.next_step)
        self.assertIsNotNone(n5pro_decision.next_step)
        self.assertNotEqual(n1_decision.next_step, n5pro_decision.next_step)
        for label in (n1_decision.next_step, n5pro_decision.next_step):
            assert label is not None
            # A symbolic identifier, not user-facing prose describing what
            # amber-flashing means.
            self.assertNotIn(" ", label)
            self.assertNotIn("means", label.lower())
            self.assertNotIn("indicates", label.lower())

    # AC-6
    def test_unknown_backhaul_is_asked_before_any_instruct_decision(self) -> None:
        state = _state(device_model="N1", backhaul_type=None)

        decision = self.policy.decide(state)

        self.assertEqual(decision.action, "ask")
        self.assertFalse(decision.needs_confirmation)
        self.assertFalse(decision.should_escalate)
        assert decision.next_question is not None
        lowered = decision.next_question.lower()
        self.assertTrue("wi-fi" in lowered or "wifi" in lowered or "wireless" in lowered)
        self.assertIn("ethernet", lowered)

    # AC-7
    def test_retrieval_filters_reflect_normalized_backhaul_when_known(self) -> None:
        for backhaul in ("wireless", "Ethernet"):
            with self.subTest(backhaul=backhaul):
                state = _state(device_model="N1", backhaul_type=backhaul)
                decision = self.policy.decide(state)
                self.assertEqual(decision.retrieval_filters.backhaul, backhaul)

    # AC-8
    def test_include_archived_defaults_false_unless_explicitly_requested(self) -> None:
        state = _state(device_model="N1", backhaul_type="wireless")
        decision = self.policy.decide(state)
        self.assertFalse(decision.retrieval_filters.include_archived)

        archived_state = _state(
            device_model="N1", backhaul_type="wireless", requests_archived_firmware=True
        )
        archived_decision = self.policy.decide(archived_state)
        self.assertTrue(archived_decision.retrieval_filters.include_archived)

    # AC-9
    def test_unresolved_connectivity_symptom_requests_the_lighter_step_first(self) -> None:
        state = _state(device_model="N1", backhaul_type="wireless")

        decision = self.policy.decide(state)

        self.assertEqual(decision.action, "instruct")
        self.assertFalse(decision.needs_confirmation)
        self.assertEqual(decision.next_step, NEXT_STEP_LIGHTER_RECOVERY)

    # AC-10 / AC-11
    def test_failed_lighter_step_moves_toward_the_reset_confirmation_gate(self) -> None:
        state = _state(
            device_model="N1",
            backhaul_type="wireless",
            attempted_steps=[
                AttemptedStep(description="restarted the router", outcome=StepOutcome.FAILURE)
            ],
            pending_confirmation=ConfirmationStatus.NONE,
        )

        decision = self.policy.decide(state)

        self.assertEqual(decision.action, "ask")
        self.assertTrue(decision.needs_confirmation)
        self.assertNotEqual(decision.next_step, NEXT_STEP_LIGHTER_RECOVERY)

    # AC-12
    def test_confirmed_reset_authorizes_the_reset_step(self) -> None:
        state = _state(
            device_model="N1",
            backhaul_type="wireless",
            attempted_steps=[
                AttemptedStep(description="restarted the router", outcome=StepOutcome.FAILURE)
            ],
            pending_confirmation=ConfirmationStatus.CONFIRMED,
        )

        decision = self.policy.decide(state)

        self.assertEqual(decision.action, "instruct")
        self.assertEqual(decision.next_step, NEXT_STEP_FACTORY_RESET)

    # AC-13
    def test_declined_reset_escalates_and_does_not_reoffer(self) -> None:
        state = _state(
            device_model="N1",
            backhaul_type="wireless",
            attempted_steps=[
                AttemptedStep(description="restarted the router", outcome=StepOutcome.FAILURE)
            ],
            pending_confirmation=ConfirmationStatus.DECLINED,
        )

        decision = self.policy.decide(state)

        self.assertEqual(decision.action, "escalate")
        self.assertTrue(decision.should_escalate)
        self.assertNotEqual(decision.next_step, NEXT_STEP_FACTORY_RESET)

    # AC-14
    def test_a_failed_step_is_never_chosen_again_across_further_decisions(self) -> None:
        state = _state(
            device_model="N1",
            backhaul_type="wireless",
            attempted_steps=[
                AttemptedStep(description="restarted the router", outcome=StepOutcome.FAILURE)
            ],
        )

        first = self.policy.decide(state)
        self.assertNotEqual(first.next_step, NEXT_STEP_LIGHTER_RECOVERY)

        state.pending_confirmation = ConfirmationStatus.FACTORY_RESET_REQUESTED
        second = self.policy.decide(state)
        self.assertNotEqual(second.next_step, NEXT_STEP_LIGHTER_RECOVERY)

    # AC-15
    def test_decide_is_a_pure_function_of_equal_state_contents(self) -> None:
        state_a = _state(
            device_model="N1",
            backhaul_type="wireless",
            attempted_steps=[
                AttemptedStep(description="restarted the router", outcome=StepOutcome.FAILURE)
            ],
        )
        state_b = _state(
            device_model="N1",
            backhaul_type="wireless",
            attempted_steps=[
                AttemptedStep(description="restarted the router", outcome=StepOutcome.FAILURE)
            ],
        )

        self.assertIsNot(state_a, state_b)
        self.assertEqual(self.policy.decide(state_a), self.policy.decide(state_b))

    def test_policy_module_imports_neither_retrieval_nor_an_llm_client(self) -> None:
        import orbitmesh.policy as policy_module

        source = Path(policy_module.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import orbitmesh.retrieval", source)
        self.assertNotIn("from orbitmesh.retrieval", source)
        self.assertNotIn("import requests", source)
        self.assertNotIn("import httpx", source)
        self.assertNotIn("import openai", source.lower())
        # Mentioning "OpenRouter" in a comment/docstring (documenting the
        # non-goal) is fine; only an actual client import is forbidden.
        for line in source.splitlines():
            stripped = line.strip()
            if stripped.startswith(("import ", "from ")):
                self.assertNotIn("openrouter", stripped.lower())

    def test_policy_decision_dataclass_shape(self) -> None:
        decision = self.policy.decide(_state())
        self.assertIsInstance(decision, PolicyDecision)
        self.assertIsInstance(decision.retrieval_filters, RetrievalFilters)
        self.assertIn(decision.action, ALLOWED_ACTIONS)


class ChatServicePolicyIntegrationTests(unittest.TestCase):
    """AC-16: ChatService.handle wires the policy decision into a TransportResponse."""

    def _service(self) -> ChatService:
        return ChatService(session_state_service=SessionStateService())

    def test_ask_instruct_resolved_and_escalate_are_reachable_through_chat_service(
        self,
    ) -> None:
        ask_response = self._service().handle("ask-case", "My device will not connect.")
        self.assertEqual(ask_response.action, "ask")
        self.assertEqual(ask_response.citations, [])

        instruct_response = self._service().handle(
            "instruct-case", "My N1 keeps dropping over Wi-Fi."
        )
        self.assertEqual(instruct_response.action, "instruct")
        self.assertEqual(instruct_response.citations, [])

        resolved_response = self._service().handle(
            "resolved-case", "I rebooted the router and it is working now."
        )
        self.assertEqual(resolved_response.action, "resolved")
        self.assertEqual(resolved_response.citations, [])

        escalate_response = self._service().handle(
            "escalate-case", "My N1 has a burning smell coming from it."
        )
        self.assertEqual(escalate_response.action, "escalate")
        self.assertEqual(escalate_response.citations, [])

    def test_reset_confirmation_flow_asks_then_instructs_across_turns(self) -> None:
        service = self._service()
        session_id = "reset-flow"

        service.handle(session_id, "My N1 keeps dropping over Wi-Fi.")
        service.handle(
            session_id, "I tried restarting the router but it did not work."
        )
        ask_for_confirmation = service.handle(session_id, "What should I try next?")
        self.assertEqual(ask_for_confirmation.action, "ask")

        confirmed = service.handle(session_id, "Yes, go ahead.")
        self.assertEqual(confirmed.action, "instruct")


if __name__ == "__main__":
    unittest.main()

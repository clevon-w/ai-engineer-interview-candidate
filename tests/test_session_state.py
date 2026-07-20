"""Deterministic tests for process-local support-session state."""

from __future__ import annotations

import unittest

from orbitmesh.chat import ChatService
from orbitmesh.session_state import (
    ConfirmationStatus,
    SessionFacts,
    SessionStateService,
    SessionStore,
    StepOutcome,
)
from orbitmesh.transport import TransportResponse


class StateAwareAgent:
    """Assert ChatService updates state before delegating to the agent."""

    def __init__(self, state_service: SessionStateService) -> None:
        self.state_service = state_service

    def reply(self, session_id: str) -> TransportResponse:
        state = self.state_service.get_or_create(session_id)
        if state.device_model != "N1":
            raise AssertionError("state was not updated before agent reply")
        return TransportResponse(
            response="Please provide more information.", citations=[], action="ask"
        )


class SessionStateTests(unittest.TestCase):
    def test_get_or_create_returns_typed_default_state_for_non_empty_session(self) -> None:
        store = SessionStore()
        state = store.get_or_create("case-1")

        self.assertIs(store.get_or_create("case-1"), state)
        self.assertIsNone(state.product_line)
        self.assertIsNone(state.device_model)
        self.assertIsNone(state.firmware_version)
        self.assertIsNone(state.backhaul_type)
        self.assertIsNone(state.led_color)
        self.assertIsNone(state.led_motion)
        self.assertIsNone(state.primary_symptom)
        self.assertEqual(state.attempted_steps, [])
        self.assertFalse(state.resolved)
        self.assertFalse(state.escalated)
        self.assertIs(state.pending_confirmation, ConfirmationStatus.NONE)

        with self.assertRaises(ValueError):
            store.get_or_create("")

    def test_same_session_accumulates_state_and_different_sessions_are_isolated(self) -> None:
        service = SessionStateService()

        first = service.handle_user_turn(
            "session-a", "My N5 Pro is on firmware v1.2.3 with Wi-Fi backhaul."
        )
        second = service.handle_user_turn("session-a", "Now the LED is blinking blue.")
        other = service.handle_user_turn(
            "session-b", "My R1 uses Ethernet and has a solid red LED."
        )

        self.assertIs(first, second)
        self.assertEqual(second.device_model, "N5 Pro")
        self.assertEqual(second.product_line, "N")
        self.assertEqual(second.firmware_version, "1.2.3")
        self.assertEqual(second.backhaul_type, "wireless")
        self.assertEqual(second.led_motion, "flashing")
        self.assertEqual(second.led_color, "blue")

        self.assertEqual(other.device_model, "R1")
        self.assertEqual(other.product_line, "R")
        self.assertEqual(other.backhaul_type, "Ethernet")
        self.assertEqual(other.led_motion, "solid")
        self.assertEqual(other.led_color, "red")
        self.assertIsNone(other.firmware_version)

    def test_extraction_recognizes_supported_models_and_safety_symptoms(self) -> None:
        cases = (
            (
                "N1 firmware 1.2.3 wireless white pulsing burning smell",
                "N1",
                "N",
                "wireless",
                "pulsing",
                "white",
                "burning smell",
            ),
            (
                "N5 Pro v2.3.4 wifi green blinking overheating",
                "N5 Pro",
                "N",
                "wireless",
                "flashing",
                "green",
                "overheating",
            ),
            (
                "R1 firmware v3.4.5 wired amber flashing liquid damage",
                "R1",
                "R",
                "Ethernet",
                "flashing",
                "amber",
                "liquid damage",
            ),
            (
                "R5 Pro Ethernet orange solid",
                "R5 Pro",
                "R",
                "Ethernet",
                "solid",
                "amber",
                None,
            ),
        )
        service = SessionStateService()

        for index, case in enumerate(cases):
            message, model, product_line, backhaul, motion, color, symptom = case
            with self.subTest(model=model):
                state = service.handle_user_turn(f"case-{index}", message)
                self.assertEqual(state.device_model, model)
                self.assertEqual(state.product_line, product_line)
                self.assertEqual(state.backhaul_type, backhaul)
                self.assertEqual(state.led_motion, motion)
                self.assertEqual(state.led_color, color)
                self.assertEqual(state.primary_symptom, symptom)

    def test_later_explicit_corrections_replace_only_mentioned_values(self) -> None:
        service = SessionStateService()
        service.handle_user_turn(
            "case-1",
            "My N1 is on firmware 1.2.3 with wifi backhaul and a solid blue LED.",
        )
        corrected = service.handle_user_turn(
            "case-1", "Correction: it is an R1 on v2.0.0 with wired backhaul."
        )

        self.assertEqual(corrected.device_model, "R1")
        self.assertEqual(corrected.product_line, "R")
        self.assertEqual(corrected.firmware_version, "2.0.0")
        self.assertEqual(corrected.backhaul_type, "Ethernet")
        self.assertEqual(corrected.led_color, "blue")
        self.assertEqual(corrected.led_motion, "solid")

    def test_attempted_steps_are_deduplicated_and_failure_attaches_to_step(self) -> None:
        service = SessionStateService()

        first = service.handle_user_turn("case-1", "I tried rebooting the node.")
        self.assertEqual(
            [step.description for step in first.attempted_steps],
            ["rebooting the node"],
        )
        self.assertIsNone(first.attempted_steps[0].outcome)

        second = service.handle_user_turn("case-1", "That did not work.")
        self.assertEqual(len(second.attempted_steps), 1)
        self.assertIs(second.attempted_steps[0].outcome, StepOutcome.FAILURE)

        third = service.handle_user_turn(
            "case-1", "I tried rebooting the node and it did not work."
        )
        self.assertEqual(len(third.attempted_steps), 1)
        self.assertIs(third.attempted_steps[0].outcome, StepOutcome.FAILURE)

    def test_pending_factory_reset_confirmation_can_be_requested_confirmed_and_cancelled(self) -> None:
        store = SessionStore()
        requested = store.update(
            "case-1",
            SessionFacts(
                pending_confirmation=ConfirmationStatus.FACTORY_RESET_REQUESTED
            ),
        )
        self.assertIs(
            requested.pending_confirmation,
            ConfirmationStatus.FACTORY_RESET_REQUESTED,
        )

        service = SessionStateService(store=store)
        confirmed = service.handle_user_turn("case-1", "Yes, I confirm.")
        self.assertIs(confirmed.pending_confirmation, ConfirmationStatus.CONFIRMED)

        store.update(
            "case-1",
            SessionFacts(
                pending_confirmation=ConfirmationStatus.FACTORY_RESET_REQUESTED
            ),
        )
        declined = service.handle_user_turn("case-1", "Cancel that request.")
        self.assertIs(declined.pending_confirmation, ConfirmationStatus.DECLINED)

    def test_success_resolves_but_suggested_actions_do_not(self) -> None:
        service = SessionStateService()

        suggested = service.handle_user_turn("case-1", "Try rebooting the node.")
        self.assertFalse(suggested.resolved)
        self.assertEqual(suggested.attempted_steps, [])

        resolved = service.handle_user_turn(
            "case-1", "That worked and everything is back to normal."
        )
        self.assertTrue(resolved.resolved)

    def test_escalated_status_can_be_represented_without_policy(self) -> None:
        store = SessionStore()
        state = store.update("case-1", SessionFacts(escalated=True))

        self.assertTrue(state.escalated)

    def test_no_light_report_is_a_distinct_sentinel_from_a_known_led_colour(self) -> None:
        service = SessionStateService()

        no_light = service.handle_user_turn("case-1", "My N1 shows no light at all.")
        self.assertEqual(no_light.led_color, "none")

        known_colour = service.handle_user_turn(
            "case-2", "My N1 has a solid blue LED."
        )
        self.assertEqual(known_colour.led_color, "blue")
        self.assertNotEqual(known_colour.led_color, "none")

    def test_archived_firmware_request_is_recognized_as_a_distinct_fact(self) -> None:
        service = SessionStateService()

        archived = service.handle_user_turn(
            "case-1", "I'm asking about the archived firmware notes."
        )
        self.assertTrue(archived.requests_archived_firmware)

        current = service.handle_user_turn("case-2", "My N1 is on firmware v1.2.3.")
        self.assertFalse(current.requests_archived_firmware)

    def test_apply_facts_merges_through_the_same_update_path_as_handle_user_turn(
        self,
    ) -> None:
        service = SessionStateService()
        service.handle_user_turn("case-1", "My N1 has a flashing amber LED.")

        updated = service.apply_facts(
            "case-1",
            SessionFacts(pending_confirmation=ConfirmationStatus.FACTORY_RESET_REQUESTED),
        )

        self.assertIs(
            updated.pending_confirmation, ConfirmationStatus.FACTORY_RESET_REQUESTED
        )
        self.assertEqual(updated.device_model, "N1")

    def test_chat_service_updates_state_before_agent_reply(self) -> None:
        state_service = SessionStateService()
        service = ChatService(
            agent=StateAwareAgent(state_service),
            session_state_service=state_service,
        )

        response = service.handle("case-1", "My N1 has a flashing white LED.")

        self.assertEqual(response.action, "ask")
        state = state_service.get_or_create("case-1")
        self.assertEqual(state.device_model, "N1")
        self.assertEqual(state.led_motion, "flashing")
        self.assertEqual(state.led_color, "white")


if __name__ == "__main__":
    unittest.main()

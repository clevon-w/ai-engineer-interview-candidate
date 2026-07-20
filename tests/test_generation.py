"""Deterministic, offline tests for `orbitmesh.generation.ResponseGenerator`.

Retrieval and the LLM client are both spies/fakes here -- no live Qdrant
instance and no `FakeLLMClient` network dependency (AC-10).
"""

from __future__ import annotations

import unittest

from orbitmesh.chat import ChatService
from orbitmesh.generation import Citation, GeneratedResponse, ResponseGenerator
from orbitmesh.llm import FakeLLMClient, LLMMessage
from orbitmesh.policy import (
    NEXT_STEP_FACTORY_RESET,
    NEXT_STEP_LIGHTER_RECOVERY,
    PolicyDecision,
    RetrievalFilters,
)
from orbitmesh.retrieval import RetrievalRequest, RetrievalResult
from orbitmesh.session_state import SessionStateService


def _decision(**overrides: object) -> PolicyDecision:
    filters = overrides.pop(
        "retrieval_filters",
        RetrievalFilters(query="general troubleshooting"),
    )
    fields: dict[str, object] = {
        "action": "instruct",
        "next_question": None,
        "next_step": NEXT_STEP_LIGHTER_RECOVERY,
        "needs_confirmation": False,
        "should_escalate": False,
        "retrieval_filters": filters,
    }
    fields.update(overrides)
    return PolicyDecision(**fields)  # type: ignore[arg-type]


def _result(**overrides: object) -> RetrievalResult:
    fields: dict[str, object] = {
        "chunk_id": "chunk-1",
        "source_id": "reset-recovery-guide",
        "title": "Reset & Recovery Guide",
        "locator": "Reset & Recovery Guide > Lighter recovery steps",
        "heading_path": ("Reset & Recovery Guide", "Lighter recovery steps"),
        "text": "Unplug the node for ten seconds, then plug it back in.",
        "score": 0.9,
        "vector_score": 0.8,
        "version": "1.0",
        "effective_date": "2026-01-01",
        "product_line": "home",
        "models": ("N1",),
        "archived": False,
        "status": "current",
        "applicability": (),
    }
    fields.update(overrides)
    return RetrievalResult(**fields)  # type: ignore[arg-type]


class SpyRetriever:
    def __init__(self, results: tuple[RetrievalResult, ...] = ()) -> None:
        self.results = results
        self.calls: list[RetrievalRequest] = []

    def retrieve(self, request: RetrievalRequest) -> tuple[RetrievalResult, ...]:
        self.calls.append(request)
        return self.results


class SpyLLMClient:
    def __init__(self, reply: str = "Phrased troubleshooting step.") -> None:
        self.reply = reply
        self.calls: list[list[LLMMessage]] = []

    def complete(self, messages: list[LLMMessage]) -> str:
        self.calls.append(messages)
        return self.reply


class NonInstructActionTests(unittest.TestCase):
    # AC-4
    def test_non_instruct_actions_never_call_retriever_or_llm(self) -> None:
        for action, next_question in (
            ("ask", "Which model do you have?"),
            ("resolved", None),
            ("escalate", None),
        ):
            with self.subTest(action=action):
                retriever = SpyRetriever(results=(_result(),))
                llm_client = SpyLLMClient()
                generator = ResponseGenerator(retriever, llm_client)
                decision = _decision(action=action, next_question=next_question, next_step=None)

                generated = generator.generate(decision)

                self.assertEqual(len(retriever.calls), 0)
                self.assertEqual(len(llm_client.calls), 0)
                self.assertEqual(generated.citations, [])
                self.assertEqual(generated.action, action)
                self.assertTrue(generated.text.strip())

    def test_ask_action_carries_the_policy_next_question_through_unchanged(self) -> None:
        retriever = SpyRetriever()
        llm_client = SpyLLMClient()
        generator = ResponseGenerator(retriever, llm_client)
        decision = _decision(
            action="ask", next_question="Which OrbitMesh model do you have?", next_step=None
        )

        generated = generator.generate(decision)

        self.assertEqual(generated.text, "Which OrbitMesh model do you have?")


class InstructWithEvidenceTests(unittest.TestCase):
    # AC-5
    def test_citations_are_built_only_from_the_retrievers_actual_top_result(self) -> None:
        top = _result(source_id="reset-recovery-guide", locator="Section A")
        second = _result(chunk_id="chunk-2", source_id="firmware-release-notes", locator="Section B")
        retriever = SpyRetriever(results=(top, second))
        llm_client = SpyLLMClient()
        generator = ResponseGenerator(retriever, llm_client)
        decision = _decision()

        generated = generator.generate(decision)

        self.assertEqual(generated.action, "instruct")
        self.assertEqual(
            generated.citations, [Citation(source_id="reset-recovery-guide", locator="Section A")]
        )
        # Never a value absent from what the retriever actually returned.
        returned_pairs = {(result.source_id, result.locator) for result in (top, second)}
        for citation in generated.citations:
            self.assertIn((citation.source_id, citation.locator), returned_pairs)

    def test_llm_client_is_called_exactly_once_with_the_top_evidence(self) -> None:
        top = _result(text="Press and hold the reset button for ten seconds.")
        retriever = SpyRetriever(results=(top,))
        llm_client = SpyLLMClient(reply="Press and hold the reset button.")
        generator = ResponseGenerator(retriever, llm_client)
        decision = _decision()

        generated = generator.generate(decision)

        self.assertEqual(len(llm_client.calls), 1)
        messages = llm_client.calls[0]
        self.assertEqual(messages[0].role, "system")
        self.assertEqual(messages[-1].role, "user")
        self.assertIn("Press and hold the reset button", messages[-1].content)
        self.assertEqual(generated.text, "Press and hold the reset button.")

    def test_offline_fake_llm_client_produces_a_full_instruct_response(self) -> None:
        top = _result(text="Unplug the node for ten seconds, then plug it back in.")
        retriever = SpyRetriever(results=(top,))
        generator = ResponseGenerator(retriever, FakeLLMClient())
        decision = _decision()

        generated = generator.generate(decision)

        self.assertEqual(generated.action, "instruct")
        self.assertEqual(len(generated.citations), 1)
        self.assertTrue(generated.text.strip())


class InstructWithoutEvidenceTests(unittest.TestCase):
    # AC-6
    def test_empty_retrieval_falls_back_to_escalate_with_no_citations(self) -> None:
        retriever = SpyRetriever(results=())
        llm_client = SpyLLMClient()
        generator = ResponseGenerator(retriever, llm_client)
        decision = _decision(next_step=NEXT_STEP_FACTORY_RESET)

        generated = generator.generate(decision)

        self.assertEqual(generated.action, "escalate")
        self.assertEqual(generated.citations, [])
        self.assertTrue(generated.text.strip())
        # No evidence means no LLM phrasing call either.
        self.assertEqual(len(llm_client.calls), 0)


class RetrievalRequestFieldMappingTests(unittest.TestCase):
    # AC-7
    def test_retrieval_request_mirrors_policy_decision_filters_field_by_field(self) -> None:
        filters = RetrievalFilters(
            query="amber LED flashing",
            product_line="home",
            model="N1",
            firmware_version="2.3.1",
            backhaul="wireless",
            led_color="amber",
            led_motion="flashing",
            include_archived=True,
        )
        retriever = SpyRetriever(results=(_result(),))
        generator = ResponseGenerator(retriever, SpyLLMClient())
        decision = _decision(retrieval_filters=filters)

        generator.generate(decision)

        self.assertEqual(len(retriever.calls), 1)
        request = retriever.calls[0]
        self.assertEqual(request.query, filters.query)
        self.assertEqual(request.product_line, filters.product_line)
        self.assertEqual(request.model, filters.model)
        self.assertEqual(request.firmware_version, filters.firmware_version)
        self.assertEqual(request.backhaul, filters.backhaul)
        self.assertEqual(request.led_color, filters.led_color)
        self.assertEqual(request.led_motion, filters.led_motion)
        self.assertEqual(request.include_archived, filters.include_archived)


class ChatServiceGenerationIntegrationTests(unittest.TestCase):
    # AC-8
    def test_full_chat_service_call_reaching_instruct_returns_real_citations_offline(
        self,
    ) -> None:
        retriever = SpyRetriever(
            results=(
                _result(
                    source_id="reset-recovery-guide",
                    locator="Reset & Recovery Guide > Lighter recovery steps",
                    text="Unplug the node for ten seconds, then plug it back in.",
                ),
            )
        )
        generator = ResponseGenerator(retriever, FakeLLMClient())
        service = ChatService(
            session_state_service=SessionStateService(), response_generator=generator
        )

        response = service.handle("instruct-case", "My N1 keeps dropping over Wi-Fi.")

        self.assertEqual(response.action, "instruct")
        self.assertTrue(response.response.strip())
        self.assertEqual(
            response.citations,
            [{"source_id": "reset-recovery-guide", "locator": "Reset & Recovery Guide > Lighter recovery steps"}],
        )
        self.assertEqual(len(retriever.calls), 1)


if __name__ == "__main__":
    unittest.main()

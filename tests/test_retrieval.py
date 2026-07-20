"""Deterministic, service-free tests for context-aware corpus retrieval."""

from __future__ import annotations

import math
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Callable

from orbitmesh.ingestion.embedding import embed_text
from orbitmesh.ingestion.models import IngestionError
from orbitmesh.ingestion.pipeline import prepare_corpus
from orbitmesh.ingestion.store import QdrantSearchResult, QdrantStore
from orbitmesh.retrieval import (
    RetrievalError,
    RetrievalRequest,
    RetrievalResult,
    Retriever,
)
from orbitmesh.retrieval.inspect import render_results


ROOT = Path(__file__).resolve().parents[1]


def payload(
    chunk_id: str,
    *,
    text: str = "Indexed neutral evidence.",
    source_id: str = "source",
    locator: str = "Guide > Section",
    product_line: str = "both",
    models: tuple[str, ...] = (),
    archived: bool = False,
    status: str = "current",
) -> QdrantSearchResult:
    return QdrantSearchResult(
        point_id=chunk_id,
        score=0.4,
        payload={
            "text": text,
            "source_id": source_id,
            "title": "Indexed Guide",
            "version": "1.0",
            "effective_date": "2026-01-01",
            "source_path": "guide.md",
            "product_line": product_line,
            "models": list(models),
            "archived": archived,
            "status": status,
            "heading_path": ["Guide", "Section"],
            "locator": locator,
            "chunk_order": 0,
            "content_digest": "a" * 64,
            "embedding_model": "orbitmesh-hashing-v1",
        },
    )


class FakeStore:
    def __init__(self, matches: tuple[QdrantSearchResult, ...]) -> None:
        self.matches = matches
        self.calls: list[tuple[tuple[float, ...], int]] = []

    def search(
        self, vector: tuple[float, ...], limit: int
    ) -> tuple[QdrantSearchResult, ...]:
        self.calls.append((vector, limit))
        return self.matches[:limit]


class CorpusStore:
    """In-memory cosine search over actual prepared payloads and vectors."""

    def __init__(self) -> None:
        prepared = prepare_corpus(ROOT / "corpus" / "manifest.json")
        self.points = tuple(
            point
            for source_id in sorted(prepared.points_by_source)
            for point in prepared.points_by_source[source_id]
        )

    def search(
        self, vector: tuple[float, ...], limit: int
    ) -> tuple[QdrantSearchResult, ...]:
        matches = [
            QdrantSearchResult(
                point_id=point.point_id,
                score=sum(left * right for left, right in zip(vector, point.vector)),
                payload=point.payload,
            )
            for point in self.points
        ]
        matches.sort(key=lambda match: (-match.score, match.point_id))
        return tuple(matches[:limit])


class RequestAndEnrichmentTests(unittest.TestCase):
    def test_01_request_normalization_is_deterministic(self) -> None:
        request = RetrievalRequest(
            query="  Node   trouble  ",
            product_line=" HOME ",
            model=" n1 ",
            firmware_version=" 3.4.2 ",
            backhaul=" ETHERNET ",
            led_color=" Amber ",
            led_motion=" FLASHING ",
        )
        self.assertEqual(request.query, "Node trouble")
        self.assertEqual(request.product_line, "home")
        self.assertEqual(request.model, "n1")
        self.assertEqual(request.firmware_version, "3.4.2")
        self.assertEqual(request.backhaul, "ethernet")
        self.assertEqual((request.led_color, request.led_motion), ("amber", "flashing"))

    def test_02_empty_query_and_unsupported_enums_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "query"):
            RetrievalRequest(query="   ")
        for field, value in (
            ("product_line", "consumer"),
            ("backhaul", "coax"),
        ):
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, field):
                    RetrievalRequest(query="help", **{field: value})

    def test_03_boolean_and_out_of_range_limits_are_rejected(self) -> None:
        for value in (True, 0, 11):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "limit"):
                    RetrievalRequest(query="help", limit=value)  # type: ignore[arg-type]

    def test_04_query_is_context_enriched_and_embedded_exactly_once(self) -> None:
        embedded: list[str] = []

        def spy(text: str) -> tuple[float, ...]:
            embedded.append(text)
            return embed_text(text)

        store = FakeStore((payload("one"),))
        request = RetrievalRequest(
            query="connection problem",
            model="N1",
            backhaul="ethernet",
            led_color="amber",
            led_motion="flashing",
            limit=2,
        )
        Retriever(store, embedder=spy).retrieve(request)
        self.assertEqual(len(embedded), 1)
        for expected in ("connection problem", "model: N1", "backhaul: ethernet", "LED: flashing amber"):
            self.assertIn(expected, embedded[0])
        self.assertEqual(len(store.calls), 1)
        self.assertGreaterEqual(store.calls[0][1], 20)
        self.assertGreaterEqual(store.calls[0][1], request.limit * 4)


class QdrantSearchTests(unittest.TestCase):
    @staticmethod
    def collection(points_count: int = 1) -> dict[str, object]:
        return {
            "result": {
                "points_count": points_count,
                "config": {
                    "params": {"vectors": {"size": 384, "distance": "Cosine"}}
                },
            }
        }

    def test_05_search_is_read_only_and_requests_full_payload(self) -> None:
        calls: list[tuple[str, str, object]] = []

        def requester(method: str, path: str, body: object) -> object:
            calls.append((method, path, body))
            if method == "GET":
                return self.collection()
            return {
                "result": [
                    {"id": "point-1", "score": 0.75, "payload": payload("x").payload}
                ]
            }

        results = QdrantStore(requester=requester).search((0.0,) * 384, 23)
        self.assertEqual(results[0].point_id, "point-1")
        self.assertEqual(results[0].score, 0.75)
        self.assertEqual([call[0] for call in calls], ["GET", "POST"])
        self.assertEqual(calls[1][1], "/collections/orbitmesh_corpus/points/search")
        self.assertEqual(
            calls[1][2],
            {"vector": [0.0] * 384, "limit": 23, "with_payload": True, "with_vector": False},
        )

    def test_06_absent_and_empty_collections_fail_clearly(self) -> None:
        for response, message in ((None, "absent"), (self.collection(0), "empty")):
            with self.subTest(message=message):
                store = QdrantStore(requester=lambda *_: response)
                with self.assertRaisesRegex(IngestionError, message):
                    store.search((0.0,) * 384, 2)

    def test_07_invalid_search_requests_and_responses_fail_closed(self) -> None:
        store = QdrantStore(requester=lambda *_: self.collection())
        for vector, limit in (((0.0,) * 383, 2), ((math.nan,) + (0.0,) * 383, 2), ((0.0,) * 384, True)):
            with self.subTest(limit=limit):
                with self.assertRaises(IngestionError):
                    store.search(vector, limit)  # type: ignore[arg-type]

        responses = (
            {},
            {"result": "bad"},
            {"result": [{"id": "x", "score": "bad", "payload": {}}]},
            {"result": [{"id": "x", "score": 0.1, "payload": "bad"}]},
        )
        for response in responses:
            def requester(method: str, path: str, body: object, result: object = response) -> object:
                return self.collection() if method == "GET" else result

            with self.subTest(response=response):
                with self.assertRaisesRegex(IngestionError, "search response"):
                    QdrantStore(requester=requester).search((0.0,) * 384, 2)


class ResultAndRankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus_store = CorpusStore()
        cls.retriever = Retriever(cls.corpus_store)

    def test_08_payload_validation_results_are_complete_and_immutable(self) -> None:
        result = Retriever(FakeStore((payload("one"),))).retrieve(
            RetrievalRequest(query="neutral")
        )[0]
        self.assertIsInstance(result, RetrievalResult)
        self.assertEqual(result.chunk_id, "one")
        self.assertEqual(result.heading_path, ("Guide", "Section"))
        self.assertEqual(result.models, ())
        self.assertTrue(math.isfinite(result.score))
        with self.assertRaises(FrozenInstanceError):
            result.title = "changed"  # type: ignore[misc]

        invalid = payload("bad")
        invalid.payload["archived"] = "false"
        with self.assertRaisesRegex(RetrievalError, "archived"):
            Retriever(FakeStore((invalid,))).retrieve(RetrievalRequest(query="neutral"))

    def test_09_limit_and_tie_order_are_stable(self) -> None:
        matches = (
            payload("z", source_id="same", locator="Same"),
            payload("a", source_id="same", locator="Same"),
            payload("m", source_id="later", locator="Same"),
        )
        results = Retriever(FakeStore(matches)).retrieve(
            RetrievalRequest(query="neutral", limit=2)
        )
        self.assertEqual([result.chunk_id for result in results], ["m", "a"])

    def test_10_model_and_product_context_prefer_exact_and_exclude_conflicts(self) -> None:
        matches = (
            payload("neutral", product_line="both"),
            payload("exact", product_line="home", models=("N1",)),
            payload("pro", product_line="pro", models=("N5 Pro",)),
        )
        results = Retriever(FakeStore(matches)).retrieve(
            RetrievalRequest(query="node", model="N1")
        )
        self.assertEqual([item.chunk_id for item in results], ["exact", "neutral"])
        with self.assertRaisesRegex(RetrievalError, "contradictory"):
            Retriever(FakeStore(matches)).retrieve(
                RetrievalRequest(query="node", product_line="pro", model="N1")
            )

    def test_11_backhaul_context_selects_matching_locator(self) -> None:
        ethernet = self.retriever.retrieve(
            RetrievalRequest(query="N1 connection problem", model="N1", backhaul="ethernet")
        )
        wireless = self.retriever.retrieve(
            RetrievalRequest(query="N1 connection problem", model="N1", backhaul="wireless", limit=10)
        )
        self.assertIn("Ethernet-connected N1", ethernet[0].locator)
        self.assertIn("Wireless N1", wireless[0].locator)
        self.assertFalse(any("Wireless N1" in result.locator for result in ethernet))
        self.assertFalse(any("Ethernet-connected N1" in result.locator for result in wireless))
        # Regression: the Quick Start "Wired backhaul" section is a wired
        # setup procedure whose body prose incidentally says "pair the N1
        # wirelessly before connecting Ethernet" and "wired and wireless
        # nodes may coexist" -- naive substring matching on those words
        # previously let it outrank the genuine Wireless N1 troubleshooting
        # evidence for a wireless-backhaul query.
        self.assertFalse(any("Wired backhaul" in result.locator for result in wireless))

    def test_12_archive_context_prefers_current_or_explicit_archive(self) -> None:
        current = self.retriever.retrieve(RetrievalRequest(query="current firmware guidance"))
        archived = self.retriever.retrieve(
            RetrievalRequest(query="firmware 3.3.4 archived guidance", include_archived=True)
        )
        self.assertEqual(current[0].source_id, "firmware-release-notes")
        self.assertEqual(archived[0].source_id, "firmware-archive")
        self.assertTrue(archived[0].archived)
        self.assertEqual(archived[0].status, "archived")

    def test_13_firmware_version_prefers_matching_and_excludes_other_only_sections(self) -> None:
        results = self.retriever.retrieve(
            RetrievalRequest(query="firmware behavior", model="N1", firmware_version="3.4.2")
        )
        self.assertIn("Version 3.4.2", results[0].locator)
        self.assertFalse(any("Version 3.4.1" in result.locator for result in results))

    def test_14_n1_flashing_amber_returns_home_weak_mesh_evidence(self) -> None:
        results = self.retriever.retrieve(
            RetrievalRequest(query="N1 flashing amber", model="N1", led_color="amber", led_motion="flashing")
        )
        self.assertEqual(results[0].product_line, "home")
        self.assertIn("N1", results[0].models)
        self.assertIn("weak", results[0].text.casefold())
        self.assertFalse(any(result.product_line == "pro" for result in results))

    def test_15_n5_pro_flashing_amber_returns_pro_led_evidence(self) -> None:
        results = self.retriever.retrieve(
            RetrievalRequest(query="N5 Pro flashing amber", model="N5 Pro", led_color="amber", led_motion="flashing")
        )
        self.assertEqual(results[0].source_id, "pro-led-reference")
        self.assertIn("N5 Pro node LEDs", results[0].locator)
        self.assertFalse(any(result.product_line == "home" for result in results))

    def test_16_unknown_model_led_context_preserves_distinct_product_candidates(self) -> None:
        results = self.retriever.retrieve(
            RetrievalRequest(query="unknown model flashing amber", led_color="amber", led_motion="flashing", limit=10)
        )
        lines = {result.product_line for result in results}
        self.assertIn("home", lines)
        self.assertIn("pro", lines)
        self.assertTrue(any("N1" in result.models for result in results))
        self.assertTrue(any("N5 Pro" in result.models for result in results))

    def test_17_factory_reset_returns_complete_indexed_warning_and_procedure(self) -> None:
        results = self.retriever.retrieve(
            RetrievalRequest(query="factory reset warning procedure confirmation", product_line="home", limit=10)
        )
        result = next(item for item in results if "Factory reset — erases configuration" in item.locator)
        lowered = result.text.casefold()
        for expected in ("erases", "15 seconds", "confirm"):
            self.assertIn(expected, lowered)

    def test_18_safety_intent_ranks_safety_policy_above_troubleshooting(self) -> None:
        # The whole document is titled "...Warranty, Safety, and Escalation
        # Policy", so every section's locator contains the substring
        # "Safety" via the shared title prefix. Assert the specific Safety
        # subsection (not e.g. "Limited warranty", whose body separately
        # mentions "liquid damage" as an exclusion) ranks first.
        for query in ("burning smell from router", "device overheating", "liquid damage"):
            with self.subTest(query=query):
                result = self.retriever.retrieve(RetrievalRequest(query=query))[0]
                self.assertEqual(result.source_id, "warranty-safety-policy")
                self.assertTrue(result.locator.endswith("> Safety"))
                self.assertNotIn("Limited warranty", result.locator)

    def test_19_live_result_sources_and_locators_are_indexed_values(self) -> None:
        indexed = {
            (point.payload["source_id"], point.payload["locator"])
            for point in self.corpus_store.points
        }
        results = self.retriever.retrieve(RetrievalRequest(query="node connection help"))
        self.assertTrue(results)
        self.assertTrue(all((result.source_id, result.locator) in indexed for result in results))

    def test_20_inspection_renders_required_fields_and_one_line_preview(self) -> None:
        result = Retriever(FakeStore((payload("one", models=("N1",)),))).retrieve(
            RetrievalRequest(query="neutral")
        )[0]
        rendered = render_results((result,))
        self.assertIn("1. score=", rendered)
        for expected in ("vector=", "source=source", "title=Indexed Guide", "locator=Guide > Section", "models=N1", "status=current"):
            self.assertIn(expected, rendered)
        self.assertEqual(len(rendered.splitlines()), 2)


if __name__ == "__main__":
    unittest.main()

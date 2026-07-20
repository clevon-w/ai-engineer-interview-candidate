"""Offline tests for manifest-to-vector ingestion."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from typing import Any

from orbitmesh.ingestion.chunking import chunk_source
from orbitmesh.ingestion.embedding import DIMENSIONS, MODEL_ID, embed_text
from orbitmesh.ingestion.manifest import load_manifest
from orbitmesh.ingestion.markdown import parse_markdown
from orbitmesh.ingestion.metadata import enrich_metadata
from orbitmesh.ingestion.models import IngestionError, StoreSyncResult
from orbitmesh.ingestion.pipeline import ingest_manifest, prepare_corpus
from orbitmesh.ingestion.store import QdrantStore


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_CORPUS = ROOT / "tests" / "fixtures" / "ingestion" / "corpus"


def copy_fixture() -> tuple[tempfile.TemporaryDirectory[str], Path]:
    temporary = tempfile.TemporaryDirectory()
    corpus_root = Path(temporary.name) / "corpus"
    shutil.copytree(FIXTURE_CORPUS, corpus_root)
    return temporary, corpus_root


def read_manifest(corpus_root: Path) -> dict[str, Any]:
    return json.loads((corpus_root / "manifest.json").read_text(encoding="utf-8"))


def write_manifest(corpus_root: Path, manifest: object) -> None:
    (corpus_root / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )


class RecordingStore:
    """Minimal in-memory implementation of the production synchronization seam."""

    collection_name = "recording"

    def __init__(self) -> None:
        self.points_by_source: dict[str, tuple[Any, ...]] = {}
        self.sync_calls = 0

    def sync(self, points_by_source: dict[str, tuple[Any, ...]]) -> StoreSyncResult:
        self.sync_calls += 1
        requested = set(points_by_source)
        removed = set(self.points_by_source) - requested
        for source_id in removed:
            del self.points_by_source[source_id]
        for source_id, points in points_by_source.items():
            self.points_by_source[source_id] = tuple(points)
        return StoreSyncResult(
            removed_sources=len(removed),
            final_points=sum(len(points) for points in self.points_by_source.values()),
        )


class ManifestTests(unittest.TestCase):
    def test_valid_manifest_returns_immutable_typed_sources(self) -> None:
        sources = load_manifest(FIXTURE_CORPUS)
        self.assertIsInstance(sources, tuple)
        self.assertEqual(len(sources), 5)
        self.assertEqual(sources[0].source_id, "home-guide")
        self.assertEqual(sources[0].path, "home.md")
        with self.assertRaises(AttributeError):
            sources[0].title = "changed"  # type: ignore[misc]

    def test_duplicate_ids_and_normalized_paths_fail(self) -> None:
        for mutation, expected in (
            (lambda docs: docs[1].update(id=docs[0]["id"]), "duplicate source id"),
            (lambda docs: docs[1].update(path="./home.md"), "duplicate source path"),
        ):
            with self.subTest(expected=expected):
                temporary, corpus_root = copy_fixture()
                with temporary:
                    manifest = read_manifest(corpus_root)
                    mutation(manifest["documents"])
                    write_manifest(corpus_root, manifest)
                    with self.assertRaisesRegex(IngestionError, expected):
                        load_manifest(corpus_root)

    def test_invalid_manifest_structures_and_fields_fail_closed(self) -> None:
        invalid_manifests: list[tuple[object, str]] = [
            ([], "top level"),
            ({}, "documents"),
            ({"documents": []}, "documents"),
            ({"documents": ["bad"]}, "document 1"),
        ]
        base = json.loads((FIXTURE_CORPUS / "manifest.json").read_text())
        for field in ("id", "title", "path", "format", "version", "effective_date"):
            changed = json.loads(json.dumps(base))
            changed["documents"][0][field] = ""
            invalid_manifests.append((changed, field))
        wrong_type = json.loads(json.dumps(base))
        wrong_type["documents"][0]["version"] = 1
        invalid_manifests.append((wrong_type, "version"))
        bad_format = json.loads(json.dumps(base))
        bad_format["documents"][0]["format"] = "html"
        invalid_manifests.append((bad_format, "format"))
        bad_date = json.loads(json.dumps(base))
        bad_date["documents"][0]["effective_date"] = "not-a-date"
        invalid_manifests.append((bad_date, "effective_date"))

        for manifest, expected in invalid_manifests:
            with self.subTest(expected=expected):
                temporary, corpus_root = copy_fixture()
                with temporary:
                    write_manifest(corpus_root, manifest)
                    with self.assertRaisesRegex(IngestionError, expected):
                        load_manifest(corpus_root)

        temporary, corpus_root = copy_fixture()
        with temporary:
            (corpus_root / "manifest.json").write_text("{bad json", encoding="utf-8")
            with self.assertRaisesRegex(IngestionError, "invalid JSON"):
                load_manifest(corpus_root)

    def test_missing_absolute_traversal_and_symlink_escape_fail(self) -> None:
        for path, expected in (
            ("missing.md", "does not exist"),
            (str((FIXTURE_CORPUS / "home.md").resolve()), "relative"),
            ("../outside.md", "traversal"),
        ):
            with self.subTest(path=path):
                temporary, corpus_root = copy_fixture()
                with temporary:
                    manifest = read_manifest(corpus_root)
                    manifest["documents"][0]["path"] = path
                    write_manifest(corpus_root, manifest)
                    with self.assertRaisesRegex(IngestionError, expected):
                        load_manifest(corpus_root)

        temporary, corpus_root = copy_fixture()
        with temporary:
            outside = Path(temporary.name) / "outside.md"
            outside.write_text("outside", encoding="utf-8")
            link = corpus_root / "escape.md"
            try:
                link.symlink_to(outside)
            except OSError as error:
                self.skipTest(f"symlinks unavailable: {error}")
            manifest = read_manifest(corpus_root)
            manifest["documents"][0]["path"] = "escape.md"
            write_manifest(corpus_root, manifest)
            with self.assertRaisesRegex(IngestionError, "escapes corpus root"):
                load_manifest(corpus_root)


class ParsingAndChunkingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = load_manifest(FIXTURE_CORPUS)[0]
        self.text = (FIXTURE_CORPUS / self.source.path).read_text(encoding="utf-8")
        self.sections = parse_markdown(self.text, self.source.title)
        self.metadata = enrich_metadata(self.source, self.text)

    def test_heading_hierarchy_fences_and_markdown_blocks_are_preserved(self) -> None:
        paths = [section.heading_path for section in self.sections]
        self.assertIn(("OrbitMesh Home Quick Start", "Install"), paths)
        self.assertIn(("OrbitMesh Home Quick Start", "Reference"), paths)
        self.assertFalse(any("fenced line" in part for path in paths for part in path))
        body = "\n\n".join(
            block for section in self.sections for block in section.blocks
        )
        for expected in (
            "1. Complete the first step.",
            "- Follow the associated instruction.",
            "> **Warning:**",
            "| State | Meaning |",
            "```text\n# This fenced line is not a heading\n```",
        ):
            self.assertIn(expected, body)

    def test_longer_fence_is_not_closed_by_a_shorter_marker(self) -> None:
        text = "# Doc\n````\n```\n# still code\n`````"
        sections = parse_markdown(text, "Root")
        self.assertEqual(
            [section.heading_path for section in sections], [("Doc",)]
        )
        self.assertIn(
            "````\n```\n# still code\n`````",
            "\n\n".join(block for section in sections for block in section.blocks),
        )

    def test_chunks_are_nonempty_contextual_deterministic_and_stable(self) -> None:
        first = chunk_source(self.source, self.metadata, self.sections)
        second = chunk_source(self.source, self.metadata, self.sections)
        self.assertEqual(first, second)
        self.assertTrue(first)
        for order, chunk in enumerate(first):
            self.assertEqual(chunk.order, order)
            self.assertTrue(chunk.text.strip())
            self.assertTrue(chunk.heading_path)
            self.assertTrue(chunk.locator)
            uuid.UUID(chunk.point_id)
            self.assertEqual(len(chunk.digest), 64)

        changed_text = self.text + "\n\nA changed trailing sentence.\n"
        changed = chunk_source(
            self.source,
            enrich_metadata(self.source, changed_text),
            parse_markdown(changed_text, self.source.title),
        )
        self.assertNotEqual(
            [chunk.point_id for chunk in first],
            [chunk.point_id for chunk in changed],
        )

    def test_warning_instruction_and_oversized_table_remain_whole(self) -> None:
        filler = "Filler sentence. " * 110
        warning_text = (
            "# Grouping\n\n"
            + filler
            + "\n\n> **Warning:** Keep this with the next instruction.\n\n"
            + "1. Perform the associated instruction.\n2. Verify it.\n"
        )
        warning_chunks = chunk_source(
            self.source,
            self.metadata,
            parse_markdown(warning_text, self.source.title),
        )
        warning_chunk = next(chunk for chunk in warning_chunks if "Warning" in chunk.text)
        self.assertIn("Perform the associated instruction", warning_chunk.text)

        rows = "\n".join(f"| row-{index} | value-{index} |" for index in range(120))
        table = f"| Name | Value |\n|---|---|\n{rows}"
        table_text = f"# Tables\n\n{table}\n"
        table_chunks = chunk_source(
            self.source,
            self.metadata,
            parse_markdown(table_text, self.source.title),
        )
        containing = [chunk for chunk in table_chunks if "| Name | Value |" in chunk.text]
        self.assertEqual(len(containing), 1)
        self.assertIn("| row-119 | value-119 |", containing[0].text)

    def test_pipe_less_markdown_table_remains_one_intact_chunk(self) -> None:
        rows = "\n".join(f"row-{index} | value-{index}" for index in range(120))
        table = f"Name | Value\n---|---\n{rows}"
        chunks = chunk_source(
            self.source,
            self.metadata,
            parse_markdown(f"# Pipe-less table\n\n{table}\n", self.source.title),
        )
        containing = [chunk for chunk in chunks if "Name | Value" in chunk.text]
        self.assertEqual(len(containing), 1)
        self.assertIn(table, containing[0].text)

    def test_trailing_warning_stays_with_preceding_instruction(self) -> None:
        instruction = "Perform the associated instruction. " + "Detail sentence. " * 82
        warning = "> **Warning:** Do not continue until that instruction is complete."
        text = (
            f"# Trailing warning\n\n{instruction}\n\n{warning}\n\n"
            "This is an unrelated later block."
        )
        chunks = chunk_source(
            self.source,
            self.metadata,
            parse_markdown(text, self.source.title),
        )
        warning_chunk = next(chunk for chunk in chunks if "Warning" in chunk.text)
        self.assertIn("Perform the associated instruction", warning_chunk.text)

    def test_unmarked_forward_warning_stays_with_following_instruction(self) -> None:
        unrelated = "Unrelated background sentence. " * 55
        warning = "> **Warning:** Hot surface."
        instruction = "Disconnect power immediately and contact support."
        text = (
            f"# Forward warning\n\n{unrelated}\n\n{warning}\n\n{instruction}"
        )
        chunks = chunk_source(
            self.source,
            self.metadata,
            parse_markdown(text, self.source.title),
        )
        warning_chunk = next(chunk for chunk in chunks if "Warning" in chunk.text)
        self.assertIn(instruction, warning_chunk.text)

    def test_runtime_metadata_classifies_fixture_scopes_and_status(self) -> None:
        sources = {source.source_id: source for source in load_manifest(FIXTURE_CORPUS)}
        expected = {
            "home-guide": ("home", ("N1", "R1"), False, "current"),
            "pro-guide": ("pro", ("N5 Pro", "R5 Pro"), False, "current"),
            "policy": (
                "both",
                ("N1", "N5 Pro", "R1", "R5 Pro"),
                False,
                "current",
            ),
            "release-archive": ("home", ("N1", "R1"), True, "archived"),
            "release-current": ("home", ("N1", "R1"), False, "current"),
        }
        for source_id, values in expected.items():
            with self.subTest(source_id=source_id):
                source = sources[source_id]
                text = (FIXTURE_CORPUS / source.path).read_text(encoding="utf-8")
                metadata = enrich_metadata(source, text)
                self.assertEqual(
                    (
                        metadata.product_line,
                        metadata.models,
                        metadata.archived,
                        metadata.status,
                    ),
                    values,
                )

    def test_current_corpus_scope_examples_and_complete_chunking(self) -> None:
        corpus_root = ROOT / "corpus"
        sources = {
            source.source_id: source for source in load_manifest(corpus_root)
        }
        expected = {
            "quick-start-guide": ("home", ("N1", "R1"), "current"),
            "pro-quick-start-guide": ("pro", ("N5 Pro", "R5 Pro"), "current"),
            "warranty-safety-policy": ("both", ("N1", "R1"), "current"),
            "firmware-archive": ("home", ("N1", "R1"), "archived"),
            "firmware-release-notes": ("home", ("N1", "R1"), "current"),
        }
        for source_id, values in expected.items():
            source = sources[source_id]
            text = (corpus_root / source.path).read_text(encoding="utf-8")
            metadata = enrich_metadata(source, text)
            self.assertEqual(
                (metadata.product_line, metadata.models, metadata.status), values
            )

        prepared = prepare_corpus(corpus_root / "manifest.json")
        self.assertEqual(prepared.document_count, 11)
        self.assertGreater(prepared.chunk_count, 0)
        self.assertTrue(all(prepared.points_by_source.values()))

    def test_embeddings_are_deterministic_finite_normalized_and_nonzero(self) -> None:
        vector = embed_text("Stable lexical embedding text")
        self.assertEqual(vector, embed_text("Stable lexical embedding text"))
        self.assertEqual(len(vector), DIMENSIONS)
        self.assertEqual(DIMENSIONS, 384)
        self.assertTrue(all(math.isfinite(value) for value in vector))
        self.assertAlmostEqual(math.sqrt(sum(value * value for value in vector)), 1.0)
        self.assertTrue(any(value != 0.0 for value in vector))
        self.assertEqual(MODEL_ID, "orbitmesh-hashing-v1")


class PipelineAndStoreTests(unittest.TestCase):
    def test_repeat_update_remove_and_preprocessing_failure_semantics(self) -> None:
        temporary, corpus_root = copy_fixture()
        with temporary:
            manifest_path = corpus_root / "manifest.json"
            store = RecordingStore()
            first = ingest_manifest(manifest_path, store)
            first_ids = {
                source_id: tuple(point.point_id for point in points)
                for source_id, points in store.points_by_source.items()
            }
            second = ingest_manifest(manifest_path, store)
            second_ids = {
                source_id: tuple(point.point_id for point in points)
                for source_id, points in store.points_by_source.items()
            }
            self.assertEqual(first.document_count, 5)
            self.assertGreater(first.chunk_count, 0)
            self.assertEqual(first.final_points, first.chunk_count)
            self.assertEqual(second.final_points, first.final_points)
            self.assertEqual(first_ids, second_ids)

            home = corpus_root / "home.md"
            home.write_text(home.read_text() + "\nUpdated content.\n", encoding="utf-8")
            updated = ingest_manifest(manifest_path, store)
            updated_ids = tuple(
                point.point_id for point in store.points_by_source["home-guide"]
            )
            self.assertNotEqual(updated_ids, first_ids["home-guide"])
            self.assertEqual(updated.final_points, first.final_points)

            manifest = read_manifest(corpus_root)
            manifest["documents"] = manifest["documents"][:-1]
            write_manifest(corpus_root, manifest)
            removed = ingest_manifest(manifest_path, store)
            self.assertEqual(removed.removed_sources, 1)
            self.assertNotIn("release-current", store.points_by_source)

            calls_before_failure = store.sync_calls
            manifest["documents"][0]["path"] = "missing.md"
            write_manifest(corpus_root, manifest)
            with self.assertRaises(IngestionError):
                ingest_manifest(manifest_path, store)
            self.assertEqual(store.sync_calls, calls_before_failure)

    def test_prepared_points_have_vectors_text_and_complete_payload(self) -> None:
        prepared = prepare_corpus(FIXTURE_CORPUS / "manifest.json")
        self.assertEqual(prepared.document_count, 5)
        self.assertEqual(prepared.chunk_count, sum(map(len, prepared.points_by_source.values())))
        for points in prepared.points_by_source.values():
            for point in points:
                uuid.UUID(point.point_id)
                self.assertEqual(len(point.vector), 384)
                for field in (
                    "text",
                    "source_id",
                    "title",
                    "version",
                    "effective_date",
                    "source_path",
                    "product_line",
                    "models",
                    "archived",
                    "status",
                    "heading_path",
                    "locator",
                    "chunk_order",
                    "content_digest",
                    "embedding_model",
                ):
                    self.assertIn(field, point.payload)

    def test_qdrant_http_shapes_creation_validation_replace_and_delete(self) -> None:
        prepared = prepare_corpus(FIXTURE_CORPUS / "manifest.json")
        home_point = prepared.points_by_source["home-guide"][0]
        calls: list[tuple[str, str, object]] = []

        def requester(method: str, path: str, payload: object) -> object:
            calls.append((method, path, payload))
            if method == "GET":
                return {
                    "result": {
                        "config": {
                            "params": {
                                "vectors": {"size": 384, "distance": "Cosine"}
                            }
                        }
                    }
                }
            if path.endswith("/points/scroll"):
                return {
                    "result": {
                        "points": [
                            {"payload": {"source_id": "home-guide"}},
                            {"payload": {"source_id": "removed-source"}},
                        ],
                        "next_page_offset": None,
                    }
                }
            return {"result": {"status": "completed"}, "status": "ok"}

        store = QdrantStore(requester=requester)
        result = store.sync({"home-guide": (home_point,)})
        self.assertEqual(result.removed_sources, 1)
        self.assertEqual(result.final_points, 1)
        paths = [(method, path) for method, path, _ in calls]
        self.assertIn(("POST", "/collections/orbitmesh_corpus/points/scroll"), paths)
        self.assertIn(
            ("POST", "/collections/orbitmesh_corpus/points/delete?wait=true"), paths
        )
        self.assertIn(("PUT", "/collections/orbitmesh_corpus/points?wait=true"), paths)
        upsert = next(
            payload
            for method, path, payload in calls
            if method == "PUT" and path.endswith("/points?wait=true")
        )
        self.assertEqual(upsert["points"][0]["id"], home_point.point_id)  # type: ignore[index]

        creation_calls: list[tuple[str, str, object]] = []

        def creating_requester(method: str, path: str, payload: object) -> object:
            creation_calls.append((method, path, payload))
            if method == "GET":
                return None
            return {"result": True, "status": "ok"}

        QdrantStore(requester=creating_requester).ensure_collection()
        create_payload = creation_calls[-1][2]
        self.assertEqual(
            create_payload, {"vectors": {"size": 384, "distance": "Cosine"}}
        )

        def incompatible_requester(method: str, path: str, payload: object) -> object:
            del method, path, payload
            return {
                "result": {
                    "config": {
                        "params": {"vectors": {"size": 10, "distance": "Dot"}}
                    }
                }
            }

        with self.assertRaisesRegex(IngestionError, "incompatible"):
            QdrantStore(requester=incompatible_requester).ensure_collection()

    def test_installed_wheel_contains_ingestion_package(self) -> None:
        completed = subprocess.run(
            [str(ROOT / ".venv" / "bin" / "python"), "-c", "import orbitmesh.ingestion"],
            cwd=ROOT,
            env={key: value for key, value in os.environ.items() if key != "OPENROUTER_API_KEY"},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)


if __name__ == "__main__":
    unittest.main()

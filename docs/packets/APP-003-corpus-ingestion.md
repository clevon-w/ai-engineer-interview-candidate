---
id: APP-003
title: Complete Corpus Ingestion
status: ready
base_sha: 3cb4ee26af0d8269c90c771ca86dc65b320eff40
requirements:
  - R-01
  - R-08
  - R-09
  - R-10
  - R-17
  - R-18
  - R-21
allowed_paths:
  - Makefile
  - scripts/ingest.sh
  - src/orbitmesh/_build_backend.py
  - src/orbitmesh/ingestion/**
  - tests/test_ingestion.py
  - tests/fixtures/ingestion/**
verification:
  - command: make ingest
    expected_exit: 0
  - command: make ingest
    expected_exit: 0
  - command: make test
    expected_exit: 0
  - command: python3 scripts/check_contract.py
    expected_exit: 0
  - command: shasum -a 256 -c .claude/checksums/protected.sha256
    expected_exit: 0
---

# Outcome

Implement the complete Milestone 2 ingestion path without changing APP-001 or
APP-002 behavior:

```text
corpus manifest
  → validated source records
  → generic Markdown sections
  → section-aware retrieval chunks + metadata
  → deterministic local embeddings
  → persistent Qdrant collection
```

`make ingest` must start the repository's pinned Qdrant service, install the
current package, ingest every manifest document, and print a concise summary.
Repeated runs must be idempotent: no duplicate points, changed sources replace
their prior chunks, and sources removed from the manifest disappear from the
collection.

# Committed base and inspected architecture

The committed application base is
`3cb4ee26af0d8269c90c771ca86dc65b320eff40`. It contains merged APP-001 and
APP-002, 12 passing tests, and a 20/20 unchanged JSONL contract check.

The current application is dependency-free Python 3.9+, installed with the
in-tree PEP 517 backend. The backend currently packages only top-level
`orbitmesh/*.py`; update it narrowly so the new `orbitmesh/ingestion` package
is included. Do not migrate package managers or refactor chat/transport code.

ADR-003 specifies the supplied Qdrant service in `docker-compose.yml` as the
application vector database. Use its HTTP API with the standard library rather
than adding `qdrant-client`. Docker 27.4 and Compose 2.31 are installed. The
image is pinned to Qdrant v1.14.1. Tests remain offline and service-free; live
`make ingest` is the integration smoke.

# Requirement links

- `R-01`: fully ingest all manifest documents into persistent Qdrant points.
- `R-08`: deterministic IDs plus replace/delete synchronization make re-ingest
  idempotent and handle changed or removed documents.
- `R-09`: carry product line, models, and current/archive status so later
  retrieval can filter incompatible or historical guidance. Retrieval itself
  remains out of scope.
- `R-10`: source text and metadata are derived from manifest/document content
  at runtime; no product guidance or troubleshooting fact is hardcoded.
- `R-17`: add the required `make ingest` target without regressing setup, chat,
  or test. `make eval` remains a later packet.
- `R-18`: add stable repository-relative `scripts/ingest.sh` while preserving
  `scripts/chat.sh --jsonl`.
- `R-21`: keep the protected JSONL checker unchanged and passing.

# Context to load

Read `README.md`, `AGENTS.md`, `.claude/rules/application.md`, `docs/decisions.md`,
this packet, and the preloaded `implement-packet` skill. Load the `corpus-map`
skill before corpus reasoning. Read `corpus/manifest.json` and corpus Markdown
documents read-only. Do not read `.env*`, hidden/gold evaluations, or secrets.

# Implementation allowed paths

The implementation commit after this coordinator-authored packet may change
only:

- `Makefile`
- `scripts/ingest.sh`
- `src/orbitmesh/_build_backend.py`
- `src/orbitmesh/ingestion/**`
- `tests/test_ingestion.py`
- `tests/fixtures/ingestion/**`

The complete `base_sha...head_sha` review diff also contains the addition of
this packet. The implementer must not edit it. Do not modify `pyproject.toml`,
Docker/Qdrant configuration, README, existing chat modules/tests, or any other
path. No lint or type-check command is configured; do not invent one.

# Protected paths

Never modify:

- `corpus/**`
- `scripts/check_contract.py`
- `.claude/**`
- `.agents/**`
- `docs/harness/**`
- `evals/gold/**`
- `.env` or any `.env.*` file

Corpus updates used by tests belong under `tests/fixtures/ingestion/` and are
copied into disposable temporary directories before mutation.

# Required design

## 1. Manifest loader

Load a manifest path relative to a supplied corpus root and return immutable,
typed source records. Validate before any vector-store write:

- top level is an object with a non-empty `documents` list;
- every document is an object with non-empty string `id`, `title`, `path`,
  `format`, `version`, and ISO `effective_date`;
- only `format: markdown` is accepted in this milestone;
- source IDs and normalized document paths are unique;
- paths are relative, remain inside the corpus root after symlink resolution,
  identify regular `.md` files, and exist;
- malformed JSON, invalid field types/values, absolute paths, traversal,
  missing files, and symlink escapes produce concise source-specific errors.

Use a dedicated error type and do not partially return invalid manifests.

## 2. Generic Markdown parser

Parse a Markdown string into typed sections without OrbitMesh-specific rules.
Track the heading hierarchy (`#` through `######`) and preserve raw block
content. Headings inside fenced code blocks are not structural headings.
Preserve, rather than flatten away:

- paragraphs and emphasis;
- ordered and unordered lists/procedures;
- block quotes and warning/caution blocks;
- whole Markdown tables;
- fenced code blocks.

Document preamble belongs to the document/root section. Sections must expose a
non-empty heading path/locator and ordered block content. Empty heading-only
sections may be omitted from chunk output but hierarchy must remain correct.

## 3. Source metadata enrichment

Metadata enrichment is separate from the generic parser. Derive document scope
from the protected manifest plus document title/preamble/content at runtime;
do not put source-ID switches or product facts in the parser.

Every source/chunk must expose:

- `source_id`, `title`, `version`, `effective_date`, and source path;
- `product_line` with normalized value `home`, `pro`, or `both`;
- sorted unique `models` explicitly present in the document;
- `archived` boolean and `status` equal to `archived` or `current`.

Model/scope detection must be content-based and deterministic. For the current
corpus it must classify at least:

- quick-start guide as home with R1 and N1;
- Pro quick start as pro with R5 Pro and N5 Pro;
- warranty/safety policy as both (generic policy scope);
- firmware archive as archived, while current release notes remain current.

Do not infer archive status from a superseded subsection deep inside an
otherwise current document; use title/document preamble scope.

## 4. Section-aware chunking

Convert sections into deterministic non-empty chunks. Use a documented fixed
character budget in the approximate 1,200–1,800 character range. Split only at
Markdown block boundaries when possible. An oversized prose block may split at
sentence/line boundaries, but:

- a Markdown table remains whole even when it exceeds the soft budget;
- a contiguous ordered/unordered procedure remains whole when practical;
- a warning/caution statement stays with the instruction/block immediately
  associated with it;
- heading-only or whitespace chunks are never emitted.

Each chunk has:

- retrieval text containing title/heading context plus preserved body text;
- all document metadata above;
- `heading_path` as an ordered list;
- `locator` as a stable human-readable heading path;
- deterministic per-source order and content digest;
- deterministic Qdrant-compatible UUID point/chunk ID derived with
  `hashlib`/UUID namespace logic, never Python's randomized `hash()`.

Identical input produces byte-for-byte identical IDs, text, metadata, and
ordering. A changed source replaces its old IDs rather than accumulating them.

## 5. Local embeddings

Implement one dependency-free local embedder, not a backend framework. Use a
stable signed feature-hashing representation over normalized word unigrams and
bigrams, with a fixed **384-dimensional** vector and L2 normalization. Hash
features with `hashlib`, never `hash()`. Expose an embedding model identifier
such as `orbitmesh-hashing-v1` in point payload metadata.

The same text always produces the same finite 384 floats across processes.
Non-empty retrieval text must not produce an all-zero vector. This is an
offline lexical embedding baseline for Milestone 2; semantic model upgrades
and retrieval-quality measurement belong to Milestone 3/evaluation.

## 6. Persistent Qdrant storage

Implement a small standard-library HTTP client for the pinned Qdrant API:

- ensure the dedicated collection exists with unnamed vectors of size 384 and
  Cosine distance;
- if an existing collection has incompatible vector configuration, fail with
  a clear message rather than deleting it silently;
- scroll existing payloads to discover indexed `source_id` values;
- replace each current source by deleting its old filtered points with
  `wait=true`, then upserting its current deterministic points with
  `wait=true`;
- delete source IDs present in the collection but absent from the manifest;
- upsert UUID point IDs, vectors, retrieval text, and full chunk metadata;
- use bounded request timeouts and convert connection/HTTP/invalid-response
  failures into concise ingestion errors without leaking secrets.

Default to `http://127.0.0.1:6333` and collection `orbitmesh_corpus`; allow
override via `ORBITMESH_QDRANT_URL` and `ORBITMESH_QDRANT_COLLECTION`. Do not
read dotenv files or require authentication for this local service.

Unit tests use one minimal in-memory recording store that implements the same
sync seam; do not create multiple production vector-store backends.

## 7. Orchestration and entry point

The pipeline validates all sources, parses/chunks/embeds them deterministically,
then synchronizes the store. No store mutation occurs if manifest parsing,
document reading, parsing, chunking, or embedding fails.

`scripts/ingest.sh` must:

- resolve the repository from its own path;
- require the local virtual environment with a clear stderr error;
- run the installed ingestion module against repository `corpus/manifest.json`;
- propagate non-zero exit status and avoid printing secrets.

`make ingest` must depend on offline `setup`, run
`docker compose up -d --wait qdrant`, and then execute
`./scripts/ingest.sh`. Do not alter the existing Qdrant image/version/config.
The CLI prints document/chunk/removed-source/collection counts suitable for
comparing two live runs.

# Tests

Add focused deterministic tests covering at minimum:

1. valid manifest load;
2. duplicate IDs and duplicate normalized paths;
3. malformed/invalid manifest structure and fields;
4. missing file, absolute/traversal path, and symlink escape where supported;
5. generic heading hierarchy and fenced-heading handling;
6. preservation of lists, ordered procedures, tables, block quotes/warnings;
7. non-empty section-aware chunks and heading paths/locators;
8. warning + associated instruction grouping and unsplit tables;
9. complete metadata for home, Pro, both-policy, archived, and current sources;
10. deterministic chunk IDs/order and changed-content ID changes;
11. deterministic, finite, normalized 384-dimensional embeddings;
12. repeated ingestion does not duplicate chunks;
13. updated-document ingestion replaces old chunks;
14. removed-document ingestion deletes its stored chunks;
15. package installation contains/imports the ingestion subpackage;
16. all APP-001/APP-002 regression tests remain green.

Tests must use `tests/fixtures/ingestion/` plus temporary copies for modified
and removed document cases. They must not require Docker, Qdrant, network,
credentials, or paid APIs. A live Qdrant run is covered by `make ingest`.

# Non-goals

- No retrieval/query/search API, reranking, citation selection, or retrieval
  evaluation.
- No conversation state, troubleshooting policy, real assistant responses,
  OpenRouter, Claude/other LLM calls, prompts, or model downloads.
- No input/output guardrails, gold evals, CI workflow, `make eval`, or design
  note completion.
- No corpus edits, generated corpus copies in source, hardcoded troubleshooting
  facts, or source-specific Markdown parser branches.
- No alternate vector databases, production embedding-provider abstraction,
  Qdrant Python SDK, Docker config/version changes, collection migration, or
  destructive Docker-volume commands.
- No README rewrite, chat behavior changes, or application-wide refactor.

# Acceptance criteria

1. **AC-1 — Manifest validation.** Tests cover valid input and every required
   duplicate/structure/path/missing-file failure with clear errors.
2. **AC-2 — Markdown preservation.** Generic parser tests prove heading paths,
   list/procedure, table, warning/quote, and fenced-code preservation without
   OrbitMesh-specific parser logic.
3. **AC-3 — Chunk quality.** All fixture/corpus chunks are deterministic,
   non-empty, section-aware, and keep tested warnings/instructions and tables
   together.
4. **AC-4 — Metadata.** Every chunk carries every required field; current
   corpus checks cover home, Pro, both, archived, current, models, heading path,
   and locator.
5. **AC-5 — Deterministic IDs.** Identical input/order reproduces identical
   UUID IDs; changed source content changes the affected chunk IDs.
6. **AC-6 — Embeddings.** Every chunk receives a deterministic finite,
   normalized, nonzero 384-vector and the hashing-v1 model identifier.
7. **AC-7 — Persistent store.** Qdrant collection creation/config validation,
   filtered replacement, UUID upsert, source scrolling, and removed-source
   deletion use the pinned documented HTTP shapes and clear errors.
8. **AC-8 — Idempotent orchestration.** Offline store tests prove repeat,
   update, and delete semantics without partial writes after preprocessing
   failures.
9. **AC-9 — Installed entry point.** The built wheel includes the ingestion
   package; `scripts/ingest.sh` is executable/repository-relative; `make ingest`
   starts Qdrant and indexes all 11 manifest sources.
10. **AC-10 — Live idempotency.** Two consecutive `make ingest` runs exit `0`
    and report the same nonzero document/chunk/final point counts with no
    duplicate growth.
11. **AC-11 — Regression.** `make test` passes all ingestion and existing
    APP-001/APP-002 tests; `python3 scripts/check_contract.py` remains 20/20.
12. **AC-12 — Focused/offline-safe.** Implementation changes only allowed
    paths, unit tests need no service/key/network, and protected checksums pass.
13. **AC-13 — Exact approval/integration.** A fresh reviewer approves the full
    head SHA and main integrates that exact commit as second parent with a
    matching review record.
14. **AC-14 — Post-merge smoke.** On integrated main, the coordinator reruns
    `make ingest`, `make test`, and the unchanged contract checker successfully.

# Exact verification commands

Run from repository root in this exact order:

```bash
make ingest
make ingest
make test
python3 scripts/check_contract.py
shasum -a 256 -c .claude/checksums/protected.sha256
```

The two ingestion summaries must report all 11 documents and identical nonzero
chunk/final-point counts. All commands exit `0`. The second run must not grow
the collection. Tests and the checker must not require `OPENROUTER_API_KEY`.

# Expected implementation handoff

Return exactly:

1. Branch name and full implementation `head_sha`.
2. Files changed, each matched to the implementation allowlist, confirming the
   packet and protected files were not edited.
3. AC-1 through AC-14 as `PASS`, `FAIL`, or `PARTIAL`, with concrete evidence;
   AC-13/AC-14 may be `PENDING COORDINATOR` at handoff.
4. Every exact verification command with actual exit code and both live
   ingestion summaries/counts.
5. Module/interface summary: manifest, parser, metadata, chunker, embedder,
   Qdrant client/store seam, orchestrator, and entry point.
6. Assumptions, deviations, limitations, risks/debt, and open questions. Do
   not claim review or approval.

# Reviewer instructions

Receive only this packet path, full `base_sha`, and full implementation
`head_sha`. Start in a fresh isolated worktree detached at the exact head and
confirm a clean tracked tree.

1. Inspect the complete `base_sha...head_sha` history/diff. This coordinator
   packet addition is the only expected path outside the implementation
   allowlist; confirm implementation commits did not edit it. Reject every
   protected or other out-of-scope change.
2. Trace AC-1 through AC-14 to implementation/tests. AC-13/AC-14 are
   coordinator gates and should be judged ready rather than pre-claimed.
3. Rerun every exact verification command in order. Record actual exit codes
   and compare the two live ingestion document/chunk/final-point counts.
4. Confirm tests are offline through the in-memory store seam, while live
   `make ingest` actually writes the persistent Qdrant collection.
5. Inspect manifest fail-closed paths, generic parser boundaries, warning/table
   chunk grouping, metadata completeness, deterministic UUID/hash use, vector
   shape/normalization, and the Qdrant replace/delete/scroll/upsert requests.
6. Confirm no retrieval, product answer logic, dependency, key, paid API, model
   download, hidden/gold data, Docker config change, or protected change.
7. Confirm tracked state remains clean after verification. Return exactly
   `APPROVE <full-head-sha>` or `REQUEST_CHANGES` with numbered reproducible
   `file:line — finding, reproduction, expected, actual` entries. No
   conditional approval; any repair SHA receives a full new review.

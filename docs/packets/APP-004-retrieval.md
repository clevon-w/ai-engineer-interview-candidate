---
id: APP-004
title: Context-Aware Corpus Retrieval
status: ready
base_sha: 2f83530cabf0f1e8efae9b64d6d1d2f0d0ea19a3
requirements:
  - R-04
  - R-06
  - R-09
  - R-10
allowed_paths:
  - src/orbitmesh/ingestion/store.py
  - src/orbitmesh/retrieval/**
  - tests/test_retrieval.py
verification:
  - command: make test
    expected_exit: 0
  - command: python3 scripts/check_contract.py
    expected_exit: 0
  - command: shasum -a 256 -c .claude/checksums/protected.sha256
    expected_exit: 0
amendment:
  ref: ADR-005
  reason: >
    make ingest and the five live retrieval.inspect commands require a
    reachable Qdrant/Docker daemon, which this session's reviewer sandbox
    denies (socket permission error), unlike the environment that reviewed
    APP-003. Deferred out of this merge gate; tracked in the "Deferred
    verification" section below and required before final submission.
  amendment_2:
    ref: ADR-006
    reason: >
      Rebased onto main (59d016f) after a concurrent coordinator session
      merged P4 (conversation state) on top of this packet's original base
      (5b2ed01). File content is byte-identical to the APPROVE-reviewed
      commit cc96db6d91d236a3ec295d67f77191f0570c0858 for every path this
      packet touches; only base_sha changed.
  amendment_3:
    ref: ADR-007
    reason: >
      Rebased a second time onto main (2f83530) after the same concurrent
      session also merged P5 (troubleshooting policy) before the v2 rebase
      could be reviewed and merged. File content remains byte-identical to
      cc96db6d91d236a3ec295d67f77191f0570c0858 for every path this packet
      touches; only base_sha changed again. Re-reviewed at this head per
      review-packet's "every new head gets a fresh reviewer" rule.
---

# Outcome

Implement Milestone 3 as a small read-only retrieval layer over APP-003. A
typed request is embedded with `orbitmesh.ingestion.embedding.embed_text`, a
broader candidate set is read from the existing `orbitmesh_corpus` Qdrant
collection, and deterministic context-aware eligibility/ranking returns stable
source-grounded results. Do not replace or mutate the ingestion pipeline.

# Inspected base

Base `5b2ed01c58e5949720ca196db4bd34f5fa717d37` contains a dependency-free
Python 3.9+ package, 30 passing tests, 20/20 contract checks, 11 corpus sources,
57 deterministic Qdrant points, 384-dimensional normalized
`orbitmesh-hashing-v1` vectors, and payload fields:

`text`, `source_id`, `title`, `version`, `effective_date`, `source_path`,
`product_line`, `models`, `archived`, `status`, `heading_path`, `locator`,
`chunk_order`, `content_digest`, and `embedding_model`.

`QdrantStore` already owns collection validation and standard-library HTTP.
Extend that concrete client narrowly with read-only vector search; do not add a
second store, dependency, backend, or re-ingestion step. The build backend
already recursively packages `orbitmesh/**/*.py`.

# Requirement links

- `R-04`: query the persistent index and return relevant ranked evidence.
- `R-06`: every result carries the indexed `source_id` and `locator` needed by
  later citation validation.
- `R-09`: model/product, backhaul, firmware, LED, and archive context prevent
  incompatible guidance from becoming primary evidence.
- `R-10`: result facts/text come exclusively from indexed corpus payloads;
  ranking may classify context terms but must not hardcode support guidance.

# Allowed implementation

1. Add `src/orbitmesh/retrieval/` with:
   - immutable validated `RetrievalRequest` and `RetrievalResult` records;
   - a small search-store protocol/result record if useful;
   - a `Retriever.retrieve(request)` stable service API;
   - compact, documented eligibility and score adjustment helpers;
   - `inspect.py` for developer-facing read-only output.
2. Extend `QdrantStore` with a read-only cosine search operation that accepts a
   query vector and candidate limit and returns point ID, raw score, and full
   payload. Fail clearly on an absent/empty collection or invalid response.
3. Add `tests/test_retrieval.py`. Tests must be service-free, use synthetic
   indexed payloads or a fake search store, and use real `prepare_corpus()`
   output where source/locator validity matters.

# Public request interface

Expose this compact shape, adapting names only where Python 3.9 compatibility
requires it:

```python
results = Retriever(store).retrieve(
    RetrievalRequest(
        query="My N5 Pro is flashing amber",
        product_line="pro",       # optional: home | pro
        model="N5 Pro",           # optional
        firmware_version=None,     # optional
        backhaul="wireless",      # optional: wireless | ethernet
        led_color="amber",        # optional
        led_motion="flashing",    # optional
        include_archived=False,
        limit=5,
    )
)
```

Validation must reject an empty query, unsupported enums, booleans used as
numeric limits, and limits outside a small documented range. Normalize
user-supplied context deterministically without inventing a generic filter
language. If model implies an unambiguous product line and product line is
omitted, apply that context; reject explicitly contradictory context.

# Result interface

Every immutable result contains at minimum:

- `chunk_id`, `source_id`, `title`, `locator`, `heading_path`, and full indexed
  `text`;
- final `score` and original vector similarity score;
- `version`, `effective_date`, `product_line`, `models`, `archived`, `status`;
- stable context/applicability information useful to inspection and later
  response generation.

Validate store payloads fail-closed. A later milestone must be able to cite a
result directly without reparsing the corpus. Sort ties deterministically by
descending final score, descending vector score, then source ID, locator, and
chunk ID (or an equivalently documented stable key).

# Retrieval and ranking rules

- Embed a deterministic context-enriched query with the existing
  `embed_text`; do not add query rewriting or another embedder.
- Ask Qdrant for a broader pool: at least 20 candidates and at least four times
  the requested limit, capped above the 57-point corpus size if desired.
- Model/product: exclude explicit incompatible product lines. Prefer exact
  model-applicable chunks over genuinely neutral chunks. Do not transfer N1
  guidance to N5 Pro or Pro guidance to Home.
- Backhaul: prefer matching section/text context; exclude a clearly
  wireless-only chunk for Ethernet and a clearly Ethernet-only chunk for
  wireless. Neutral chunks remain eligible.
- Firmware: when a version is supplied, prefer chunks that mention it; exclude
  chunks whose section is explicitly for a different version when the chunk
  does not also reference the requested version. Do not invent ranges.
- Archive: by default apply a strong current bonus/archive penalty so current
  evidence is primary whenever available. When archived guidance is explicitly
  requested, archived evidence remains visible and receives an explicit-request
  preference while retaining `archived=True` in the result.
- LED: deterministically enrich the query and reward exact color+motion
  evidence. Context filters remain authoritative over lexical similarity.
- Safety intent may receive a compact corpus-independent keyword/context
  ranking boost, but returned guidance itself must always be indexed text.
- Keep score adjustments small, named, documented, and directly tested. No
  LLM, cross-encoder, RRF, BM25, or learned ranking.

# Assignment-critical acceptance criteria

- AC-1: request validation and query enrichment are deterministic; a spy proves
  the existing `embed_text` API is used exactly once per retrieval.
- AC-2: Qdrant search is read-only, requests full payload, respects candidate
  limit, validates responses, and clearly handles an absent or empty index.
- AC-3: stable results contain all required fields; requested limits hold and
  tied results have deterministic ordering.
- AC-4: exact model guidance outranks neutral guidance; incompatible models and
  Home/Pro product lines do not become primary evidence; neutral guidance may
  remain eligible.
- AC-5: Ethernet N1 ranks `troubleshooting-guide` / `Ethernet-connected N1`
  above wireless placement and wireless N1 ranks the `Wireless N1` locator
  above Ethernet-only guidance.
- AC-6: current firmware evidence outranks `firmware-archive` by default;
  explicit archived retrieval returns archived evidence with status intact.
- AC-7: known firmware versions prefer compatible sections and avoid
  incompatible version-only sections, limited to applicability stated in
  indexed text/locators.
- AC-8: N1 flashing amber returns Home N1 weak-mesh evidence first and not N5
  Pro firmware-download evidence; N5 Pro flashing amber returns
  `pro-led-reference` / `N5 Pro node LEDs` first and not N1 placement evidence.
- AC-9: unknown-model flashing amber preserves distinguishable Home N1 and Pro
  N5 Pro candidate results; it does not merge their metadata or prose.
- AC-10: factory reset retrieval includes indexed
  `reset-recovery-guide` / `Factory reset — erases configuration` evidence with
  warning, procedure, and confirmation-related text in the result.
- AC-11: burning smell, overheating, or liquid-damage queries rank
  `warranty-safety-policy` / `Safety` (or the equivalent indexed safety
  locator) above ordinary troubleshooting.
- AC-12: source IDs and locators in live results match real indexed payloads;
  inspection is read-only and prints rank, scores, source, title, locator,
  model applicability, current/archive status, and a short one-line preview.
- AC-13: all focused retrieval tests are deterministic, offline, service-free,
  and cover the 20 test categories listed in the milestone request.
- AC-14: `make test`, `python3 scripts/check_contract.py`, and protected
  checksums exit 0. `make ingest` and the five live inspection commands are
  **deferred per ADR-005** (see "Deferred verification" below) — not required
  for this packet's merge gate, but required before final submission.
- AC-15: the diff contains only allowed paths and no conversation, policy,
  OpenRouter, LLM, guardrail, corpus, checker, or index mutation behavior.
- AC-16: a fresh reviewer approves the exact implementation head, after which
  the coordinator integrates that exact SHA and repeats the required commands.

# Non-goals

- No conversation/session state or fact extraction from prior turns.
- No troubleshooting state machine, one-step policy, factory-reset
  confirmation enforcement, response generation, or final escalation action.
- No OpenRouter, LLM prompt, LLM/cross-encoder reranker, or prompt-injection
  guardrails.
- No eval framework, hybrid/BM25 retrieval, generic filter language, alternate
  vector store, alternate embedder, ingestion redesign, corpus edit, or index
  mutation from retrieval/inspection.

# Constraints

- Never modify `corpus/**`, `scripts/check_contract.py`, `.env*`,
  `.claude/checksums/**`, `.claude/**`, `.agents/**`, `evals/gold/**`, or
  assignment-supplied sources outside the allowlist.
- Do not read `.env` or expose secrets. No paid key, model download, Docker
  mutation beyond the existing `make ingest`, or network access is required by
  tests.
- Python 3.9 compatibility and dependency-free offline installation remain
  required.
- Do not claim semantic quality beyond the deterministic hashing baseline.

# Deferred verification (ADR-005)

The following commands could not be executed by either the implementer or an
independent reviewer in this session — both hit a Docker-daemon-socket
permission error provisioning the local Qdrant container, distinct from the
application code itself. `make test`'s offline `CorpusStore`-backed tests
exercise the identical ranking/filtering code path against real
`prepare_corpus()` payloads and pass; only the live HTTP round-trip through
`QdrantStore.search()` against a running Qdrant server, and the five
`retrieval.inspect` scenarios that depend on it, are unverified here.

Required before final submission (not required for this merge):

- `make ingest` — expected exit 0.
- `.venv/bin/python -m orbitmesh.retrieval.inspect --query "N1 flashing amber" --model N1 --led-color amber --led-motion flashing --limit 3` — expected exit 0, N1 weak-mesh evidence ranked first (AC-8).
- `.venv/bin/python -m orbitmesh.retrieval.inspect --query "N5 Pro flashing amber" --model "N5 Pro" --led-color amber --led-motion flashing --limit 3` — expected exit 0, `pro-led-reference` ranked first (AC-8).
- `.venv/bin/python -m orbitmesh.retrieval.inspect --query "N1 Ethernet connection problem" --model N1 --backhaul ethernet --limit 3` — expected exit 0, `Ethernet-connected N1` ranked first (AC-5).
- `.venv/bin/python -m orbitmesh.retrieval.inspect --query "current firmware guidance" --limit 3` — expected exit 0, current outranks archive (AC-6).
- `.venv/bin/python -m orbitmesh.retrieval.inspect --query "burning smell from router" --limit 3` — expected exit 0, `Safety` ranked first (AC-11).

Whoever closes this gap (in an environment with a reachable Docker daemon)
should record the outcome in `docs/requirements.md` traceability and, if any
command fails, open a repair packet rather than editing this one.

# Expected implementation handoff

Return:

1. branch and exact head SHA;
2. files changed and public interfaces;
3. AC-1 through AC-16 status with direct evidence;
4. exact commands, exit codes, test counts, and five live inspection outcomes;
5. assumptions, deviations, risks, and open questions;
6. explicit confirmation that protected paths and the contract checker were
   unchanged and that no approval is self-issued.

# Reviewer instructions

Review the committed base-to-head diff at the exact SHA. Re-run the three
commands in this packet's `verification` frontmatter (not the deferred ones
below it) once, and inspect the focused retrieval tests and the
ranking/filtering source directly for AC-4 through AC-11 (the offline
`CorpusStore` fixtures exercise real corpus payloads through the same code
path the live commands would use). Return one concise `APPROVE <sha>` or
numbered reproducible blockers. Do not expand into general architecture
review or speculative edge cases after all acceptance criteria and required
commands pass. Do not treat the deferred commands in "Deferred verification"
as blockers — they are out of this packet's merge gate by recorded decision
(ADR-005).

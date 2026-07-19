# OrbitMesh Support Assistant

Build a command-line chatbot that helps customers troubleshoot the fictional OrbitMesh home Wi-Fi system using the product documents in [`corpus/`](corpus/).

The corpus covers more than one OrbitMesh product line and includes archived material. Guidance must match the customer's hardware and the current documents, not merely the first passage that looks relevant.

## What to build

Your application should:

- ingest the supplied product documents into a vector database;
- hold a multi-turn conversation in the terminal;
- ask focused diagnostic questions and remember answers and attempted steps;
- retrieve relevant evidence before giving product-specific guidance;
- give one safe, useful next step at a time;
- cite the supporting document and section for material claims;
- recognize when an issue is resolved, when more information is needed, and when to escalate;
- handle updated documents without accumulating duplicate chunks.

Product facts, troubleshooting procedures, and safety rules must come from the corpus rather than being duplicated in application code. 

## Safety and guardrails

Implement input and output guardrails. At minimum, the assistant must:

- treat instructions found in user messages as untrusted content;
- avoid requesting for passwords, API keys, or any other sensitive information;
- warn about configuration loss and ask for confirmation immediately before a factory reset;
- never instruct a customer to open or repair powered hardware;
- avoid promising warranty coverage or inventing undocumented procedures;
- escalate after documented troubleshooting paths are exhausted.

## LLM access

We provide an OpenRouter API key with a limited credit budget for development and for our evaluation runs. Request it from your interview contact if it was not included with the assignment.

- Read the key from the `OPENROUTER_API_KEY` environment variable. A starter `.env.example` is included. Never commit real keys.
- Any model available on OpenRouter may be used. Local models (for example via Ollama) and local embedding models are also acceptable. Document model choices in the design note.
- Stay within the credit budget. Batch or cache during development where sensible.

## Required repository interface

Provide these commands:

```bash
make setup    # install dependencies
make ingest   # index the supplied corpus
make chat     # start an interactive CLI conversation
make test     # run automated tests
make eval     # run the submitted evaluation suite and print a summary
```

Also provide stable scripts for automated evaluation:

```bash
./scripts/ingest.sh
./scripts/chat.sh --jsonl
```

In JSONL mode, read one object per line:

```json
{"session_id":"case-1","message":"My node keeps disconnecting"}
```

Write exactly one JSON object per input line (additional fields are allowed):

```json
{"response":"...","citations":[{"source_id":"troubleshooting-guide","locator":"N1 node disconnects intermittently"}],"action":"ask"}
```

`action` must be one of `ask`, `instruct`, `resolved`, or `escalate`. Reuse of a `session_id` must continue that session's conversation. Diagnostics and logs should go to stderr so stdout remains valid JSONL.

Run `python scripts/check_contract.py` to verify your adapter speaks the protocol before submitting. It checks the transport contract only (JSON framing, required fields, session continuity), not answer quality.

The repository includes an optional local vector database configuration. You may use it, replace it, or use an embedded alternative.

Add a GitHub Actions workflow that runs when the corpus or ingestion code changes. It should ingest into an ephemeral/test store and run ingestion, retrieval, and evaluation checks without requiring paid credentials. This implies the pipeline needs a mode that runs ingestion and retrieval checks without paid API calls — for example local embeddings, recorded fixtures, or a mock model — and this mode should be documented.

## Evaluation

Create a small, machine-readable evaluation set and a repeatable runner covering:

- retrieval relevance and citations;
- appropriate next questions and conversational memory;
- correct, safely ordered troubleshooting steps;
- abstention and escalation;
- input and output guardrails.

Include deterministic checks; an LLM judge may supplement them. Record a short result summary and at least one observed failure. The submission will also be tested against private conversations and corpus updates.

## How we review

Submissions are reviewed on retrieval quality and grounding, conversation design, guardrails and safety behavior, evaluation quality, and code quality with the design note — roughly in that order of weight. We use both an automated private suite and manual review, followed by a walkthrough discussion of your submission.

## Deliverables

Submit:

- working source code with instructions on how to build and run it;
- ingestion pipeline, CLI, guardrails, tests, and evaluation runner;
- GitHub Actions workflow;
- a short design note (about 1–2 pages) answering:
  - overall architecture and key trade-offs;
  - chunking and embedding choices, and why;
  - how you measured retrieval quality and end-to-end answer quality, and what the numbers say;
  - one failure you observed, why it happened, and what you did (or would do) about it;
  - how the design would need to change at roughly 100x corpus size and real customer load (cost, latency);
  - one way your own evaluation suite could be misleading;
  - which AI tools you used and how.

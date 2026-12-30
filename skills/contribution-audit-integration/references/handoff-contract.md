# Typed handoff contract

## At a Glance

- **Purpose:** Define the bounded input, typed receipt and optional worker receipt used by the standalone specialist and by an orchestrator handoff.
- **Load when:** Preparing evidence input, invoking `validate_evidence.py`, or handing the result to a parent orchestrator that requires a real worker.
- **Decision impact:** Keeps worker invocation real and separately verified, fixes the exact input digest rule, and maps receipt statuses/exit codes to stop or proceed decisions.
- **Do not load when:** You only need conceptual timestamp and cutoff rules; use `integration-evidence.md`.

## Standalone flow

1. Collect evidence with the existing `contribution-audit` collector or authorized read-only provider queries.
2. Write one JSON bundle conforming to `../schemas/evidence-bundle.schema.json` with repository, cutoff, observed_at, contributions, events and optional current_state.
3. Run `python3 -I -S -B scripts/validate_evidence.py --input bundle.json`.
4. Treat stdout as the typed receipt conforming to `../schemas/evidence-receipt.schema.json`. Exit 0 requires status `ready`; exit 2 covers `unknown`, `conflicting` and `invalid`.
5. The standalone specialist requires no worker receipt. It never claims that a worker ran.

## Orchestrator handoff

The parent orchestrator owns real worker invocation. It must pass the exact bounded input and later supply the worker's actual receipt; the specialist must not fabricate invocation, worker IDs or receipts.

When the orchestrator requires a worker receipt, add `--require-worker` and include a `worker` object:

- `worker_id`: non-empty real worker identity string.
- `invocation_id`: non-empty real invocation identity string.
- `status`: non-empty receipt status; only `completed` counts as recorded.
- `input_sha256`: 64-character lowercase SHA-256 of the exact bounded input. Required when `--require-worker` is used and `status` is `completed`; optional for standalone use and non-completed receipts.

The input digest is computed over UTF-8 canonical JSON (sorted keys, compact separators `,` and `:`, ASCII escaping) of the complete bundle after removing the `worker` object. A mismatch fails closed as `conflicting`; a malformed digest is `invalid`. A completed receipt whose digest matches is `recorded`; an absent required receipt is `unknown` with `missing-worker-receipt`; a completed required worker receipt without `input_sha256` is `unknown` with `missing-worker-input-sha256`; a non-completed worker receipt is `unknown` with `worker-receipt-not-completed`. Direct standalone use requires no worker receipt and no digest.

## Receipt fields

- `schema`: `contribution-audit-integration/evidence-receipt-v1`.
- `status`: `ready`, `unknown`, `conflicting` or `invalid`.
- `repository`, `cutoff`, `observed_at`: canonical UTC evidence scope and observation time.
- `worker_receipt`: `not-required`, `unknown` or `recorded` with worker identity fields.
- `contributions`: deduplicated objects with pinned parents/baseline, source time, code count, delta class (always `semantic_proof: false`) and integration status/count/event IDs.
- `events`: deduplicated events with disposition `integration-included`, `excluded-by-cutoff`, `not-integration` or `unknown`, plus a reason.
- `totals`: unique code contributions, code contributions counted, integrated contributions counted, included integration events and excluded/not-integration/unknown event counts.
- `current_state`, when supplied: recorded with `used_as_integration_evidence: false`.

## Stop rules

Stop and report the receipt without claiming integration when status is `unknown`, `conflicting` or `invalid`, when the required worker receipt is missing, not completed or missing its input digest, when duplicate records contradict, when provider event time is after observation time, or when provider coverage is not `complete`. Never patch around a failed digest, weaken cutoff checks, or invent worker evidence.

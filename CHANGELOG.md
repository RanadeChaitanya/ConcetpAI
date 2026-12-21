# Changelog

## Phase 0: Scaffold

- Repository layout, Python and web tooling, pre-commit and CI.
- Docker Compose with postgres, redis, minio, searxng, api and web. Model servers sit behind the
  `gpu` profile.
- Typed settings with every configuration variable, `GET /v1/health` and `GET /v1/ready`.

## Phase 1: Contracts

- Every contract as a Pydantic model in `packages/contracts/models`, with generated JSON Schema
  snapshots and TypeScript types. Regenerate with `make contracts`.
- Reviewer isolation guards and the model family separation check at startup.

## Phase 2: Persistence and API skeleton

- Tables and migrations for every table in the data model. The API container migrates on start.
- Learner tokens, runs, answers, cancel, the event stream, and concept, package, term, graph and
  progress reads. New runs stay `queued` until the orchestrator exists.
- Exact sliding-window rate limits and the GPU slot lease in Redis, and the cache of completed requests.
- Input guard with a fixed refusal message.
- Every error uses `ApiError`. Every response has a request id and rate-limit headers.
- Partial: the five per-run limits belong to Phase 3 (see `docs/DECISIONS.md`).

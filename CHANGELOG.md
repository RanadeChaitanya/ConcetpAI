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

## Phase 3: Orchestrator with mocked models

- The execution graph on LangGraph with checkpoints in Postgres: questions with a timeout, revision
  of single segments, terms, simulations with a static fallback, audio, visuals and the package.
- Every model and worker sits behind one interface. Hand-written fixtures for "pendulum" answer all
  calls, and the real clients refuse to run until their phase.
- Retries, one repair call, the per-run limits, the cost cap and reviewer isolation in code.
- The `worker-cpu` service, a queue between the API and the orchestrator, and recovery of runs that
  lost their worker.
- Only the requested depth is generated.

## Phase 4: Real model serving (in progress)

- Versioned prompt files for every model role, and a loader.
- A client for the model servers: JSON Schema output, tools, timeouts, token counts and pinned
  revisions. `MODEL_CLIENTS` chooses between it and the fixtures, which stay the default.
- Serving scripts for the four models, for a pinned vLLM version.
- A plan for the remaining phases in `docs/PLAN.md`.
- Not done: nothing has run on a real model yet, so the acceptance criteria are open.

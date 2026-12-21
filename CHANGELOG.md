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

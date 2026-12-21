# ConceptAI

Intuition-first concept learning platform. A learner types a concept and gets a narrated story,
synced to visuals and interactive simulations, at one of three depths.

## Run it

Needs Docker. For local checks you also need [uv](https://docs.astral.sh/uv/), Node 24 and pnpm.

```sh
cp .env.example .env
docker compose up --build
```

- Web: http://localhost:5173
- API: http://localhost:8000/v1/health
- Readiness: http://localhost:8000/v1/ready returns 503 until the model servers are up. They need
  GPUs and start with `docker compose --profile gpu up`.

## Check it

```sh
uv sync && pnpm install
docker compose up -d postgres redis
make check
```

The integration tests create their own `test_*` databases in that Postgres, and flush Redis
databases 6 to 15. To run test files side by side, give each process its own `TEST_SLOT` (0 to 9).

## Status

See [CHANGELOG.md](CHANGELOG.md) for the build phases finished so far.

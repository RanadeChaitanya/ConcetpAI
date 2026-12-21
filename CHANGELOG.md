# Changelog

## Phase 0: Scaffold

- Repository layout, Python and web tooling, pre-commit and CI.
- Docker Compose with postgres, redis, minio, searxng, api and web. Model servers sit behind the
  `gpu` profile.
- Typed settings with every configuration variable, `GET /v1/health` and `GET /v1/ready`.

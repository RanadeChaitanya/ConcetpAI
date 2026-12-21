# Model servers

One script per model, for the vLLM version pinned in `docker-compose.yml`. **They have never been
started: no machine with enough GPU memory was available.** Only the flag names were checked against
the source and the documentation of that version.

```sh
docker compose --profile gpu up vllm-story
```

| Script | Weights | GPUs by default |
|---|---|---|
| `story.sh` | 865 GB | 8 (`VLLM_STORY_GPUS`) |
| `maker.sh` | 960 GB | 8 (`VLLM_MAKER_GPUS`) |
| `review.sh` | 245 GB | 4 (`VLLM_REVIEW_GPUS`) |
| `small.sh` | 48 GB | 1 (`VLLM_SMALL_GPUS`) |

- The GPU counts are guesses. The memory of all GPUs together must hold the weights and the running
  requests.
- Each server takes the first GPUs it finds, so run one server per machine and set `MODEL_*_URL` to its
  address in the private network. No port is published, and there is no password: never make these
  servers reachable from outside.
- A server answers only to the name `<model id>@<revision>`. The client asks for the same name, so an
  answer from another revision is impossible.
- `--max-num-seqs 8` is two worker processes times `GPU_CONCURRENCY` (4). Raise it together with them.
- The review model has a research license that forbids commercial use. See `docs/PLAN.md`.
- To use the servers, set `MODEL_CLIENTS=real`. Speech, images and the sandbox are not built yet, so
  such a run ends with `not_configured` after the review. Every answer up to there is kept in the object
  storage under `raw/<run id>/`.

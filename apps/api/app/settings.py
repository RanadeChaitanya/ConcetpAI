from typing import Literal

from pydantic import BaseModel, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

FAMILIES = ("deepseek", "qwen", "mistral")
STANDIN_ROLES = ("story", "maker", "review", "small")  # term_writer uses the story role


def model_family(repo_id: str) -> str:
    """Family of a pinned repo id. Unknown or mixed ids (e.g. distills) are refused, not guessed."""
    found = [family for family in FAMILIES if family in repo_id.lower()]
    if len(found) != 1:
        raise ValueError(f"cannot determine a single model family for {repo_id!r}")
    return found[0]


class StandinModel(BaseModel):
    """A hosted model that stands in for a pinned one until the owner decides on hosting."""

    provider: str = "fixtures"  # fixtures means: no provider chosen
    model_id: str = ""  # empty until the owner fills it in, so a real run refuses to start
    base_url: str = ""
    key_env: str = ""  # the name of the variable that holds the key, never the key
    standin: bool = True


def standin_default(role: str) -> StandinModel:
    return StandinModel(key_env=f"STANDIN_{role.upper()}_API_KEY")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_nested_delimiter="__")

    # `fixtures` replays saved answers. `real` calls the model servers. `openai_compatible` calls
    # the stand-in provider of each role (see the standin_* settings).
    model_clients: Literal["fixtures", "real", "openai_compatible"] = "fixtures"

    model_story_id: str = "deepseek-ai/DeepSeek-V4-Pro"
    model_story_revision: str = "b5968e9190ef611bbf34a7229255be88a0e937c1"
    model_story_url: str = "http://vllm-story:8000/v1"
    model_maker_id: str = "Qwen/Qwen3-Coder-480B-A35B-Instruct"
    model_maker_revision: str = "9d90cf8fca1bf7b7acca42d3fc9ae694a2194069"
    model_maker_url: str = "http://vllm-maker:8000/v1"
    model_review_id: str = "mistralai/Mistral-Large-Instruct-2411"
    model_review_revision: str = "d1490ce9ce24d80866a4d7269f1b67fc0c07829f"
    model_review_url: str = "http://vllm-review:8000/v1"
    model_small_id: str = "mistralai/Mistral-Small-3.1-24B-Instruct-2503"
    model_small_revision: str = "6422280d08bb8453a133c022ef110d6fdef41559"
    model_small_url: str = "http://vllm-small:8000/v1"
    # Set as STANDIN_STORY__MODEL_ID and so on. Used only when MODEL_CLIENTS=openai_compatible.
    standin_story: StandinModel = standin_default("story")
    standin_maker: StandinModel = standin_default("maker")
    standin_review: StandinModel = standin_default("review")
    standin_small: StandinModel = standin_default("small")
    tts_model_id: str = "hexgrad/Kokoro-82M"
    tts_voice_id: str = "af_heart"
    align_model_id: str = "openai/whisper-large-v3"
    image_model_id: str = "black-forest-labs/FLUX.1-schnell"
    visual_style_profile: str = "app-default"

    family_required_distinct: bool = True

    time_default_s: dict[int, int] = {1: 120, 2: 240, 3: 480}
    time_tolerance_pct: float = 5
    wpm: int = 140

    max_story_output_tokens: int = 12000
    max_reviewer_calls_per_run: int = 40
    # Stand-in providers only: HTTP requests per run, retries included, and pauses for rate limits.
    max_calls_per_run: int = 200
    rate_limit_max_pauses: int = 3
    raw_capture_dir: str = "evals/runs"  # every stand-in answer, as received, for the run report
    max_followups_per_run: int = 2
    max_searches_per_run: int = 3
    max_revisions_per_segment: int = 3
    max_sim_attempts: int = 3
    max_questions: int = 3
    answer_timeout_min: int = 30
    # UNMEASURED placeholder: Phase 4 replaces it with a measured value. The cap is enforced.
    run_cost_cap_gpu_s: int = 3600

    rl_runs_per_hour: int = 5
    rl_runs_per_day: int = 20
    rl_active_runs: int = 1
    rl_runtime_sims_per_hour: int = 3
    rl_answers_per_hour: int = 10
    rl_ip_post_per_min: int = 30
    rl_ip_runs_per_hour: int = 20
    global_pending_run_limit: int = 50
    gpu_concurrency: int = 4

    runtime_sim_enabled: bool = False
    progress_enabled: bool = False
    langfuse_enabled: bool = False
    fact_check_enabled: bool = True

    align_unmatched_ratio_max: float = 0.05
    sentence_gap_max_s: float = 0.6
    sentence_boundary_gap_max_s: float = 1.2

    # No defaults for anything that carries a credential.
    database_url: SecretStr
    redis_url: str = "redis://redis:6379/0"
    s3_endpoint: str = "http://minio:9000"
    s3_bucket: str = "concept-artifacts"
    s3_access_key: SecretStr
    s3_secret_key: SecretStr
    searxng_url: str = "http://searxng:8080"
    admin_token_hash: SecretStr

    def standin(self, role: str) -> StandinModel:
        model: StandinModel = getattr(self, f"standin_{role}")
        return model

    def model_for(self, setting: str) -> str:
        """The model id a job uses: its stand-in when the stand-in providers are on."""
        role = setting.removeprefix("model_").removesuffix("_id")
        if self.model_clients == "openai_compatible" and role in STANDIN_ROLES:
            return self.standin(role).model_id
        return str(getattr(self, setting))

    @model_validator(mode="after")
    def check_family_separation(self) -> "Settings":
        if not self.family_required_distinct:
            raise ValueError("FAMILY_REQUIRED_DISTINCT is a hard constraint and cannot be disabled")
        families = {
            "story": model_family(self.model_story_id),
            "maker": model_family(self.model_maker_id),
            "review": model_family(self.model_review_id),
        }
        if len(set(families.values())) != len(families):
            raise ValueError(
                f"story, maker and review must be different model families: {families}"
            )
        return self

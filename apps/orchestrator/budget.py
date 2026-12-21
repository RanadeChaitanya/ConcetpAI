"""Per-run limits (spec 12.1) and the cost cap (spec 12.3). Never left to prompts."""

from threading import Lock

from app.settings import Settings

from orchestrator.state import BudgetLedger, RunFailed

# UNMEASURED placeholder, like RUN_COST_CAP_GPU_S.
# shortcut: a guessed rate turns tokens into GPU seconds, Phase 4 replaces it with a measured one.
TOKENS_PER_GPU_S = 50


class Budget:
    """One object per running run, shared by nodes that run in parallel threads."""

    def __init__(self, settings: Settings, used: BudgetLedger) -> None:
        self.settings = settings
        self.used = used
        self.lock = Lock()

    def snapshot(self) -> BudgetLedger:
        with self.lock:
            return self.used.model_copy()

    def story_tokens_left(self) -> int:
        with self.lock:
            left = self.settings.max_story_output_tokens - self.used.story_tokens
        if left <= 0:
            raise RunFailed("budget_exceeded")
        return left

    def count_output(self, role: str, tokens: int) -> None:
        with self.lock:
            self.used.tokens_out += tokens
            if role == "storyteller":
                self.used.story_tokens += tokens
            over = self.used.story_tokens > self.settings.max_story_output_tokens
        if over:
            raise RunFailed("budget_exceeded")

    def take_reviewer_call(self) -> None:
        with self.lock:
            if self.used.reviewer_calls >= self.settings.max_reviewer_calls_per_run:
                raise RunFailed("budget_exceeded")
            self.used.reviewer_calls += 1

    def take_followup(self) -> bool:
        with self.lock:
            if self.used.followups >= self.settings.max_followups_per_run:
                return False
            self.used.followups += 1
            return True

    def take_search(self) -> bool:
        with self.lock:
            if self.used.searches >= self.settings.max_searches_per_run:
                return False
            self.used.searches += 1
            return True

    def count_worker(self, latency_ms: int) -> None:
        with self.lock:
            self.used.worker_gpu_s += latency_ms / 1000

    def check_cost(self) -> None:
        """Called at every node boundary."""
        with self.lock:
            cost = self.used.worker_gpu_s + self.used.tokens_out / TOKENS_PER_GPU_S
        if cost > self.settings.run_cost_cap_gpu_s:
            raise RunFailed("cost_cap")

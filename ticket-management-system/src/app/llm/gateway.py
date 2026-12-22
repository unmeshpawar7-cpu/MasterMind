"""The LLM gateway (Module 21): one door for every model call. It routes, caches, meters and enforces a budget.

  route   small model for short questions, strong model for long or "why / explain / compare" ones
  cache   the same request again is served from memory: no call, no cost
  meter   tokens and cost per call: (input x price_in + output x price_out) / 1,000,000
  budget  a daily spending limit; past it, calls are refused (BudgetExceeded)

Prices are per million tokens and are EXAMPLES (see .env.example): put your provider's current prices in .env.
The cache and the spend live in this process's memory, so they reset when the server restarts.
"""
import hashlib
import json
import math
import os
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone

from app.config import load_dotenv
from app.llm.client import AnthropicLLM, OpenAICompatibleLLM, Reply

STRONG_WORDS = ("why", "explain", "compare", "summarise", "summarize", "difference")


class BudgetExceeded(Exception):
    """The daily LLM budget is used up."""


def route_for(question: str) -> str:
    words = question.lower().split()
    return "strong" if len(words) > 30 or any(w.strip("?,.!") in STRONG_WORDS for w in words) else "small"


def estimate_tokens(text: str) -> int:
    """Roughly 4 tokens for every 3 words; used only when a provider doesn't report its token counts."""
    return math.ceil(len(text.split()) * 4 / 3)


def p95(values: list[float]) -> float:
    """The 95th percentile (nearest rank): 95% of calls were at least this fast."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return float(ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)])


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


class Gateway:
    def __init__(self, models: dict, prices: dict, daily_budget: float, cache_size: int = 512):
        self.models = models            # {"small": llm, "strong": llm}
        self.prices = prices            # {"small": (price_in, price_out), "strong": (...)}
        self.daily_budget = daily_budget
        self.cache_size = cache_size
        self._cache: OrderedDict[str, Reply] = OrderedDict()
        self._lock = threading.Lock()
        self._day = self._today()
        self.spent = 0.0
        self.calls = 0
        self.cached_calls = 0
        self.latencies: list[float] = []

    @classmethod
    def from_env(cls) -> "Gateway":
        """Models from LLM_PROVIDER / LLM_MODEL_SMALL / LLM_MODEL_STRONG; prices and budget from .env."""
        load_dotenv()
        provider = os.environ.get("LLM_PROVIDER", "offline").lower()
        small_name = os.environ.get("LLM_MODEL_SMALL") or os.environ.get("LLM_MODEL", "")
        strong_name = os.environ.get("LLM_MODEL_STRONG") or small_name
        if provider == "anthropic":
            models = {"small": AnthropicLLM(small_name), "strong": AnthropicLLM(strong_name)}
        elif provider == "openai":
            base_url = os.environ.get("LLM_BASE_URL")
            models = {"small": OpenAICompatibleLLM(small_name, base_url), "strong": OpenAICompatibleLLM(strong_name, base_url)}
        else:
            from app.llm.agent import OfflineAgentLLM
            models = {"small": OfflineAgentLLM("offline-small"), "strong": OfflineAgentLLM("offline-strong")}
        prices = {"small": (_env_float("LLM_PRICE_SMALL_IN", 1.0), _env_float("LLM_PRICE_SMALL_OUT", 5.0)),
                  "strong": (_env_float("LLM_PRICE_STRONG_IN", 3.0), _env_float("LLM_PRICE_STRONG_OUT", 15.0))}
        return cls(models, prices, _env_float("LLM_DAILY_BUDGET", 1.0))

    @staticmethod
    def _today() -> str:
        return datetime.now(timezone.utc).date().isoformat()

    def _roll_day(self) -> None:
        today = self._today()
        if today != self._day:
            self._day, self.spent = today, 0.0

    def cost(self, route: str, input_tokens: int, output_tokens: int) -> float:
        price_in, price_out = self.prices[route]
        return round((input_tokens * price_in + output_tokens * price_out) / 1_000_000, 8)

    def complete(self, system: str, user: str, route: str = "small") -> tuple[Reply, dict]:
        """One model call through the gateway: the reply and a record of the call for the trace."""
        if route not in self.models:
            route = "small"
        key = hashlib.sha256(json.dumps([route, system, user]).encode()).hexdigest()
        with self._lock:
            self._roll_day()
            self.calls += 1
            if key in self._cache:
                self._cache.move_to_end(key)
                self.cached_calls += 1
                reply = self._cache[key]
                return reply, {"route": route, "model": reply.model, "cached": True, "tokens": 0, "cost": 0.0,
                               "latency_ms": 0.0}
            if self.spent >= self.daily_budget:
                raise BudgetExceeded(f"daily LLM budget of {self.daily_budget} reached")
        started = time.perf_counter()
        reply = self.models[route].complete(system, user)
        latency = round((time.perf_counter() - started) * 1000, 1)
        tokens_in = reply.input_tokens if reply.input_tokens is not None else estimate_tokens(system + "\n" + user)
        tokens_out = reply.output_tokens if reply.output_tokens is not None else estimate_tokens(reply.text)
        cost = self.cost(route, tokens_in, tokens_out)
        with self._lock:
            self.spent = round(self.spent + cost, 8)
            self.latencies = (self.latencies + [latency])[-1000:]
            self._cache[key] = reply
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return reply, {"route": route, "model": reply.model, "cached": False, "tokens": tokens_in + tokens_out,
                       "cost": cost, "latency_ms": latency}

    def usage(self) -> dict:
        with self._lock:
            self._roll_day()
            return {"day": self._day, "spent": self.spent, "daily_budget": self.daily_budget,
                    "calls": self.calls, "cached_calls": self.cached_calls, "p95_latency_ms": p95(self.latencies),
                    "models": {route: llm.name for route, llm in self.models.items()}}


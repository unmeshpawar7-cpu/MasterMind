"""An LLM gateway (Module 21): one door to the models, with routing, a cache, costs and a budget.

It has the same complete() as every model in client.py, so ask() and the agent use it unchanged.
Prices are per million tokens, from .env (LLM_PRICE_IN, LLM_PRICE_OUT; LLM_STRONG_PRICE_IN/OUT):
copy them from your provider's current price page. LLM_DAILY_BUDGET is in the same currency.
"""
import hashlib
import os
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone

from app.llm.client import Reply


CACHE_SIZE = 512   # answers kept for repeats; the oldest go first
KEEP_CALLS = 1000  # the latest calls kept in memory; the traces keep everything


class BudgetExceeded(Exception):
    pass


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def p95(values: list[float]) -> float:
    """The 95th percentile (nearest rank), or 0 with no values."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, -(-95 * len(ordered) // 100) - 1)]


class Gateway:
    def __init__(self, small, strong=None, prices: dict | None = None, budget: float | None = None):
        self.small, self.strong = small, strong or small
        self.prices = prices or {
            "small": (float(os.environ.get("LLM_PRICE_IN", 0)), float(os.environ.get("LLM_PRICE_OUT", 0))),
            "strong": (float(os.environ.get("LLM_STRONG_PRICE_IN", os.environ.get("LLM_PRICE_IN", 0))),
                       float(os.environ.get("LLM_STRONG_PRICE_OUT", os.environ.get("LLM_PRICE_OUT", 0)))),
        }
        self.budget = budget if budget is not None else float(os.environ.get("LLM_DAILY_BUDGET", 1.0))
        self.spent = 0.0
        self.day = today()                   # the budget is per day (UTC): spending starts again at midnight
        self.cache: OrderedDict[str, Reply] = OrderedDict()
        self.calls: list[dict] = []          # the latest complete() calls: route, model, cached, cost, latency_ms, tokens
        self.total = self.total_cached = 0   # calls today
        self._lock = threading.Lock()        # requests run in parallel threads: one cache, one budget

    @property
    def name(self) -> str:
        return f"gateway({self.small.name}|{self.strong.name})"

    def route(self, user: str) -> str:
        """Long or comparative questions go to the strong model; the rest to the small one (given)."""
        question = user.rsplit("Question:", 1)[-1].split("\n\n", 1)[0].lower()
        hard = len(question.split()) > 25 or any(w in question for w in ("compare", "why", "explain", "difference"))
        return "strong" if hard else "small"

    def cost(self, route: str, reply: Reply) -> float:
        price_in, price_out = self.prices[route]
        return round(((reply.input_tokens or 0) * price_in + (reply.output_tokens or 0) * price_out) / 1_000_000, 6)

    def recording(self, calls: list[dict]) -> "Recorded":
        """The same gateway for one request: that request's own calls are also added to `calls`."""
        return Recorded(self, calls)

    def _log(self, call: dict, record: list[dict] | None) -> None:
        self.total += 1
        self.total_cached += call["cached"]
        self.calls.append(call)
        del self.calls[:-KEEP_CALLS]
        if record is not None:
            record.append(call)

    def complete(self, system: str, user: str, temperature: float = 0.0, max_tokens: int = 600,
                 record: list[dict] | None = None) -> Reply:
        """Cache first; then the budget; then the routed model. Every call goes in self.calls (and in record)."""
        route = self.route(user)
        model = self.strong if route == "strong" else self.small
        key = hashlib.sha256(f"{model.name}\n{system}\n{user}".encode()).hexdigest()
        with self._lock:
            self._roll_day()
            if key in self.cache:
                self.cache.move_to_end(key)
                self._log({"route": route, "model": model.name, "cached": True, "cost": 0.0, "latency_ms": 0, "tokens": 0}, record)
                return self.cache[key]
            if self.spent >= self.budget:
                raise BudgetExceeded(f"daily LLM budget of {self.budget} reached")
        start = time.perf_counter()
        reply = model.complete(system, user, temperature, max_tokens)
        latency_ms = round((time.perf_counter() - start) * 1000)
        cost = self.cost(route, reply)
        with self._lock:
            self.spent += cost
            self.cache[key] = reply
            while len(self.cache) > CACHE_SIZE:
                self.cache.popitem(last=False)
            self._log({"route": route, "model": model.name, "cached": False, "cost": cost, "latency_ms": latency_ms,
                       "tokens": (reply.input_tokens or 0) + (reply.output_tokens or 0)}, record)
        return reply

    def _roll_day(self) -> None:
        if (now := today()) != self.day:
            self.day, self.spent = now, 0.0
            self.total = self.total_cached = 0

    def usage(self) -> dict:
        """Today's spend against the budget, calls, cache hits, p95 latency and the models in use."""
        with self._lock:
            self._roll_day()
            fresh = [c["latency_ms"] for c in self.calls if not c["cached"]]
            return {"day": self.day, "spent": round(self.spent, 6), "daily_budget": self.budget,
                    "calls": self.total, "cached_calls": self.total_cached,
                    "p95_latency_ms": p95(fresh), "models": {"small": self.small.name, "strong": self.strong.name}}


class Recorded:
    """One request's view of the gateway (see Gateway.recording); it completes like any other model."""

    def __init__(self, gateway: Gateway, calls: list[dict]):
        self.gateway, self.calls, self.name = gateway, calls, gateway.name

    def complete(self, system: str, user: str, temperature: float = 0.0, max_tokens: int = 600) -> Reply:
        return self.gateway.complete(system, user, temperature, max_tokens, record=self.calls)


def from_env() -> Gateway:
    """The small and strong models named in .env (given). Offline: two agent stand-ins."""
    from app.config import load_dotenv
    from app.llm import client
    load_dotenv()
    provider = os.environ.get("LLM_PROVIDER", "offline").lower()
    if provider == "offline":
        from app.llm.agent import OfflineAgentLLM
        strong = OfflineAgentLLM()
        strong.name = "offline-agent-strong"
        return Gateway(OfflineAgentLLM(), strong)
    small = client.get_llm()
    strong_model = os.environ.get("LLM_STRONG_MODEL")
    if not strong_model:
        return Gateway(small)
    strong = client.AnthropicLLM(strong_model) if provider == "anthropic" else client.OpenAICompatibleLLM(strong_model, os.environ.get("LLM_BASE_URL"))
    return Gateway(small, strong)

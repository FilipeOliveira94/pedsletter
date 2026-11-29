"""Cost, worst-case bound and per-run cap for the generation calls (F2-12, ADR-004).

Prices and limits come from `src/config/generation.json`. Before every request,
continuations included, `RunBudget.reserve` checks that what the run has spent
plus the request's worst case stays within `perRunCapUsd`; otherwise it raises
`BudgetExceeded` and the request is never sent. After the request, `add` prices
what was actually used.

The worst case (F0-08, F2-16): the server-side search loop may re-read the whole
context on every sampling step, so with k searches the input is billed up to
k + 1 times, growing by one search result (`searchResultTokens`) each time. All
input is priced as a cache write, the dearest input rate, on the model's dearest
card; output at the full `max_tokens`; plus k searches.

The actual cost prices each loop step on its own card when the response reports
per-step usage (`usage.iterations`): F2-16 found each step billed as its own
request. Without it, the summed usage is priced on one card, which for a model
with two cards can only overestimate.

A Message Batch request (F2-17) is billed at `batchDiscount` off every token
rate; the bound and the cost both apply it when `batch` is set.
"""

from __future__ import annotations

from typing import Any

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
              "web_search_requests")


class BudgetExceeded(RuntimeError):
    pass


def empty_usage() -> dict:
    return {k: 0 for k in USAGE_KEYS}


def add_usage(a: dict, b: dict) -> dict:
    return {k: a.get(k, 0) + b.get(k, 0) for k in USAGE_KEYS}


def _get(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def _tokens(u: Any) -> dict:
    return {k: int(_get(u, k) or 0) for k in USAGE_KEYS[:4]}


def usage_from_message(msg: Any) -> tuple[dict, list[dict]]:
    """The message's summed usage, and its per-step usage when the API reports it (else [])."""
    u = msg.usage
    total = _tokens(u)
    stu = _get(u, "server_tool_use")
    total["web_search_requests"] = int((_get(stu, "web_search_requests") if stu is not None else 0) or 0)
    steps = []
    for it in _get(u, "iterations") or []:
        if _get(it, "type") not in (None, "message"):
            continue  # only sampling steps are priced as message usage
        steps.append(_tokens(it))
    return total, steps


def prompt_tokens(u: dict) -> int:
    return u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"]


def rates(prices: dict, model: str, prompt: int | None = None) -> dict:
    """The model's rate card for a request of `prompt` tokens; with None, its dearest card."""
    try:
        p = prices["models"][model]
    except KeyError:
        raise ValueError(f"no price for model {model!r} in src/config/generation.json") from None
    if "upTo" not in p or (prompt is not None and prompt <= p["upTo"]):
        return p["rates"]
    return p["above"]


def _token_cost(u: dict, r: dict) -> float:
    return (u["input_tokens"] * r["input"] + u["output_tokens"] * r["output"]
            + u["cache_creation_input_tokens"] * r["cacheWrite"]
            + u["cache_read_input_tokens"] * r["cacheRead"]) / 1e6


def token_factor(prices: dict, batch: bool) -> float:
    """What a token costs relative to the rate card: 1, or 1 - batchDiscount in a Message Batch."""
    if not batch:
        return 1.0
    d = prices["batchDiscount"]
    if not 0 <= d < 1:
        raise ValueError("batchDiscount must be in [0, 1)")
    return 1.0 - d


def cost_usd(prices: dict, model: str, total: dict, steps: list[dict] | None = None,
             batch: bool = False) -> tuple[float, bool]:
    """(cost, priced per step). Searches are added once, from the summed usage."""
    search = total.get("web_search_requests", 0) * prices["searchPer1k"] / 1e3
    f = token_factor(prices, batch)
    if steps:
        tokens = sum(_token_cost(s, rates(prices, model, prompt_tokens(s))) for s in steps)
        return round(tokens * f + search, 6), True
    return round(_token_cost(total, rates(prices, model, prompt_tokens(total))) * f + search, 6), False


def worst_case_usd(prices: dict, bound: dict, model: str, input_tokens: int, max_tokens: int, max_uses: int,
                   batch: bool = False) -> float:
    k = max_uses
    tokens_in = (k + 1) * input_tokens + bound["searchResultTokens"] * k * (k + 1) // 2
    r = rates(prices, model)
    tokens = (tokens_in * r["cacheWrite"] + max_tokens * r["output"]) / 1e6
    return round(tokens * token_factor(prices, batch) + k * prices["searchPer1k"] / 1e3, 6)


class RunBudget:
    """What this run has spent, per request turn, against the per-run cap."""

    def __init__(self, prices: dict, cap_usd: float):
        if not cap_usd > 0:
            raise ValueError("perRunCapUsd must be positive")
        self.prices, self.cap = prices, cap_usd
        self.spent = 0.0
        self.usage = empty_usage()
        self.turns: list[dict] = []
        self.unrecorded_usd = 0.0  # bounds of requests that failed after being sent

    def reserve(self, bound_usd: float, label: str) -> None:
        spent = self.spent + self.unrecorded_usd  # a failed request counts at its worst case
        if spent + bound_usd > self.cap:
            raise BudgetExceeded(
                f"{label}: worst case US${bound_usd:.4f} on top of US${spent:.4f} spent "
                f"would pass the US${self.cap:.2f} per-run cap; request not sent")

    def unrecorded(self, call: str, model: str, turn: int, bound_usd: float) -> None:
        """A sent request failed: its usage is unknown, so its whole bound counts as possibly spent."""
        self.unrecorded_usd = round(self.unrecorded_usd + bound_usd, 6)
        self.turns.append({"call": call, "model": model, "turn": turn, "stop_reason": "error", "bound_usd": bound_usd,
                           "cost_usd": None, "priced_per_step": False, "steps": 0, **empty_usage()})

    def add(self, call: str, model: str, turn: int, stop_reason: str, bound_usd: float,
            total: dict, steps: list[dict], batch: bool = False) -> dict:
        cost, per_step = cost_usd(self.prices, model, total, steps, batch)
        self.spent = round(self.spent + cost, 6)
        self.usage = add_usage(self.usage, total)
        row = {"call": call, "model": model, "turn": turn, "stop_reason": stop_reason, "bound_usd": bound_usd,
               "cost_usd": cost, "priced_per_step": per_step, "steps": len(steps), **total}
        if batch:
            row["batch"] = True
        if steps:
            row["cache_read_after_first_step"] = sum(s["cache_read_input_tokens"] for s in steps[1:])
        self.turns.append(row)
        return row

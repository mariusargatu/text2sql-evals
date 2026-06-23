"""Token + cost ledger. Every LLM call routes through llm.complete(), which
records usage here, so the cost of each run, and each role, is known.

Prices are USD per 1M tokens (input, output). Ollama is local: zero marginal
token cost. Unknown models are tracked by tokens with cost left as None and a
one-time warning, rather than silently reporting $0.
"""

from __future__ import annotations

from dataclasses import dataclass

# USD per 1M tokens: model -> (input, output).
# Anthropic figures from the Claude model catalog; OpenAI from public pricing.
# ponytail: hard-coded table, fine for a demo. Swap for a fetched price feed
# only if these drift often enough to matter.
PRICING: dict[str, tuple[float, float]] = {
    # OpenAI
    "gpt-5.4-nano": (0.20, 1.25),
    "gpt-5.4-mini": (0.75, 4.50),
    "gpt-5.5": (1.25, 10.00),
    # Anthropic
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-opus-4-8": (5.00, 25.00),
}

_warned: set[str] = set()


@dataclass
class Call:
    provider: str
    model: str
    label: str  # "agent" | "judge"
    in_tok: int
    out_tok: int
    cost: float | None  # None = unknown price


LEDGER: list[Call] = []


def _price(provider: str, model: str, in_tok: int, out_tok: int) -> float | None:
    if provider == "ollama":
        return 0.0  # local compute, no per-token charge
    rates = PRICING.get(model)
    if rates is None:
        if model not in _warned:
            print(f"[cost] no price for '{model}'; tracking tokens only")
            _warned.add(model)
        return None
    return in_tok / 1e6 * rates[0] + out_tok / 1e6 * rates[1]


def record(provider: str, model: str, label: str, in_tok: int, out_tok: int) -> None:
    LEDGER.append(
        Call(provider, model, label, in_tok, out_tok,
             _price(provider, model, in_tok, out_tok))
    )


def reset() -> None:
    LEDGER.clear()


def summary_text() -> str:
    """Grouped report: per (label, model) calls / tokens / $, plus a total."""
    if not LEDGER:
        return ""

    groups: dict[tuple[str, str], dict] = {}
    for c in LEDGER:
        g = groups.setdefault(
            (c.label, c.model),
            {"calls": 0, "in": 0, "out": 0, "cost": 0.0, "known": True},
        )
        g["calls"] += 1
        g["in"] += c.in_tok
        g["out"] += c.out_tok
        if c.cost is None:
            g["known"] = False
        else:
            g["cost"] += c.cost

    lines = ["", "Cost summary",
             f"{'role/model':<34} {'calls':>5} {'in_tok':>8} {'out_tok':>8} {'cost_usd':>10}"]
    total = 0.0
    for (label, model), g in sorted(groups.items()):
        cost = f"${g['cost']:.4f}" if g["known"] else "n/a"
        total += g["cost"]
        lines.append(f"{label+'/'+model:<34} {g['calls']:>5} {g['in']:>8} {g['out']:>8} {cost:>10}")
    lines.append(f"{'TOTAL':<34} {'':>5} {'':>8} {'':>8} {'$'+format(total, '.4f'):>10}")
    return "\n".join(lines)


def demo() -> None:
    reset()
    record("openai", "gpt-5.4-nano", "agent", 1_000_000, 1_000_000)
    assert abs(LEDGER[-1].cost - (0.20 + 1.25)) < 1e-9, "cost math wrong"
    record("ollama", "qwen2.5-coder:7b", "agent", 500, 500)
    assert LEDGER[-1].cost == 0.0, "ollama must be free"
    record("openai", "unknown-model", "judge", 10, 10)
    assert LEDGER[-1].cost is None, "unknown price must be None"
    assert summary_text(), "summary should render"
    print("cost demo: all assertions passed")
    reset()


if __name__ == "__main__":
    demo()

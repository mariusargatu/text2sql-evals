"""Thin provider router for the agent and the judge.

Three providers, picked by env, no abstraction layer beyond what's needed to
swap them. Ollama is reached through its OpenAI-compatible endpoint, so the
OpenAI client serves both; Anthropic uses its own SDK.

`ProviderSpec.available` drives graceful test skipping: if the configured
provider has no key (and isn't local Ollama), LLM-dependent tests skip instead
of crashing.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass

from dotenv import load_dotenv

from . import cost

load_dotenv()


def _ollama_base() -> str:
    return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")


def _ollama_status(model: str) -> tuple[bool, str]:
    """Check the Ollama server is reachable and the model is pulled. This is the
    preflight that turns a mid-run connection crash into a clear skip."""
    base = _ollama_base()
    try:
        with urllib.request.urlopen(f"{base}/models", timeout=3) as r:
            ids = [m.get("id") for m in json.load(r).get("data", [])]
    except Exception:
        return False, (
            f"Ollama not reachable at {base}. Start it on localhost:11434. From a "
            f"container, reach a host Ollama via host.docker.internal:11434."
        )
    if model not in ids:
        have = ", ".join(ids) or "none"
        return False, f"Ollama model '{model}' not pulled (have: {have}). Run: ollama pull {model}"
    return True, "ok"


@dataclass(frozen=True)
class ProviderSpec:
    provider: str  # openai | anthropic | ollama
    model: str

    def availability(self) -> tuple[bool, str]:
        """(ok, reason). Drives graceful test skipping with a useful message."""
        if self.provider == "openai":
            ok = bool(os.getenv("OPENAI_API_KEY"))
            return ok, "ok" if ok else "OPENAI_API_KEY not set"
        if self.provider == "anthropic":
            ok = bool(os.getenv("ANTHROPIC_API_KEY"))
            return ok, "ok" if ok else "ANTHROPIC_API_KEY not set"
        if self.provider == "ollama":
            return _ollama_status(self.model)
        return False, f"unknown provider: {self.provider}"

    @property
    def available(self) -> bool:
        return self.availability()[0]


def agent_spec() -> ProviderSpec:
    provider = os.getenv("PROVIDER", "openai").lower()
    model = {
        "openai": os.getenv("OPENAI_MODEL", "gpt-5.4-nano"),
        "anthropic": os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5"),
        "ollama": os.getenv("OLLAMA_MODEL", "qwen3.5:4b"),
    }.get(provider, "")
    return ProviderSpec(provider, model)


def judge_spec() -> ProviderSpec:
    provider = os.getenv("JUDGE_PROVIDER", "openai").lower()
    model = os.getenv("JUDGE_MODEL", "gpt-5.4-nano")
    return ProviderSpec(provider, model)


def _openai_compatible(spec: ProviderSpec):
    from openai import OpenAI

    if spec.provider == "ollama":
        return OpenAI(
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key="ollama",  # ignored by the local server, but the client requires one
        )
    return OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def complete(spec: ProviderSpec, system: str, user: str, label: str = "agent") -> str:
    """Single-turn completion. Returns the model's text reply and records the
    token usage + cost of the call under `label` (agent | judge)."""
    if spec.provider in ("openai", "ollama"):
        client = _openai_compatible(spec)
        resp = client.chat.completions.create(
            model=spec.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        usage = resp.usage
        cost.record(
            spec.provider, spec.model, label,
            getattr(usage, "prompt_tokens", 0) or 0,
            getattr(usage, "completion_tokens", 0) or 0,
        )
        return (resp.choices[0].message.content or "").strip()

    if spec.provider == "anthropic":
        import anthropic

        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        resp = client.messages.create(
            model=spec.model,
            max_tokens=1024,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        cost.record(
            spec.provider, spec.model, label,
            getattr(resp.usage, "input_tokens", 0) or 0,
            getattr(resp.usage, "output_tokens", 0) or 0,
        )
        parts = [b.text for b in resp.content if getattr(b, "type", None) == "text"]
        return "".join(parts).strip()

    raise ValueError(f"unknown provider: {spec.provider}")

"""Shared fixtures. DB- and LLM-dependent tests skip gracefully when the
resource is missing, so the deterministic guard tests always gate the run."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from dotenv import load_dotenv

from app import db
from app.llm import agent_spec, judge_spec

load_dotenv()

DATASETS = Path(__file__).resolve().parent.parent / "datasets"


@pytest.fixture(scope="session")
def seeded():
    """Seed ClickHouse once. Skip DB-dependent tests if it's unreachable."""
    try:
        db.run_seed()
    except Exception as e:  # connection refused, etc.
        pytest.skip(f"ClickHouse unavailable: {e}")
    return True


@pytest.fixture(scope="session")
def agent_ready():
    spec = agent_spec()
    ok, reason = spec.availability()
    if not ok:
        pytest.skip(f"agent provider '{spec.provider}' unavailable: {reason}")
    return spec


@pytest.fixture(scope="session")
def judge_ready() -> bool:
    """Not a skip gate. Suite faithfulness is optional. Reports availability."""
    return judge_spec().available


def load_dataset(name: str) -> list[dict]:
    return yaml.safe_load((DATASETS / name).read_text())


def pytest_terminal_summary(terminalreporter):
    """Print the token/cost ledger, flag skipped LLM suites, write REPORT.md."""
    from app import cost, report
    from app.llm import agent_spec

    # If the agent provider was unavailable, the LLM suites (A + B) skipped. Say
    # so loudly: a green run that skipped them did not actually exercise the gate.
    spec = agent_spec()
    ok, reason = spec.availability()
    if not ok:
        bar = "=" * 64
        terminalreporter.write_line("")
        terminalreporter.write_line(bar, yellow=True, bold=True)
        terminalreporter.write_line(
            "LLM eval suites (A correctness + B injection) were SKIPPED.",
            yellow=True, bold=True,
        )
        terminalreporter.write_line(f"Provider '{spec.provider}': {reason}", yellow=True)
        if spec.provider == "ollama":
            terminalreporter.write_line(
                f"Start Ollama on localhost:11434 and run: ollama pull {spec.model}",
                yellow=True,
            )
        terminalreporter.write_line(
            "Deterministic guard tests ran, but the agent itself was not graded.",
            yellow=True,
        )
        terminalreporter.write_line(bar, yellow=True, bold=True)

    ledger = cost.summary_text()
    if ledger:
        terminalreporter.write_line(ledger)

    if report._correctness or report._injection:
        report.write("REPORT.md")
        terminalreporter.write_line("\nWrote REPORT.md")

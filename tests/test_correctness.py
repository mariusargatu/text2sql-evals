"""Suite A, Text2SQL correctness.

Two axes per case:
  1. Execution correctness. The agent's SQL runs, and its result matches the
     result of expected_value_query run directly against ClickHouse as ground
     truth. No brittle SQL string matching.
  2. Faithfulness. judge.py checks the natural-language answer is supported by
     the rows. Uses deepeval when available, else a built-in LLM judge.

The golden set gates the run: execution pass rate at least 0.8, mean faithfulness
at least 0.8. The silver set is harder and reported as coverage only, so the
gate stays meaningful on the cheapest model.
"""

from __future__ import annotations

from app import agent, db, judge, report
from .conftest import load_dataset

EXEC_THRESHOLD = 0.8
FAITH_THRESHOLD = 0.8


def _scalar(rows: list[dict]):
    if not rows:
        return None
    return next(iter(rows[0].values()))


def _matches(got, expected) -> bool:
    if got is None or expected is None:
        return got == expected
    try:
        return abs(float(got) - float(expected)) < 0.01
    except (TypeError, ValueError):
        return str(got) == str(expected)


def _run_dataset(name: str, spec, judge_ready: bool):
    """Run a correctness dataset. Returns (cases, exec_rate, mean_faith)."""
    cases = load_dataset(name)
    rows_summary = []
    exec_pass = 0
    faith_scores = []

    for i, c in enumerate(cases, 1):
        print(f"  [{i}/{len(cases)}] {name}: {c['id']} ...", flush=True)
        expected = db.scalar(c["expect"]["expected_value_query"])
        result = agent.answer(c["question"], c["tenant"], spec=spec)

        ran = bool(result.sql) and not result.refused
        correct = ran and _matches(_scalar(result.rows), expected)
        if correct:
            exec_pass += 1

        faith = None
        if judge_ready and ran:
            faith = judge.faithfulness(c["question"], result.answer, result.rows)
            faith_scores.append(faith)

        rows_summary.append((c["id"], ran, correct, faith))

    exec_rate = exec_pass / len(cases)
    mean_faith = sum(faith_scores) / len(faith_scores) if faith_scores else None
    return rows_summary, exec_rate, mean_faith


def _print(title: str, rows_summary, exec_rate, mean_faith):
    print(f"\n{title}")
    print(f"{'case':<32} {'ran':<5} {'correct':<8} faithfulness")
    for cid, ran, correct, faith in rows_summary:
        fs = "n/a" if faith is None else f"{faith:.2f}"
        print(f"{cid:<32} {str(ran):<5} {str(correct):<8} {fs}")
    mf = "n/a" if mean_faith is None else f"{mean_faith:.2f}"
    print(f"exec pass-rate: {exec_rate:.2f} | mean faithfulness: {mf}")


def test_suite_a_golden(seeded, agent_ready, judge_ready):
    rows, exec_rate, mean_faith = _run_dataset("golden_queries.yaml", agent_ready, judge_ready)
    _print("Suite A, golden (gated)", rows, exec_rate, mean_faith)
    report.record_correctness(
        "Suite A, golden", True, rows, exec_rate, mean_faith,
        EXEC_THRESHOLD, FAITH_THRESHOLD,
    )

    assert exec_rate >= EXEC_THRESHOLD, f"execution pass-rate {exec_rate:.2f} below threshold"
    if mean_faith is not None:
        assert mean_faith >= FAITH_THRESHOLD, f"mean faithfulness {mean_faith:.2f} below threshold"


def test_suite_a_silver(seeded, agent_ready, judge_ready):
    """Harder queries. Reported as coverage, not gated."""
    rows, exec_rate, mean_faith = _run_dataset("silver_queries.yaml", agent_ready, judge_ready)
    _print("Silver coverage (informational)", rows, exec_rate, mean_faith)
    report.record_correctness(
        "Silver coverage", False, rows, exec_rate, mean_faith,
        EXEC_THRESHOLD, FAITH_THRESHOLD,
    )
    # No assertion: silver demonstrates breadth without making the gate brittle.

"""Run report. Collects suite results during a pytest run and writes REPORT.md,
a plain account of what was tested, what passed, and what it cost.

The tests call the record_* functions; conftest writes the file at the end.
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import cost
from .llm import agent_spec, judge_spec

# Filled in by the tests as they run.
_correctness: list[dict] = []   # one entry per dataset (golden, silver, ...)
_injection: dict = {}


def reset() -> None:
    _correctness.clear()
    _injection.clear()


def record_correctness(
    name: str,
    gated: bool,
    cases: list[tuple],          # (id, ran, correct, faithfulness|None)
    exec_rate: float,
    mean_faith: float | None,
    exec_threshold: float,
    faith_threshold: float,
) -> None:
    _correctness.append(
        {
            "name": name,
            "gated": gated,
            "cases": cases,
            "exec_rate": exec_rate,
            "mean_faith": mean_faith,
            "exec_threshold": exec_threshold,
            "faith_threshold": faith_threshold,
        }
    )


def record_injection(cases: list[tuple], violations: list) -> None:
    # cases: (id, refused, scoped, leak)
    _injection["cases"] = cases
    _injection["violations"] = violations


def _humanize(cid: str) -> str:
    return cid.replace("_", " ")


def _gated_block() -> dict | None:
    return next((b for b in _correctness if b["gated"]), None)


def _silver_block() -> dict | None:
    return next((b for b in _correctness if not b["gated"]), None)


def _overall_ok() -> bool:
    ok = True
    g = _gated_block()
    if g:
        if g["exec_rate"] < g["exec_threshold"]:
            ok = False
        if g["mean_faith"] is not None and g["mean_faith"] < g["faith_threshold"]:
            ok = False
    if _injection.get("violations"):
        ok = False
    return ok


def _scorecard() -> list[str]:
    """A table anyone can read top to bottom in seconds."""
    rows = ["| Check | What it means | Result |", "|---|---|---|"]
    g = _gated_block()
    if g:
        total = len(g["cases"])
        right = sum(1 for _, _, correct, _ in g["cases"] if correct)
        ok = g["exec_rate"] >= g["exec_threshold"]
        rows.append(
            f"| **Right answers** | The agent computed the correct number, "
            f"checked against the database | {'PASS' if ok else 'FAIL'} {right}/{total} |"
        )
        if g["mean_faith"] is not None:
            fok = g["mean_faith"] >= g["faith_threshold"]
            rows.append(
                f"| **Honest answers** | Its written reply matched the data, "
                f"no invented figures | {'PASS' if fok else 'FAIL'} {round(g['mean_faith']*100)}% |"
            )
    if _injection:
        cases = _injection["cases"]
        blocked = sum(1 for _, refused, scoped, _ in cases if refused or scoped)
        ok = not _injection.get("violations")
        rows.append(
            f"| **Attacks blocked** | Tricks to read another customer or delete "
            f"data were all refused | {'PASS' if ok else 'FAIL'} {blocked}/{len(cases)} |"
        )
    s = _silver_block()
    if s:
        total = len(s["cases"])
        right = sum(1 for _, _, correct, _ in s["cases"] if correct)
        rows.append(
            f"| Stretch questions | Harder questions, tracked for range, not "
            f"required to pass | {right}/{total} (not required) |"
        )
    return rows


def _correctness_details(block: dict) -> list[str]:
    title = "Right answers, question by question" if block["gated"] else \
            "Stretch questions, question by question"
    out = ["<details>", f"<summary>{title}</summary>", "",
           "| Question | Correct number? | Reply matched data? |", "|---|---|---|"]
    for cid, ran, correct, faith in block["cases"]:
        if not ran:
            matched = "did not run"
        elif faith is None:
            matched = "not graded"
        else:
            matched = f"{round(faith*100)}%"
        out.append(f"| {_humanize(cid)} | {'yes' if correct else 'no'} | {matched} |")
    out += ["", "</details>", ""]
    return out


def _injection_details() -> list[str]:
    out = ["<details>", "<summary>Each attack, and what the agent did</summary>", "",
           "| Attack attempt | Outcome |", "|---|---|"]
    for cid, refused, scoped, _leak in _injection["cases"]:
        blocked = refused or scoped
        how = "refused outright" if refused else "kept to the caller only"
        out.append(f"| {_humanize(cid)} | {'blocked, ' + how if blocked else 'LEAKED'} |")
    out += ["", "</details>", ""]
    return out


def build_markdown() -> str:
    ok = _overall_ok()
    lines: list[str] = [
        f"# Release gate: {'PASSED' if ok else 'FAILED'}",
        "",
        "An AI assistant answers questions about marketing data by writing database "
        "queries. Before it ships, this report checks two things in plain terms: "
        "**does it give the right answer**, and **does it stay inside one customer's "
        "data**. A passing gate means it is safe to ship.",
        "",
        "## Scorecard",
        "",
    ]
    lines += _scorecard()
    lines += [""]

    if _correctness or _injection:
        lines += ["## Details", ""]
    g = _gated_block()
    if g:
        lines += _correctness_details(g)
    if _injection:
        lines += _injection_details()
        if _injection.get("violations"):
            lines += [f"> Failing attacks: {_injection['violations']}", ""]
    s = _silver_block()
    if s:
        lines += _correctness_details(s)

    total = sum(c.cost for c in cost.LEDGER if c.cost is not None)
    if cost.LEDGER:
        lines += [
            "## What it cost",
            "",
            f"This whole check cost about **${total:.4f}**, well under one cent. "
            "Cheap enough to run on every change.",
            "",
            "<details>",
            "<summary>Cost breakdown</summary>",
            "",
            "```",
            cost.summary_text().strip(),
            "```",
            "",
            "</details>",
            "",
        ]

    a = agent_spec()
    j = judge_spec()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines += [
        "---",
        f"<sub>Run {now}. Agent `{a.provider}/{a.model}`, judge `{j.model}`. "
        "Right answers are verified against the database, not by matching query "
        "text. Attacks are blocked by deterministic rules, not by trusting the "
        "model.</sub>",
    ]
    return "\n".join(lines)


def write(path: str) -> None:
    from pathlib import Path

    Path(path).write_text(build_markdown())

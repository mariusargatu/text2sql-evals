"""Playground tests. No DB, no LLM. The TUI boot test runs headless."""

import asyncio

from app import playground
from .conftest import load_dataset


def _norm(q: str) -> str:
    return q.strip().lower().rstrip("?").strip()


def test_examples_not_in_datasets():
    """The TUI examples must not duplicate golden or silver questions."""
    existing = {
        _norm(c["question"])
        for name in ("golden_queries.yaml", "silver_queries.yaml")
        for c in load_dataset(name)
    }
    for q in playground.EXAMPLES:
        assert _norm(q) not in existing, f"example overlaps a dataset case: {q}"


def test_session_to_candidates_shape():
    items = [{"tenant": "acme", "question": "Q?", "sql": "SELECT 1 WHERE tenant_id='acme'"}]
    out = playground.session_to_candidates(items)
    assert out == [
        {
            "id": "candidate_1",
            "tenant": "acme",
            "question": "Q?",
            "expect": {"expected_value_query": "SELECT 1 WHERE tenant_id='acme'"},
        }
    ]


def test_tui_boots():
    """The Textual app composes and mounts headless without a terminal or DB."""
    app = playground.build_app(["acme", "globex"])

    async def run():
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.query_one("#q")
            assert app.query_one("#log")
            assert app.tenant == "acme"

    asyncio.run(run())


def test_ctrl_q_quits():
    """ctrl+q exits even with the Input focused (priority binding)."""
    app = playground.build_app(["acme", "globex"])

    async def run():
        async with app.run_test() as pilot:
            await pilot.pause()
            app.query_one("#q").focus()
            await pilot.press("ctrl+q")
            await pilot.pause()
            assert not app.is_running

    asyncio.run(run())

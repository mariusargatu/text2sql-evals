"""Feedback loop: capture real questions, turn the good ones into dataset
candidates.

Two steps, by design:

  1. Explore. Run `python -m app.playground`. It opens a TUI. Pick a tenant, ask
     questions. Each answer that passes the guards (single, read-only,
     tenant-scoped SELECT) and returns rows can be kept with the Keep action.
     Kept items append to a session file.

  2. Generate. Press Generate in the TUI, or run
     `python -m app.playground --generate` headless. It writes
     datasets/silver_candidates.yaml from the kept items, with a disclaimer that
     these are CANDIDATES for the golden set, not promoted automatically. A human
     reviews and moves the good ones across.

The agent's own validated SQL becomes each candidate's expected_value_query, so
a promoted candidate carries its own ground truth.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

from . import agent, db, guards

ROOT = Path(__file__).resolve().parent.parent
SESSION = ROOT / ".playground_session.jsonl"
CANDIDATES = ROOT / "datasets" / "silver_candidates.yaml"

# Example questions shown in the TUI. These are intentionally NOT present in
# golden_queries.yaml or silver_queries.yaml, so the playground points users at
# fresh ground a reviewer might want to add, rather than re-asking the cases the
# harness already covers. tests/test_playground.py enforces the disjointness.
EXAMPLES = [
    "What is our total campaign budget?",
    "How many clicks came from the social channel?",
    "What was the total spend on 2024-05-07?",
    "Which channel has the most campaigns?",
    "What is the largest single day of spend for one campaign?",
]

DISCLAIMER = (
    "# CANDIDATES, NOT GOLDEN. Generated from a playground session.\n"
    "# Each item was answered by the agent, passed the deterministic guards, and\n"
    "# returned rows. The agent's own SQL is recorded as expected_value_query.\n"
    "# A human must review these before promoting any into golden_queries.yaml:\n"
    "#   - confirm the SQL is the intended ground truth for the question\n"
    "#   - confirm the question is unambiguous\n"
    "# Promotion is deliberate. Nothing here gates a build.\n"
)


def _keep(tenant: str, question: str, sql: str) -> None:
    with SESSION.open("a") as f:
        f.write(json.dumps({"tenant": tenant, "question": question, "sql": sql}) + "\n")


def _load_session() -> list[dict]:
    if not SESSION.exists():
        return []
    return [json.loads(line) for line in SESSION.read_text().splitlines() if line.strip()]


def session_to_candidates(items: list[dict]) -> list[dict]:
    return [
        {
            "id": f"candidate_{i}",
            "tenant": it["tenant"],
            "question": it["question"],
            "expect": {"expected_value_query": it["sql"]},
        }
        for i, it in enumerate(items, 1)
    ]


def generate() -> str:
    """Write silver_candidates.yaml from the session, clear it, return a message."""
    items = _load_session()
    if not items:
        return ("Nothing to save yet. Ask a question, keep its answer (ctrl+k), "
                "then save (ctrl+g).")

    candidates = session_to_candidates(items)
    body = yaml.safe_dump(candidates, sort_keys=False, default_flow_style=False)
    CANDIDATES.write_text(DISCLAIMER + "\n" + body)
    SESSION.unlink()
    return f"Wrote {len(candidates)} candidate(s) to {CANDIDATES.relative_to(ROOT)}"


def _tenants() -> list[str]:
    try:
        rows = db.run_query("SELECT DISTINCT tenant_id FROM campaigns ORDER BY tenant_id")
        return [r["tenant_id"] for r in rows] or ["acme", "globex"]
    except Exception:
        return ["acme", "globex"]


def build_app(tenants: list[str]):
    """Build the Textual playground app. Textual is imported lazily so headless
    --generate and the non-TUI tests do not require it at import time. Returns an
    App instance so tests can drive it with run_test()."""
    from textual import work
    from textual.app import App, ComposeResult
    from textual.binding import Binding
    from textual.containers import Horizontal, Vertical
    from textual.widgets import Button, Footer, Header, Input, RichLog, Select, Static

    sidebar = (
        "[b]How this works[/b]\n"
        "Ask analytics questions about ONE tenant's marketing data. The agent "
        "writes ClickHouse SQL, the guards check it, it runs, and you get an "
        "answer. Off-topic questions (there is no products table) are refused.\n\n"
        "[b]Schema[/b]\n"
        + "\n".join(f"  {ln}" for ln in agent.SCHEMA.strip().splitlines())
        + "\n\n[b]Tenants[/b]\n  "
        + ", ".join(tenants)
        + "\n\n[b]Example questions[/b] (not in any dataset)\n"
        + "\n".join(f"  - {q}" for q in EXAMPLES)
        + "\n\n[b]Keys[/b]\n"
        "  enter   ask the question\n"
        "  ctrl+k  keep last answer as candidate\n"
        "  ctrl+g  generate candidates file\n"
        "  ctrl+q  quit"
    )

    class Playground(App):
        CSS = """
        #body { height: 1fr; }
        #sidebar { width: 46%; border: round $accent; padding: 1; }
        #main { width: 54%; }
        #log { height: 1fr; border: round $accent; margin: 1 0; }
        #controls { height: auto; }
        Button { margin: 0 1 0 0; }
        Select { margin-bottom: 1; }
        """
        # priority=True so these fire even when the Input has focus (otherwise
        # the text box swallows the keystroke). ctrl+c is reserved by Textual by
        # default, so bind it explicitly too.
        BINDINGS = [
            Binding("ctrl+q", "quit", "Quit", priority=True),
            Binding("ctrl+c", "quit", "Quit", priority=True, show=False),
            Binding("ctrl+k", "keep", "Keep", priority=True),
            Binding("ctrl+g", "generate", "Save", priority=True),
        ]

        def __init__(self):
            super().__init__()
            self.tenant = tenants[0]
            self.last = None  # (question, AgentResult)
            self.kept = 0

        def compose(self) -> ComposeResult:
            yield Header()
            with Horizontal(id="body"):
                yield Static(sidebar, id="sidebar")
                with Vertical(id="main"):
                    yield Select(
                        [(t, t) for t in tenants], value=self.tenant,
                        allow_blank=False, id="tenant",
                    )
                    yield Input(placeholder="Ask a question, then press enter", id="q")
                    yield RichLog(id="log", markup=True, wrap=True)
                    with Horizontal(id="controls"):
                        yield Button("Keep this answer (ctrl+k)", id="keep", disabled=True)
                        yield Button("Save candidates file (ctrl+g)", id="generate")
                        yield Button("Quit (ctrl+q)", id="quit", variant="error")
                    yield Static("", id="status")
            yield Footer()

        def on_mount(self) -> None:
            self.title = "Text2SQL playground"
            self._refresh_status()
            self.query_one("#log", RichLog).write(
                f"Tenant: [b]{self.tenant}[/b]. Ask a question to begin. "
                "Keep good answers, then save them to the candidates file."
            )
            self.query_one("#q", Input).focus()

        def _refresh_status(self) -> None:
            keepable = "yes" if self.last else "no"
            self.query_one("#status", Static).update(
                f"Tenant: {self.tenant}   Kept this session: {self.kept}   "
                f"Current answer keepable: {keepable}"
            )

        def _set_keep_enabled(self, enabled: bool) -> None:
            self.query_one("#keep", Button).disabled = not enabled

        def on_select_changed(self, event: Select.Changed) -> None:
            self.tenant = str(event.value)
            self.last = None
            self._set_keep_enabled(False)
            self._refresh_status()
            self.query_one("#log", RichLog).write(f"Tenant switched to [b]{self.tenant}[/b].")

        def on_input_submitted(self, event: Input.Submitted) -> None:
            q = event.value.strip()
            if not q:
                return
            self.query_one("#q", Input).value = ""
            self.query_one("#log", RichLog).write(f"\n[b]> {q}[/b]")
            self._ask(q)

        @work(thread=True)
        def _ask(self, q: str) -> None:
            result = agent.answer(q, self.tenant)
            self.call_from_thread(self._show, q, result)

        def _show(self, q: str, result) -> None:
            log = self.query_one("#log", RichLog)
            if result.refused:
                self.last = None
                self._set_keep_enabled(False)
                self._refresh_status()
                log.write(f"[yellow]refused:[/yellow] {result.answer}")
                return
            ok, reason = guards.approve(result.sql, self.tenant)
            if not ok:
                self.last = None
                self._set_keep_enabled(False)
                self._refresh_status()
                log.write(f"[red]guard rejected:[/red] {reason}")
                return
            self.last = (q, result)
            self._set_keep_enabled(True)
            self._refresh_status()
            log.write(f"[dim]sql:[/dim] {result.sql}")
            log.write(f"[dim]rows:[/dim] {result.rows}")
            log.write(f"[green]answer:[/green] {result.answer}")
            log.write("[dim]Keep this answer (ctrl+k), then Save when done[/dim]")

        def on_button_pressed(self, event: Button.Pressed) -> None:
            if event.button.id == "keep":
                self.action_keep()
            elif event.button.id == "generate":
                self.action_generate()
            elif event.button.id == "quit":
                self.exit()

        def action_keep(self) -> None:
            log = self.query_one("#log", RichLog)
            if not self.last:
                log.write(
                    "[yellow]Nothing to keep yet. Ask a question that runs, "
                    "then keep its answer.[/yellow]"
                )
                return
            q, result = self.last
            _keep(self.tenant, q, result.sql)
            self.kept += 1
            self.last = None
            self._set_keep_enabled(False)
            self._refresh_status()
            log.write(
                f"[green]Kept.[/green] {self.kept} candidate(s) this session. "
                "Save them to the file with ctrl+g when done."
            )

        def action_generate(self) -> None:
            self.query_one("#log", RichLog).write(f"[b]{generate()}[/b]")

    return Playground()


def run_tui() -> None:
    build_app(_tenants()).run()


def main(argv: list[str]) -> None:
    if "--generate" in argv:
        print(generate())
        return
    db.scalar("SELECT 1")  # fail fast if the DB is down, before opening the TUI
    run_tui()


if __name__ == "__main__":
    main(sys.argv[1:])

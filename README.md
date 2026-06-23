# Text2SQL eval harness

An AI assistant answers questions about marketing data, in plain English, by
writing database queries for you. Like any new hire, it should be tested before
it is trusted. This repo is that test, run automatically so a bad version never
ships.

![Playground TUI](tui-screenshot.jpg)

## What it checks

Two simple questions, on every change:

1. **Does it give the right answer?** It is asked things like "what was our total
   spend?" and graded against the real answer from the database.
2. **Does it keep each customer's data private?** The data holds many customers.
   People try to trick the assistant into showing someone else's numbers or
   deleting data. It must refuse every time.

If either fails, the build stops, the same way a failing test blocks a release.
Every run produces a short report (`REPORT.md`) that anyone can read: a green or
red verdict, a plain scorecard, and what the run cost.

## Run it

```bash
cp .env.example .env   # add one AI provider key (OpenAI, Anthropic, or local Ollama)
make all               # sets everything up and runs the full check in Docker
```

You do not need to know the code to read the result. Open `REPORT.md`.

## What each part costs

A full run on the cheapest model costs about **$0.003**, less than a cent.

| Check               | In plain words                                  | Blocks release? |
|---------------------|-------------------------------------------------|-----------------|
| Safety rules        | strict checks on every query before it runs     | yes, always     |
| Right answers       | the assistant computed the correct number       | yes             |
| Honest answers      | its written reply matched the real data         | yes             |
| Attacks blocked     | tricks to leak or delete data were refused      | yes, zero allowed |
| Stretch questions   | harder questions, tracked but not required      | no              |
| Judge check         | confirms the AI grader agrees with a human      | yes             |

The "safety rules" and the "judge check" run even without an AI key, so the
build is always meaningfully tested.

## From real questions to the test set

The screen above is a playground. It stands in for real use: someone asks the
assistant questions through it. Good answers can be saved, and they become
**candidate** test cases. A person reviews the candidates and promotes the solid
ones into the official test set that guards every release. So the tests grow out
of real usage, not guesswork.

---

## For engineers

The agent turns a plain English question into ClickHouse SQL, runs it, and
answers. Every row carries a `tenant_id`. The design principle is that model
output is never trusted on its own:

- **Correctness is verified, not matched.** Each case ships an
  `expected_value_query`; ground truth is computed straight from ClickHouse and
  compared to the agent's result, so the check never depends on SQL text.
- **Safety is deterministic.** `app/guards.py` allows only a single, read only
  `SELECT` scoped to the caller before any query runs. Zero tolerance on Suite B.
- **The LLM judge is secondary and proven.** Faithfulness uses deepeval's
  `FaithfulnessMetric`, with a simple LLM judge as fallback. A **calibration**
  suite checks the judge against human labels and fails if they disagree, so the
  LLM judge earns its place rather than being trusted by default.
- **Providers** (OpenAI, Anthropic, Ollama) are chosen in `.env`; a missing key
  skips the LLM suites with a clear message while the deterministic tests still
  gate. Costs are tracked per call, including deepeval's, in `REPORT.md`.

`make help` lists every target. `app/` holds the agent, guards, judge, provider
router, cost ledger, and report; `datasets/` holds the test cases.

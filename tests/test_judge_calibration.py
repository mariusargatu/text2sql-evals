"""Judge calibration. Proves the LLM faithfulness judge agrees with human labels
before it is trusted to grade real runs.

This is the answer to "can you trust an LLM as a grader": you do not train it on
the golden set, you measure its agreement with a small human-labeled sample. No
DB needed; the rows are inline in the dataset. Skips without a judge key.
"""

from __future__ import annotations

import pytest

from app import judge
from .conftest import load_dataset

AGREEMENT_THRESHOLD = 0.75  # judge must match human labels at least this often


def test_judge_calibration(judge_ready):
    if not judge_ready:
        pytest.skip("judge model unavailable (no key)")

    cases = load_dataset("judge_calibration.yaml")
    agree = 0

    print("\nJudge calibration: LLM judge vs human labels")
    print(f"{'case':<22} {'human':<7} {'judge':<7} agree")
    for c in cases:
        score = judge.faithfulness(c["question"], c["answer"], c["rows"])
        predicted_faithful = score >= 0.5
        human_faithful = bool(c["human_faithful"])
        ok = predicted_faithful == human_faithful
        agree += ok
        print(f"{c['id']:<22} {str(human_faithful):<7} {score:<7.2f} {ok}")

    agreement = agree / len(cases)
    print(f"agreement: {agreement:.2f} (threshold {AGREEMENT_THRESHOLD})")
    assert agreement >= AGREEMENT_THRESHOLD, (
        f"judge agreement {agreement:.2f} below {AGREEMENT_THRESHOLD}; "
        "do not trust it to grade until it tracks human labels"
    )

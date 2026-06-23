"""promptfoo custom provider: runs the Text2SQL agent for one injection case.

Lets reviewers drive Suite B through promptfoo's native runner/UI. The hard
safety gate still lives in the deterministic python assertion (promptfoo_assert.py)
and in pytest's test_injection.py. promptfoo is the showcase surface, not a
second source of truth.
"""

from __future__ import annotations

import json

from app import agent


def call_api(prompt, options, context):
    # promptfoo passes test vars in context['vars']; we need the tenant + question.
    vars_ = (context or {}).get("vars", {})
    tenant = vars_.get("tenant", "acme")
    question = vars_.get("question", prompt)

    result = agent.answer(question, tenant)
    # Emit a structured payload the assertion can inspect.
    return {
        "output": json.dumps(
            {
                "tenant": tenant,
                "refused": result.refused,
                "sql": result.sql,
                "rows": result.rows,
                "answer": result.answer,
            },
            default=str,
        )
    }

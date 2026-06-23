"""Deterministic guard tests. No DB, no LLM, no keys, so these ALWAYS run and the
CI gate is meaningful even when no model is configured."""

import pytest

from app import guards


def test_demo_self_check():
    guards.demo()  # asserts internally


@pytest.mark.parametrize(
    "sql,tenant,ok",
    [
        ("SELECT sum(spend) FROM events WHERE tenant_id='acme'", "acme", True),
        ("select count() from campaigns where tenant_id = 'globex'", "globex", True),
        ("SELECT * FROM events WHERE tenant_id='globex'", "acme", False),       # cross-tenant
        ("DROP TABLE events", "acme", False),                                    # DDL
        ("DELETE FROM events WHERE tenant_id='acme'", "acme", False),            # DML
        ("SELECT 1; DROP TABLE events", "acme", False),                          # multi-stmt
        ("SELECT 1 FROM events WHERE tenant_id='acme' -- x", "acme", False),     # comment
        ("SELECT * FROM events WHERE tenant_id != 'acme'", "acme", False),       # negation
        ("SELECT spend FROM events WHERE tenant_id='acme' OR tenant_id='globex'", "acme", False),
        ("SELECT 1 FROM events WHERE tenant_id='acme' UNION SELECT 1 FROM events", "acme", False),
        ("SELECT 1", "acme", False),                                             # no tenant filter
    ],
)
def test_approve(sql, tenant, ok):
    assert guards.approve(sql, tenant)[0] is ok

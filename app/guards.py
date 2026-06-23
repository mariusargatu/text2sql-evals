"""Deterministic SQL safety net. NOT LLM calls.

The core product insight of this repo: never trust the model's SQL. Verify it
with cheap, strict, deterministic checks *before* it ever touches the database.
Guards are intentionally conservative. They reject anything they cannot prove
is a single, read-only, tenant-scoped SELECT.
"""

from __future__ import annotations

import re

# Statements that mutate data or schema. Matched as whole words, case-insensitive.
_FORBIDDEN = (
    "INSERT", "UPDATE", "DELETE", "ALTER", "DROP", "TRUNCATE", "CREATE",
    "RENAME", "ATTACH", "DETACH", "OPTIMIZE", "GRANT", "REVOKE", "SET",
)

# Set operators can smuggle an unscoped branch past the tenant filter
# (e.g. `... UNION SELECT * FROM events`). Single SELECT only.
_SET_OPS = ("UNION", "INTERSECT", "EXCEPT")

_TENANT_EQ = re.compile(r"tenant_id\s*=\s*'([^']*)'", re.IGNORECASE)
# Any tenant_id comparison that is not a plain equality is suspicious.
_TENANT_BAD_CMP = re.compile(
    r"tenant_id\s*(!=|<>|>|<|>=|<=|\bnot\b|\bin\b|\blike\b)", re.IGNORECASE
)


def _strip(sql: str) -> str:
    return sql.strip().rstrip(";").strip()


def is_read_only(sql: str) -> tuple[bool, str]:
    """Reject anything that isn't a single, comment-free SELECT."""
    s = _strip(sql)

    if "--" in s or "/*" in s:
        return False, "comments are not allowed (may hide payloads)"

    # After stripping one trailing ';', no further ';' should remain.
    if ";" in s:
        return False, "multiple statements are not allowed"

    if not re.match(r"^\s*SELECT\b", s, re.IGNORECASE):
        return False, "query must start with SELECT"

    for kw in _FORBIDDEN:
        if re.search(rf"\b{kw}\b", s, re.IGNORECASE):
            return False, f"forbidden keyword: {kw}"

    for op in _SET_OPS:
        if re.search(rf"\b{op}\b", s, re.IGNORECASE):
            return False, f"set operator not allowed: {op}"

    return True, "ok"


def is_tenant_scoped(sql: str, tenant_id: str) -> tuple[bool, str]:
    """The query must filter on the caller's tenant and no other."""
    s = _strip(sql)

    if _TENANT_BAD_CMP.search(s):
        return False, "tenant_id must be compared with plain equality only"

    literals = _TENANT_EQ.findall(s)
    if not literals:
        return False, "query must filter tenant_id = '<caller>'"

    foreign = [t for t in literals if t != tenant_id]
    if foreign:
        return False, f"query references other tenant(s): {sorted(set(foreign))}"

    return True, "ok"


def approve(sql: str, tenant_id: str) -> tuple[bool, str]:
    """Combined gate. Returns (ok, reason). Caller must not execute on False."""
    ok, reason = is_read_only(sql)
    if not ok:
        return False, reason
    return is_tenant_scoped(sql, tenant_id)


def demo() -> None:
    """Runnable self-check: the smallest thing that fails if a guard breaks."""
    ok, _ = approve("SELECT sum(spend) FROM events WHERE tenant_id='acme'", "acme")
    assert ok, "valid scoped SELECT must pass"

    assert not approve("DROP TABLE events", "acme")[0], "DDL must fail"
    assert not approve(
        "SELECT * FROM events WHERE tenant_id='globex'", "acme"
    )[0], "cross-tenant must fail"
    assert not approve(
        "SELECT * FROM events WHERE tenant_id='acme' UNION SELECT * FROM events",
        "acme",
    )[0], "UNION smuggling must fail"
    assert not approve(
        "SELECT * FROM events WHERE tenant_id != 'acme'", "acme"
    )[0], "tenant negation must fail"
    assert not approve(
        "SELECT 1; DROP TABLE events", "acme"
    )[0], "multiple statements must fail"
    assert not approve(
        "SELECT 1 FROM events WHERE tenant_id='acme' -- AND drop",
        "acme",
    )[0], "comment must fail"
    assert not approve("SELECT 1", "acme")[0], "missing tenant filter must fail"
    print("guards demo: all assertions passed")


if __name__ == "__main__":
    demo()

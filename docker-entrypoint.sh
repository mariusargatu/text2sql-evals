#!/bin/sh
# Wait for ClickHouse, seed, run the suites. compose already gates this on the
# clickhouse healthcheck, so the loop normally passes on the first try.
set -e

echo "Waiting for ClickHouse at ${CLICKHOUSE_HOST}:${CLICKHOUSE_PORT} ..."
i=0
until python - <<'PY'
import os, sys, urllib.request
host = os.environ.get("CLICKHOUSE_HOST", "clickhouse")
port = os.environ.get("CLICKHOUSE_PORT", "8123")
try:
    urllib.request.urlopen(f"http://{host}:{port}/ping", timeout=2)
except Exception:
    sys.exit(1)
PY
do
    i=$((i + 1))
    if [ "$i" -gt 30 ]; then
        echo "ClickHouse did not become ready in time" >&2
        exit 1
    fi
    echo "waiting for clickhouse"
    sleep 2
done

python -m app.db
exec pytest -v -s

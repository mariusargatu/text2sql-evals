# Test-runner image for the all-in-one compose profile. Astral's image bundles
# Python + uv and ships from ghcr, which avoids a flaky docker.io pull of the
# base image. The container waits for ClickHouse, seeds it, and runs the suites.
FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim

WORKDIR /app

# Stream stdout live instead of block-buffering it (so progress shows in
# `docker compose` logs rather than appearing all at once at the end).
ENV PYTHONUNBUFFERED=1
# deepeval: no telemetry phone-home during eval runs.
ENV DEEPEVAL_TELEMETRY_OPT_OUT=YES

# Copy the source, then install. Editable needs the package dir present, and the
# runtime bind-mount (./:/app) maps the host code over this anyway.
COPY . .
RUN uv pip install --system -e .

# Wait for ClickHouse, seed, then run the suites.
CMD ["sh", "/app/docker-entrypoint.sh"]

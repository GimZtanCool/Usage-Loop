FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/root/.local/bin:/usr/local/bin:/usr/bin:/bin"

RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends curl ca-certificates git nodejs npm \
    && rm -rf /var/lib/apt/lists/* \
    && npm install -g @openai/codex \
    && curl -fsSL https://antigravity.google/cli/install.sh | bash

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps .

# Run tick every 60 seconds using the user-mounted config.toml
ENTRYPOINT ["/bin/sh", "-c", "while true; do windowshift tick --config /config/config.toml; sleep 60; done"]

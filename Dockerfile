FROM python:3.12-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt uv sync --system-certs --frozen --no-dev && useradd --create-home twiggy
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY --chown=twiggy:twiggy . /app/src/
WORKDIR /app/src
USER twiggy
CMD ["sh","start.sh","api"]

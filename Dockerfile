FROM python:3.13-slim-bookworm AS deps
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.11.7 && uv sync --frozen --no-dev --no-install-project --no-cache

FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --uid 10001 --create-home trader && mkdir data && chown trader:trader data
COPY --from=deps /app/.venv .venv
COPY cryptrading/ cryptrading/
COPY examples/demo.jsonl examples/demo.jsonl
COPY ai.toml config.toml ./
COPY scripts/kraken_archive.py scripts/initialize.py scripts/
COPY scripts/container.py /app/container.py
USER trader
ENTRYPOINT ["python", "/app/container.py"]
CMD ["python", "-m", "cryptrading", "dashboard", "--container", "--port", "8766"]

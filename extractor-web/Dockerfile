FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock ./
ENV UV_LINK_MODE=copy
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

COPY app ./app

ENV PATH="/app/.venv/bin:$PATH"

# Sin privilegios: es el unico servicio que habla con internet en nombre del
# usuario, y si algo se colara no deberia poder hacer nada como root.
RUN useradd --create-home --uid 10001 extractor
USER extractor

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8090"]

# Base images are pinned by digest, so a rebuild cannot silently pick up different content. To update one,
# change tag and digest together (docker buildx imagetools inspect <image:tag>).
ARG PYTHON_IMAGE=python:3.13.18-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7

FROM ${PYTHON_IMAGE} AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.6@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /build
# Dependencies first so this layer is cached until pyproject/uv.lock change.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM ${PYTHON_IMAGE} AS styles
# Builds the stylesheet with the pinned, checksum-verified Tailwind binary. Nothing else is kept.
WORKDIR /build
COPY scripts/tailwind.py ./scripts/
COPY styles ./styles
COPY app/templates ./app/templates
RUN python scripts/tailwind.py

FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --no-create-home app
COPY --from=builder /opt/venv /opt/venv
# Production is the default, so a deployment cannot forget it; compose.dev.yml overrides it.
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 APP_ENV=production
WORKDIR /srv/app
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
COPY content ./content
COPY --from=styles /build/assets ./assets
# The media volume takes this directory's owner when it is first used.
RUN mkdir media && chown app:app media
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]
# 172.30.0.2 is Caddy's fixed address on the shared `web` network (infra ADR 0004).
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "172.30.0.2", "--no-server-header"]

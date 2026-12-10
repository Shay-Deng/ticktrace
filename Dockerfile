# TickTrace 应用镜像：采集器、Airflow 任务共用的命令行（design §6、plan M2）
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"
WORKDIR /app

# 先只装依赖，源码变化时可以复用这一层缓存
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev

ENV TICKTRACE_DATA=/app/data
ENTRYPOINT ["ticktrace"]

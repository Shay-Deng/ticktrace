# Airflow 镜像：官方 3.4.0 镜像 + 独立虚拟环境里的 ticktrace 命令行（design §6.6）
# ticktrace 装在 /opt/ticktrace/venv，不与 Airflow 自身依赖混装；DAG 里的任务只调用这个命令行。
FROM apache/airflow:3.4.0-python3.12

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/ticktrace/venv UV_CACHE_DIR=/tmp/.cache/uv

USER root
RUN mkdir -p /opt/ticktrace && chown airflow:0 /opt/ticktrace
USER airflow
WORKDIR /opt/ticktrace

# 先只装依赖，源码变化时复用这一层缓存；解释器用镜像自带的 Python 3.12
COPY --chown=airflow:0 pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --python /usr/python/bin/python3.12
COPY --chown=airflow:0 src ./src
RUN uv sync --frozen --no-dev --python /usr/python/bin/python3.12
# 股票池与质量规则配置；命令按相对路径 config/ 读取，任务在 /opt/ticktrace 下执行
COPY --chown=airflow:0 config ./config

# 镜像内没有 .git，构建时传入代码版本，写进日报和结果文件
ARG GIT_COMMIT=unknown
ENV TICKTRACE_GIT_COMMIT=${GIT_COMMIT} \
    TICKTRACE_DATA=/opt/ticktrace/data \
    TICKTRACE_BIN=/opt/ticktrace/venv/bin/ticktrace
WORKDIR /opt/airflow

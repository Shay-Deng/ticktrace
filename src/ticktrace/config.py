"""运行配置。全部来自环境变量，方便 Docker、Airflow 和并行开发时各自覆盖。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True, slots=True)
class ClickHouseConfig:
    host: str = field(default_factory=lambda: _env("TICKTRACE_CH_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(_env("TICKTRACE_CH_PORT", "8123")))
    user: str = field(default_factory=lambda: _env("TICKTRACE_CH_USER", "ticktrace"))
    password: str = field(default_factory=lambda: _env("TICKTRACE_CH_PASSWORD", "ticktrace"))
    database: str = field(default_factory=lambda: _env("TICKTRACE_CH_DB", "ticktrace"))


@dataclass(frozen=True, slots=True)
class Paths:
    """数据目录。data/ 整体被 .gitignore 忽略；results/ 与 reports/ 进仓库。"""

    root: Path = field(default_factory=lambda: Path(_env("TICKTRACE_DATA", "data")).resolve())

    @property
    def raw(self) -> Path:
        return self.root / "raw"

    @property
    def state(self) -> Path:
        return self.root / "state"

    @property
    def runs(self) -> Path:
        return self.root / "runs"


@dataclass(frozen=True, slots=True)
class Settings:
    clickhouse: ClickHouseConfig = field(default_factory=ClickHouseConfig)
    paths: Paths = field(default_factory=Paths)
    trade_insts: tuple[str, ...] = field(
        default_factory=lambda: tuple(_env("TICKTRACE_TRADE_INSTS", "BTC-USDT,ETH-USDT").split(","))
    )
    book_insts: tuple[str, ...] = field(
        default_factory=lambda: tuple(_env("TICKTRACE_BOOK_INSTS", "BTC-USDT").split(","))
    )
    metrics_port: int = field(default_factory=lambda: int(_env("TICKTRACE_METRICS_PORT", "9108")))


def load() -> Settings:
    return Settings()

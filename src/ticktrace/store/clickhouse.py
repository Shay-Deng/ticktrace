"""ClickHouse 访问封装与表结构迁移（design §5.2）。

使用 clickhouse-connect 的同步客户端；异步场景通过 asyncio.to_thread 调用（design §6.1）。
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from importlib import resources
from typing import Any

import clickhouse_connect

from ticktrace.config import ClickHouseConfig

SCHEMA_PACKAGE = "ticktrace.store.schema"


def connect(cfg: ClickHouseConfig | None = None, *, database: str | None = None) -> Any:
    """创建同步客户端。database 为空时使用配置中的库。"""
    cfg = cfg or ClickHouseConfig()
    return clickhouse_connect.get_client(
        host=cfg.host,
        port=cfg.port,
        username=cfg.user,
        password=cfg.password,
        database=database if database is not None else cfg.database,
    )


def schema_files() -> list[tuple[str, str]]:
    """按文件名顺序返回 (文件名, SQL 文本)。"""
    root = resources.files(SCHEMA_PACKAGE)
    items = [(p.name, p.read_text(encoding="utf-8")) for p in root.iterdir() if p.name.endswith(".sql")]
    return sorted(items)


def split_statements(sql: str) -> list[str]:
    """按分号拆分语句，忽略 -- 注释行。表结构文件里不使用包含分号的字符串字面量。"""
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def migrate(cfg: ClickHouseConfig | None = None) -> list[str]:
    """创建库与表，记录已执行的文件和内容哈希。返回本次执行的文件名列表。

    已执行过但内容哈希变化的文件会报错，避免悄悄改动线上表结构；需要改表时新增迁移文件。
    """
    cfg = cfg or ClickHouseConfig()
    admin = connect(cfg, database="default")
    admin.command(f"CREATE DATABASE IF NOT EXISTS {cfg.database}")
    client = connect(cfg)
    client.command(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(name String, sha256 String, applied_at DateTime64(3, 'UTC') DEFAULT now64(3)) "
        "ENGINE = MergeTree ORDER BY name"
    )
    done = dict(client.query("SELECT name, sha256 FROM schema_migrations").result_rows)
    applied: list[str] = []
    for name, sql in schema_files():
        digest = hashlib.sha256(sql.encode()).hexdigest()
        if name in done:
            if done[name] != digest:
                raise RuntimeError(f"迁移文件 {name} 在执行后被修改，请新增迁移文件而不是改旧文件")
            continue
        for stmt in split_statements(sql):
            client.command(stmt)
        client.insert("schema_migrations", [[name, digest]], column_names=["name", "sha256"])
        applied.append(name)
    return applied


def list_tables(client: Any) -> list[str]:
    rows: Sequence[Sequence[Any]] = client.query(
        "SELECT name FROM system.tables WHERE database = currentDatabase() ORDER BY name"
    ).result_rows
    return [str(r[0]) for r in rows]

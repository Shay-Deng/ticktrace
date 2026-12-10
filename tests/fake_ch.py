"""单测用的 ClickHouse 客户端替身：按 SQL 子串返回预设结果，记录全部写入。

只用于测试编排逻辑（调用顺序、写入内容）；规则的 SQL 语义由集成测试在真实 ClickHouse 上验证。
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

Rows = list[tuple[Any, ...]]


@dataclass
class _Result:
    result_rows: Rows


@dataclass
class FakeClient:
    """routes：(SQL 子串, 结果行或按参数生成结果的函数)，按顺序匹配第一个。"""

    routes: list[tuple[str, Rows | Callable[[dict[str, Any]], Rows]]] = field(default_factory=list)
    inserts: dict[str, list[Sequence[Any]]] = field(default_factory=dict)
    queries: list[str] = field(default_factory=list)

    def _rows(self, sql: str, parameters: dict[str, Any] | None) -> Rows:
        self.queries.append(sql)
        for needle, value in self.routes:
            if needle in sql:
                return value(parameters or {}) if callable(value) else value
        raise AssertionError(f"没有为该 SQL 预设结果: {sql[:200]}")

    def query(self, sql: str, parameters: dict[str, Any] | None = None, settings: Any = None) -> _Result:
        return _Result(self._rows(sql, parameters))

    @contextmanager
    def query_row_block_stream(
        self, sql: str, parameters: dict[str, Any] | None = None
    ) -> Iterator[list[Rows]]:
        rows = self._rows(sql, parameters)
        # 分成两块，覆盖跨块读取
        half = len(rows) // 2
        yield [rows[:half], rows[half:]]

    def insert(self, table: str, data: Sequence[Sequence[Any]], column_names: Sequence[str]) -> None:
        self.inserts.setdefault(table, []).extend(data)

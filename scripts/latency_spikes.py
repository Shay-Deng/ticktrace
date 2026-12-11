"""只读执行 evals/oncall/latency_spikes.sql，结果写 results/m9/latency_spikes.json（design §10、§15.6）。

每条查询都带 readonly=2，只读正式库，不写任何表。

    uv run python scripts/latency_spikes.py
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from ticktrace.results import write_result
from ticktrace.store.clickhouse import connect

SQL_FILE = Path("evals/oncall/latency_spikes.sql")
OUT = Path("results/m9/latency_spikes.json")
DB = os.environ.get("TICKTRACE_PROD_DB", "ticktrace")
NAME_RE = re.compile(r"^-- name: (\w+)\s*$", re.MULTILINE)


def queries(text: str) -> dict[str, str]:
    """按 "-- name: 名字" 切分 SQL 文件；去掉注释行和结尾分号。"""
    parts = NAME_RE.split(text)
    out = {}
    for name, body in zip(parts[1::2], parts[2::2], strict=True):
        lines = [x for x in body.splitlines() if x.strip() and not x.lstrip().startswith("--")]
        out[name] = "\n".join(lines).strip().rstrip(";")
    return out


def main() -> int:
    client = connect(database=DB)
    results: dict[str, Any] = {}
    for name, sql in queries(SQL_FILE.read_text(encoding="utf-8")).items():
        r = client.query(sql, settings={"readonly": 2, "max_execution_time": 60})
        results[name] = {
            "sql": sql,
            "rows": [dict(zip(r.column_names, row, strict=True)) for row in r.result_rows],
        }
        print(f"{name}：{len(r.result_rows)} 行")
    write_result(OUT, __file__, {"sql_file": SQL_FILE.as_posix(), "results": results})
    print(f"→ {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

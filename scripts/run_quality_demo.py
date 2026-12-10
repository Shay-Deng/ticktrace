"""M3 演示：在真实数据上跑完 A 股入库、复权、全部质量规则，结果写入 results/m3/（design §6.5、§7）。

步骤（所有数字都由本脚本实测得出）：
1. `ashare ingest`：baostock 增量拉取（已入库的代码只拉新日期），记录请求数、重试数、失败数、耗时；
2. 幂等（G1）：把原始层全部 baostock 段再导入一次，比较导入前后 FINAL 行数和物理行数；
3. `ashare adjust`：重算复权价，与厂商复权价交叉验证，记录最大相对误差；
4. 从复权因子表列出送转股、配股事件（后复权因子单日涨幅 > 10%）；
5. OKX 官方日归档（默认 ATOM-USDT 2026-12-08）下载到原始层并导入 trades（source=archive），
   作为 trades 规则的真实数据；超过 8 位小数的值按 precision_loss 隔离；
6. 执行 config/quality.yaml 的全部启用规则：A 股表范围为 股票池起始日..最新交易日，
   trades / book_l1 为归档那一天。

用法：
    TICKTRACE_CH_PORT=18123 TICKTRACE_DATA=$PWD/data uv run python scripts/run_quality_demo.py
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import time
import zipfile
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from ticktrace.ashare.adjust import run_adjust
from ticktrace.ashare.fetch import BaostockFetcher
from ticktrace.ashare.ingest import GROUP_FACTOR, GROUP_K, batch_id_for, ingest, load_pool, reload_segments
from ticktrace.ashare.rawlog import append_manifest, read_manifest, sha256_file
from ticktrace.config import Paths
from ticktrace.core import PrecisionError, Source, from_scaled, row_version, to_scaled
from ticktrace.quality.config import Scope, load_rules
from ticktrace.quality.engine import run_rules
from ticktrace.quality.store import QuarantineRow, to_json, write_quarantine
from ticktrace.store.clickhouse import connect, migrate

OUT = Path("results/m3")
ARCHIVE_URL = "https://static.okx.com/cdn/okex/traderecords/trades/daily/{ymd}/{inst}-trades-{day}.zip"
TRADE_COLS = [
    "exchange",
    "inst_id",
    "trade_id",
    "price",
    "size",
    "side",
    "exch_ts",
    "recv_ts",
    "source",
    "batch_id",
    "conn_id",
    "raw_file",
    "raw_offset",
    "ver",
]


def git_commit() -> str:
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=True)
    return head.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "")


def table_counts(client: Any, codes: list[str]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    p = {"c": codes}
    for t in ("ashare_daily", "ashare_adj_factor"):
        w = "WHERE code IN {c:Array(String)}"
        final = client.query(f"SELECT count() FROM {t} FINAL {w}", parameters=p).result_rows[0][0]
        phys = client.query(f"SELECT count() FROM {t} {w}", parameters=p).result_rows[0][0]
        out[t] = {"final": int(final), "physical": int(phys)}
    return out


def bonus_events(client: Any, codes: list[str]) -> list[dict[str, Any]]:
    """后复权因子相对上一条记录上涨超过 10% 的除权日：送转股或配股。"""
    rows = client.query(
        "SELECT code, ex_date, back_factor, prev FROM ("
        " SELECT code, ex_date, back_factor,"
        "  lagInFrame(back_factor) OVER (PARTITION BY code ORDER BY ex_date"
        "   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS prev"
        " FROM ashare_adj_factor FINAL WHERE code IN {c:Array(String)})"
        " WHERE prev > 0 AND back_factor > prev * 1.1 AND ex_date >= '2020-01-01' ORDER BY code, ex_date",
        parameters={"c": codes},
    ).result_rows
    return [
        {"code": r[0], "ex_date": r[1].isoformat(), "ratio": str((r[2] / r[3]).quantize(Decimal("0.0001")))}
        for r in rows
    ]


def load_archive(client: Any, raw_root: Path, inst: str, day: date) -> dict[str, Any]:
    """下载 OKX 日归档到原始层（不解压）并导入 trades。主线的正式回补代码完成前的演示用导入。"""
    rel = f"okx/archive/trades/{inst}/{day.isoformat()}.zip"
    path = raw_root / rel
    downloaded = False
    url = ARCHIVE_URL.format(ymd=day.strftime("%Y%m%d"), inst=inst, day=day.isoformat())
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        resp = httpx.get(url, timeout=60.0)
        resp.raise_for_status()
        tmp = path.with_suffix(".zip.tmp")
        tmp.write_bytes(resp.content)
        tmp.rename(path)
        path.chmod(0o444)
        append_manifest(
            raw_root,
            {
                "path": rel,
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
                "kind": "blob",
                "url": url,
            },
        )
        downloaded = True
    recv_ns = int(path.stat().st_mtime * 1e9)
    with zipfile.ZipFile(path) as zf:
        (name,) = zf.namelist()
        data = zf.read(name)
    bid = batch_id_for(rel, 0, len(data))
    done = client.query(
        "SELECT count() FROM ingest_batches WHERE batch_id = {b:String}", parameters={"b": bid}
    ).result_rows[0][0]
    stats: dict[str, Any] = {
        "url": url,
        "raw_file": rel,
        "sha256": sha256_file(path),
        "downloaded": downloaded,
    }
    if done:
        stats["skipped_committed_batch"] = True
        return stats
    rows: list[list[Any]] = []
    bad: list[QuarantineRow] = []
    now = datetime.now(UTC)
    offset = 0
    lines = data.decode("utf-8").splitlines(keepends=True)
    header = lines[0]
    offset += len(header.encode())
    fields = next(csv.reader([header]))
    for line in lines[1:]:
        rec = dict(zip(fields, next(csv.reader([line])), strict=True))
        try:
            px, sz = to_scaled(rec["price"]), to_scaled(rec["size"])
        except PrecisionError as exc:
            key = to_json(
                {"exchange": "okx", "inst_id": rec["instrument_name"], "trade_id": int(rec["trade_id"])}
            )
            row_json = to_json({"raw_file": rel, "raw_offset": offset, "line": line.rstrip()})
            bad.append(
                QuarantineRow(
                    f"ingest-{bid}",
                    "ingest.precision_loss",
                    "error",
                    "trades",
                    bid,
                    key,
                    row_json,
                    str(exc),
                    now,
                )
            )
        else:
            ts = datetime.fromtimestamp(int(rec["created_time"]) / 1000, UTC)
            rows.append(
                [
                    "okx",
                    rec["instrument_name"],
                    int(rec["trade_id"]),
                    from_scaled(px),
                    from_scaled(sz),
                    rec["side"],
                    ts,
                    datetime.fromtimestamp(recv_ns / 1e9, UTC),
                    Source.ARCHIVE.value,
                    bid,
                    path.name,
                    rel,
                    offset,
                    row_version(Source.ARCHIVE, recv_ns),
                ]
            )
        offset += len(line.encode())
    client.insert("trades", rows, column_names=TRADE_COLS)
    write_quarantine(client, bad)
    client.insert(
        "ingest_batches",
        [[bid, "archive", "trades", rel, 0, len(data), len(rows), "committed"]],
        column_names=[
            "batch_id",
            "source",
            "target",
            "raw_file",
            "offset_from",
            "offset_to",
            "rows",
            "status",
        ],
    )
    stats.update({"csv_rows": len(lines) - 1, "inserted": len(rows), "precision_loss": len(bad)})
    return stats


def rule_table(rep: Any) -> list[dict[str, Any]]:
    return [
        {
            "rule": r.rule,
            "kind": r.kind,
            "table": r.target,
            "severity": r.severity,
            "scope": r.scope,
            "checked_rows": r.checked_rows,
            "failed_rows": r.failed_rows,
            "duration_ms": round(r.duration_ms, 1),
            "detail": json.loads(r.detail),
        }
        for r in rep.results
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-fetch", action="store_true", help="不访问 baostock，只用库中已有数据")
    ap.add_argument("--inst", default="ATOM-USDT")
    ap.add_argument("--archive-day", default="2026-12-08")
    args = ap.parse_args()
    migrate()
    client = connect()
    raw_root = Paths().raw
    pool = load_pool(Path("config/ashare.yaml"))
    # 只看股票池和归档交易对：同一个库里还有集成测试写入的随机代码和 2001 年的测试成交
    codes = list(pool.codes)
    started = datetime.now(UTC)
    result: dict[str, Any] = {"started_at": started.isoformat(), "git": git_commit()}

    # 1. 增量拉取
    if not args.skip_fetch:
        today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
        with BaostockFetcher() as fetcher:
            rep = ingest(client, fetcher, pool, raw_root, today)
        ing = asdict(rep)
        ing["segments"] = [asdict(s) for s in rep.segments]
        result["ingest"] = ing

    # 2. 幂等：原始层全部 baostock 段重新导入
    before = table_counts(client, codes)
    files = sorted(
        str(e["path"]) for e in read_manifest(raw_root) if str(e["path"]).startswith((GROUP_FACTOR, GROUP_K))
    )
    t0 = time.perf_counter()
    reloaded = reload_segments(client, raw_root, files)
    after = table_counts(client, codes)
    result["idempotency"] = {
        "raw_segments": len(files),
        "batches": sum(s.batches for s in reloaded.values()),
        "batches_skipped": sum(s.skipped for s in reloaded.values()),
        "rows_inserted": sum(s.inserted for s in reloaded.values()),
        "before": before,
        "after": after,
        "final_rows_unchanged": all(before[t]["final"] == after[t]["final"] for t in before),
        "seconds": round(time.perf_counter() - t0, 3),
    }

    # 3. 复权与交叉验证
    adj = run_adjust(client, codes)
    result["adjust"] = {
        **{k: v for k, v in asdict(adj).items() if not isinstance(v, Decimal)},
        "max_rel_err_qfq": str(adj.max_rel_err_qfq),
        "max_rel_err_hfq": str(adj.max_rel_err_hfq),
        "seconds": round(adj.seconds, 3),
    }
    result["bonus_events"] = bonus_events(client, codes)

    # 5. OKX 归档
    day = date.fromisoformat(args.archive_day)
    result["okx_archive"] = load_archive(client, raw_root, args.inst, day)

    # 6. 全部规则
    rules = load_rules(Path("config/quality.yaml"))
    ashare_rules = [r.name for r in rules if r.enabled and r.table.startswith("ashare")]
    market_rules = [r.name for r in rules if r.enabled and not r.table.startswith("ashare")]
    last = client.query(
        "SELECT max(trade_date) FROM ashare_daily FINAL WHERE code IN {c:Array(String)}",
        parameters={"c": codes},
    ).result_rows[0][0]
    rep_a = run_rules(client, rules, Scope(pool.start_date, last, pool.codes), ashare_rules)
    rep_m = run_rules(client, rules, Scope(day, day, (args.inst,)), market_rules)
    result["quality_runs"] = [
        {"run_id": rep_a.run_id, "scope": rep_a.scope, "quarantined": rep_a.quarantined},
        {"run_id": rep_m.run_id, "scope": rep_m.scope, "quarantined": rep_m.quarantined},
    ]
    result["rules"] = rule_table(rep_a) + rule_table(rep_m)
    result["finished_at"] = datetime.now(UTC).isoformat()
    result["seconds"] = round((datetime.now(UTC) - started) / timedelta(seconds=1), 1)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "quality_demo.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1, default=str) + "\n"
    )
    lines = [
        "# M3 质量演示实测结果",
        "",
        f"由 `scripts/run_quality_demo.py` 生成，{result['started_at']}，代码版本 `{result['git']}`。",
        "完整数据见同目录 `quality_demo.json`。",
        "",
        "| 规则 | 表 | 级别 | 范围 | 检查行数 | 不合格 | 耗时 ms |",
        "|---|---|---|---|---:|---:|---:|",
    ]
    for r in result["rules"]:
        lines.append(
            f"| {r['rule']} | {r['table']} | {r['severity']} | {r['scope']} | {r['checked_rows']} "
            f"| {r['failed_rows']} | {r['duration_ms']} |"
        )
    a = result["adjust"]
    lines += [
        "",
        f"复权交叉验证：{a['rows']} 行；前复权比较 {a['compared_qfq']} 行、"
        f"不一致 {a['mismatch_qfq']} 行、最大相对误差 {a['max_rel_err_qfq']}；"
        f"后复权比较 {a['compared_hfq']} 行、不一致 {a['mismatch_hfq']} 行、"
        f"最大相对误差 {a['max_rel_err_hfq']}；乘积舍入 {a['rounded']} 次；"
        f"无可用因子 {a['factor_missing']} 行。",
    ]
    (OUT / "quality_demo.md").write_text("\n".join(lines) + "\n")
    print((OUT / "quality_demo.md").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""每日报告：一个交易日（UTC+8）的对账、断档、订单簿校验、延迟、连接与数据质量（design §7.4、§10）。

报告写成 reports/daily/{日期}.md，同目录写同名 .json 保存全部原始数字，便于追溯。
所有数字都直接查询 ClickHouse 得出；没有数据的部分写"无数据"，不做估算。
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from ticktrace.ops.window_stats import window_stats
from ticktrace.results import git_state

CN_TZ = timezone(timedelta(hours=8))


def day_window(day: date) -> tuple[datetime, datetime]:
    """交易日对应的 UTC 时间窗 [当日 00:00, 次日 00:00)（UTC+8）。"""
    start = datetime.combine(day, time(0), CN_TZ).astimezone(UTC)
    return start, start + timedelta(days=1) - timedelta(milliseconds=1)


def _rows(client: Any, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    res = client.query(sql, parameters=params)
    return [dict(zip(res.column_names, r, strict=True)) for r in res.result_rows]


def collect(client: Any, day: date) -> dict[str, Any]:
    since, until = day_window(day)
    params = {"day": day, "a": since, "b": until}
    data: dict[str, Any] = {"day": day.isoformat(), "window_utc": [since.isoformat(), until.isoformat()]}
    data["reconcile"] = _rows(
        client,
        "SELECT inst_id, archive_count, db_count, ws_count, live_count,"
        " toString(archive_volume) AS archive_volume,"
        " toString(db_volume) AS db_volume, archive_first, archive_last, db_first, db_last, missing, extra,"
        " mismatched, missing_ranges, ws_completeness, live_completeness, completeness, passed, checked_at"
        " FROM reconcile_daily FINAL WHERE trade_date = {day:Date} ORDER BY inst_id",
        params,
    )
    data["trades_by_day"] = _rows(
        client,
        "SELECT inst_id, toString(source) AS source, count() AS rows FROM trades FINAL"
        " WHERE toDate(exch_ts, 'Asia/Shanghai') = {day:Date}"
        " GROUP BY inst_id, source ORDER BY inst_id, source",
        params,
    )
    data["quality"] = _rows(
        client,
        "SELECT rule, severity, target, sum(checked_rows) AS checked, sum(failed_rows) AS failed,"
        " min(passed) AS passed FROM dq_results WHERE position(scope, {d:String}) > 0"
        " GROUP BY rule, severity, target ORDER BY target, rule",
        {"d": day.isoformat()},
    )
    data["window"] = window_stats(client, since, until)
    return data


def _pct(x: float) -> str:
    return f"{x * 100:.4f}%"


def _ranges(text: str, limit: int = 10) -> str:
    info = json.loads(text) if text else {}
    ranges = info.get("ranges", [])
    shown = ", ".join(f"{a}" if a == b else f"{a}–{b}" for a, b in ranges[:limit])
    more = info.get("count", len(ranges)) - min(limit, len(ranges))
    return shown + (f" 等，另有 {more} 段" if more > 0 else "")


def render(data: dict[str, Any], generated_at: datetime, commit: str) -> str:
    day = data["day"]
    w = data["window"]
    out = [
        f"# TickTrace 日报 {day}",
        "",
        f"交易日按 UTC+8 自然日划分，对应 UTC 时间窗 {data['window_utc'][0]} 至 {data['window_utc'][1]}。",
        f"生成于 {generated_at.isoformat(timespec='seconds')}，代码版本 `{commit[:10]}`，"
        f"命令 `uv run ticktrace report daily --day {day}`。",
        "",
        "## 1 对账（G2，design §7.4）",
        "",
    ]
    rec = data["reconcile"]
    if not rec:
        out.append("无数据：OKX 当日归档尚未发布，或对账未运行。")
    else:
        out += [
            "| 交易对 | 归档笔数 | 仅 ws 完整率 | ws+REST 完整率 | 最终完整率 | 缺失 | 多余 | 字段不一致 "
            "| 首尾 ID 一致 | 成交量一致 | 结论 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|",
        ]
        for r in rec:
            ids_ok = (r["db_first"], r["db_last"]) == (r["archive_first"], r["archive_last"])
            vol_ok = r["db_volume"] == r["archive_volume"]
            out.append(
                f"| {r['inst_id']} | {r['archive_count']} | {_pct(r['ws_completeness'])} "
                f"| {_pct(r['live_completeness'])} | {_pct(r['completeness'])} "
                f"| {r['missing']} | {r['extra']} "
                f"| {r['mismatched']} | {'是' if ids_ok else '否'} | {'是' if vol_ok else '否'} "
                f"| {'通过' if r['passed'] else '未通过'} |"
            )
        out += ["", "实时链路缺失区间（tradeId，已由归档补齐）："]
        out += [f"- {r['inst_id']}：{_ranges(r['missing_ranges']) or '无'}" for r in rec]
    out += ["", "当日标准层成交按来源：", ""]
    out += [f"- {t['inst_id']} / {t['source']}：{t['rows']}" for t in data["trades_by_day"]] or ["- 无数据"]

    out += ["", "## 2 断档与回补（G2）", ""]
    out += [
        f"- {g['inst_id']} {g['status']}：{g['count']} 段，共 {g['missing_trades']} 笔，"
        f"最长回补 {g['max_fill_seconds']:.1f} 秒"
        for g in w["gaps"]
    ] or ["- 无断档"]

    out += ["", "## 3 订单簿校验（G3）", ""]
    for b in w["book_checks"]:
        rate = "无可比样本" if b["pass_rate_of_matched"] is None else _pct(b["pass_rate_of_matched"])
        out.append(
            f"- {b['inst_id']} {b['type']}：校验 {b['checks']} 次，通过 {b['passed']}，"
            f"未匹配到 seqId {b['unmatched']}，通过率（可比样本）{rate}"
        )
    if not w["book_checks"]:
        out.append("- 无数据")
    out += [f"- 重同步 {k}：{v} 次" for k, v in w["book_resyncs"].items()] or ["- 重同步：0 次"]

    out += ["", "## 4 采集延迟（本机接收 − 交易所时间）", ""]
    co = w["clock_offset"]
    out.append(
        f"时钟偏差均值 {co['avg_offset_ms']:.1f} ms（样本 {co['samples']}，最小往返 {co['min_rtt_ms']} ms）。"
    )
    out.append("")
    if w["latency_ms"]:
        out += [
            "| 交易对 | 样本 | 原始 P50 | 原始 P99 | 原始 P99.9 | 最大 | 校正 P50 | 校正 P99 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for lat in w["latency_ms"]:
            raw, cor = lat["raw"], lat["corrected"]
            out.append(
                f"| {lat['inst_id']} | {lat['samples']} | {raw['p50']:.1f} | {raw['p99']:.1f} "
                f"| {raw['p999']:.1f} "
                f"| {raw['max']:.1f} | {cor['p50']:.1f} | {cor['p99']:.1f} |"
            )
        out.append("")
        out.append("单位毫秒；校正值 = 原始值 + 时钟偏差（design §4.3）。")
    else:
        out.append("无数据")

    out += ["", "## 5 连接", ""]
    out += [f"- {k}：{v}" for k, v in w["connection_events"].items()] or ["- 无连接事件"]
    rc = w["recovery_ms"]
    if rc["count"]:
        out.append(
            f"- 断线恢复 {rc['count']} 次：P50 {rc['p50']:.0f} ms，"
            f"P99 {rc['p99']:.0f} ms，最大 {rc['max']:.0f} ms"
        )

    out += ["", "## 6 数据质量（design §7.1）", ""]
    if data["quality"]:
        out += ["| 目标表 | 规则 | 级别 | 检查行数 | 失败行数 | 结论 |", "|---|---|---|---:|---:|---|"]
        out += [
            f"| {q['target']} | {q['rule']} | {q['severity']} | {q['checked']} | {q['failed']} "
            f"| {'通过' if q['passed'] else '未通过'} |"
            for q in data["quality"]
        ]
    else:
        out.append("无数据：当日质量检查未运行。")
    return "\n".join(out) + "\n"


def write_report(client: Any, day: date, out_dir: Path) -> Path:
    data = collect(client, day)
    now = datetime.now(UTC)
    commit = git_state()["commit"]
    out_dir.mkdir(parents=True, exist_ok=True)
    md = out_dir / f"{day.isoformat()}.md"
    md.write_text(render(data, now, commit), encoding="utf-8")
    doc = {"generated_at": now.isoformat(timespec="seconds"), "commit": commit, **data}
    (out_dir / f"{day.isoformat()}.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8"
    )
    return md

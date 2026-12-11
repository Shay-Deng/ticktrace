"""命令行：`ticktrace oncall run`、`ticktrace oncall export-power`（design §15）。"""

# 子命令按需延迟导入，避免每次启动命令行都加载 mcp SDK 和 httpx

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]


def _run(args: argparse.Namespace) -> int:
    import anyio

    from ticktrace.agent import commands as mcp_commands
    from ticktrace.oncall.agent import Limits
    from ticktrace.oncall.model import DashScopeModel, ModelError
    from ticktrace.oncall.pricing import price_of
    from ticktrace.oncall.prompt import Trigger
    from ticktrace.oncall.runner import run_oncall, write_outputs

    if args.day is None and not args.alert:
        print("请给出 --day D 或 --alert", file=sys.stderr)
        return 2
    try:
        price = price_of(args.model)
        model = DashScopeModel(args.model, timeout=args.request_timeout, thinking=args.thinking)
    except (ValueError, ModelError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    now = datetime.now(UTC)
    day = date.fromisoformat(args.day) if args.day else None
    trigger = Trigger(day=day, alert=args.alert, now=now, question=args.question)
    limits = Limits(
        max_steps=args.max_steps,
        max_tokens=args.max_tokens,
        max_cost=args.max_cost,
        max_seconds=args.max_seconds,
    )
    server = mcp_commands.build(args)
    doc, trace = anyio.run(lambda: run_oncall(server, model, trigger, price=price, limits=limits))
    path = write_outputs(doc, trace, Path(args.out_dir))
    r, u = doc["report"], doc["run"]["usage"]
    print(
        f"{path}：{r['status']} / {r['category']} / {r['severity']}；模型调用 {u['model_calls']} 次，"
        f"token {u['total_tokens']:,}，费用 {u['cost_yuan']:.4f} 元，结束原因 {doc['run']['stop_reason']}"
    )
    return 1 if r["status"] == "agent_failed" else 0


def _export_power(args: argparse.Namespace) -> int:
    from ticktrace.agent.power import sanitize

    since = datetime.now(UTC) - timedelta(days=args.days)
    src = open(args.input, encoding="utf-8", errors="replace") if args.input else sys.stdin  # noqa: SIM115
    out = open(args.output, "w", encoding="utf-8") if args.output else sys.stdout  # noqa: SIM115
    try:
        n = 0
        for line in sanitize(src, since=since):
            out.write(line + "\n")
            n += 1
    finally:
        if args.input:
            src.close()
        if args.output:
            out.close()
    print(f"导出 {n} 行睡眠、唤醒事件", file=sys.stderr)
    return 0


def register(sub: Any) -> None:
    parser = sub.add_parser("oncall", help="数据值班 Agent：大模型调用只读工具排查并写报告（design §15）")
    oc = parser.add_subparsers(dest="sub", required=True)

    run = oc.add_parser("run", help="排查一次并写 reports/oncall/ 下的报告")
    run.add_argument("--day", help="检查的交易日（UTC+8），YYYY-MM-DD")
    run.add_argument("--alert", action="store_true", help="由 Prometheus 告警触发，排查正在触发的告警")
    run.add_argument("--question", help="值班人员的具体问题（可选）")
    run.add_argument("--model", default="qwen3.7-flash", help="百炼模型名，默认 qwen3.7-flash")
    run.add_argument(
        "--thinking",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="模型思考，默认开启（思考 token 按输出价计费，最多 2,000；--no-thinking 关闭，design §15.7）",
    )
    run.add_argument("--out-dir", default=str(REPO_ROOT / "reports" / "oncall"), help="报告目录")
    run.add_argument("--max-steps", type=int, default=20, help="模型调用次数上限")
    run.add_argument("--max-tokens", type=int, default=200_000, help="累计 token 上限")
    run.add_argument("--max-cost", type=float, default=0.20, help="累计费用上限（元）")
    run.add_argument("--max-seconds", type=float, default=300.0, help="总耗时上限（秒）")
    run.add_argument("--request-timeout", type=float, default=60.0, help="单次模型请求超时（秒）")
    # 工具层参数，与 ticktrace mcp serve 相同
    run.add_argument("--api-url", help="查询服务地址，默认 TICKTRACE_API_URL 或 http://127.0.0.1:18000")
    run.add_argument("--prom-url", help="Prometheus 地址，默认 TICKTRACE_PROM_URL 或 http://127.0.0.1:19090")
    run.add_argument("--reports-dir", help="日报目录，默认仓库的 reports/daily")
    run.add_argument("--power-log", help="导出的电源日志，默认 TICKTRACE_HOST_POWER_LOG")
    run.add_argument("--sql-timeout", type=int, help="run_sql 单个查询的秒数上限，默认 10")
    run.add_argument("--no-sql", action="store_true", help="关闭 run_sql 和 sql_schema")
    run.add_argument("--audit-log", help="另把每次工具调用写成 JSONL 到这个文件")
    run.set_defaults(handler=_run)

    exp = oc.add_parser(
        "export-power",
        help="把 `pmset -g log` 清洗成只含睡眠、唤醒事件白名单字段的文本（供 host_power_log 读取）",
    )
    exp.add_argument("--input", help="原始日志文件，默认读标准输入")
    exp.add_argument("--output", help="输出文件，默认写标准输出")
    exp.add_argument("--days", type=int, default=14, help="只导出最近多少天，默认 14")
    exp.set_defaults(handler=_export_power)

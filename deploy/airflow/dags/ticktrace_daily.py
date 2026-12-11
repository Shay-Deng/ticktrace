"""每日作业 ticktrace_daily（design §6.6）：每天 10:00（UTC+8）处理前一交易日 D。

对账（含下载归档、实时链路比对、归档补齐）→ 断档复核 → 1 分钟 K 线 ┐
证券主表与指数名单 → A 股增量拉取 → 复权计算与交叉验证（与上面并行） ┴→ 质量规则 → 延迟分位数 → 日报
→ 值班 Agent（design §15，没有大模型密钥时跳过）。
OKX 日归档通常在 T+1 发布，未发布时对账任务失败并按间隔重试，最长等待约 12 小时。
手动触发时可在参数 day 里指定交易日，留空则取触发时刻（UTC+8）的前一天。

各任务只调用 ticktrace 命令行（装在镜像内独立的虚拟环境，见 deploy/airflow/Dockerfile）。
"""

from __future__ import annotations

import os
from datetime import timedelta

import pendulum
from airflow.sdk import Param, dag, get_current_context, task

# 在项目目录下执行，命令按相对路径读取 config/ 下的股票池与质量规则
TICKTRACE = "cd /opt/ticktrace && " + os.environ.get("TICKTRACE_BIN", "/opt/ticktrace/venv/bin/ticktrace")
INSTS = " ".join(os.environ.get("TICKTRACE_TRADE_INSTS", "BTC-USDT,ETH-USDT").split(","))
REPORT_DIR = "/opt/ticktrace/reports/daily"
ONCALL_DIR = "/opt/ticktrace/reports/oncall"
CN = "Asia/Shanghai"


@dag(
    dag_id="ticktrace_daily",
    schedule="0 10 * * *",
    start_date=pendulum.datetime(2026, 12, 11, tz=CN),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    params={"day": Param("", type="string", description="交易日（UTC+8）YYYY-MM-DD，留空取前一天")},
    tags=["ticktrace"],
)
def ticktrace_daily() -> None:
    @task
    def resolve_day() -> str:
        ctx = get_current_context()
        day = str(ctx["params"].get("day") or "").strip()
        if day:
            return pendulum.parse(day).date().isoformat()
        run_after = pendulum.instance(ctx["dag_run"].run_after).in_timezone(CN)
        return run_after.subtract(days=1).date().isoformat()

    # 归档未发布时下载返回 404，任务失败后每 60 分钟重试一次
    @task.bash(retries=12, retry_delay=timedelta(minutes=60))
    def reconcile(day: str) -> str:
        return f"{TICKTRACE} reconcile --inst {INSTS} --start {day}"

    # 归档补齐后应无断档；有断档时退出码 1，任务失败并告警
    @task.bash
    def gaps_scan(day: str) -> str:
        return f"{TICKTRACE} gaps scan --inst {INSTS} --start {day}"

    @task.bash
    def candles(day: str) -> str:
        return f"{TICKTRACE} derive candles --inst {INSTS} --start {day}"

    # 证券主表（含已退市）、交易日历、当天有效的指数名单（design §6.7）
    @task.bash(retries=3, retry_delay=timedelta(minutes=30))
    def ashare_master() -> str:
        return f"{TICKTRACE} ashare master && {TICKTRACE} ashare index"

    # baostock 增量拉取：股票池是 2020 年以来出现过的全部沪深 300 成分股（含调出、退市的），
    # 原始响应先写原始层，再入库
    @task.bash(retries=3, retry_delay=timedelta(minutes=30))
    def ashare_ingest() -> str:
        return f"{TICKTRACE} ashare ingest --from-index hs300"

    @task.bash
    def ashare_adjust() -> str:
        return f"{TICKTRACE} ashare adjust"

    # 规则不通过是数据结论，写进 dq_results 和隔离表，任务本身不失败；上游失败时也照样检查已有数据
    @task.bash(trigger_rule="all_done")
    def quality(day: str) -> str:
        return f"{TICKTRACE} quality run --date {day}"

    @task.bash(trigger_rule="all_done")
    def latency(day: str) -> str:
        return f"{TICKTRACE} quality latency --date {day}"

    # 无论前面成败都出日报，日报里如实写出缺了什么
    @task.bash(trigger_rule="all_done")
    def daily_report(day: str) -> str:
        return f"{TICKTRACE} report daily --day {day} --out-dir {REPORT_DIR}"

    # 值班 Agent（design §15）：日报之后由大模型排查一次，报告写 reports/oncall/；日报失败也运行。
    # 没有设置 DASHSCOPE_API_KEY 时以退出码 99 结束，Airflow 记为跳过而不是失败
    @task.bash(trigger_rule="all_done", retries=0)
    def oncall(day: str) -> str:
        skip = '[ -n "$DASHSCOPE_API_KEY" ] || { echo "未设置 DASHSCOPE_API_KEY，跳过值班 Agent"; exit 99; }'
        return f"{skip} && {TICKTRACE} oncall run --day {day} --out-dir {ONCALL_DIR}"

    day = resolve_day()
    q = quality(day)
    reconcile(day) >> gaps_scan(day) >> candles(day) >> q
    ashare_master() >> ashare_ingest() >> ashare_adjust() >> q
    q >> latency(day) >> daily_report(day) >> oncall(day)


ticktrace_daily()

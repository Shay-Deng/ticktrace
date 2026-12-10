"""回放速度基准（plan M4/M6）：固定数据集上每秒处理的事件数，只记录实测值。

测四种口径，每种重复 ``--repeat`` 次，报告中位数、最小值、最大值：

- ``feed_only``：只读原始层 + 解析（``RawFeed`` 产出行情事件），不撮合；事件数为行情事件数；
- ``engine``：完整回放（读取解析 + 订单簿重建 + 撮合 + 示例做市策略），不写事件流；
- ``engine_with_events``：同上，并写 ``events.jsonl.gz``
  （即 ``ticktrace backtest run`` 的主要开销，不含 CSV 写出）；
- ``ashare_engine``：A 股日线示例的完整回放，不写事件流。

“事件”指事件循环处理的全部事件（行情、订单到达、成交与撤单回报、定时器），
即 manifest 中的 ``events_total``。
计时用 ``time.perf_counter``，在引擎之外测量。
结果写入 ``results/m4/bench_replay.json``，附机器信息与 git 提交。

用法::

    uv run python scripts/bench_replay.py --repeat 5
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ticktrace.backtest.archive import EventLog
from ticktrace.backtest.engine import Engine
from ticktrace.backtest.feeds import RawFeed
from ticktrace.backtest.runner import assemble, load_config

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
OKX_CFG = FIXTURES / "bt_okx_mm.yaml"
ASHARE_CFG = FIXTURES / "bt_ashare_ma.yaml"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _cpu_name() -> str:
    if sys.platform == "darwin":
        r = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, check=False
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def _feed_only() -> tuple[int, float]:
    cfg = load_config(OKX_CFG)
    feed = RawFeed([FIXTURES / f for f in cfg["data"]["files"]], insts=cfg["data"]["insts"], root=FIXTURES)
    t0 = time.perf_counter()
    n = sum(1 for _ in feed)
    return n, time.perf_counter() - t0


def _engine(cfg_path: Path, with_events: bool) -> tuple[int, float]:
    cfg = load_config(cfg_path)
    parts, strategy = assemble(cfg, cfg_path.parent)
    with tempfile.TemporaryDirectory() as tmp:
        log = EventLog(Path(tmp) / "events.jsonl.gz") if with_events else None
        engine = Engine(parts.feed, parts.venue, parts.account, strategy, parts.engine_cfg, sink=log)
        t0 = time.perf_counter()
        stats = engine.run()
        if log is not None:
            log.close()
        elapsed = time.perf_counter() - t0
    return stats.total, elapsed


def _measure(fn: Callable[[], tuple[int, float]], repeat: int) -> dict[str, Any]:
    # 先跑一次预热（导入、文件系统缓存），不计入结果
    fn()
    events, times = 0, []
    for _ in range(repeat):
        n, secs = fn()
        events = n
        times.append(secs)
    rates = [events / s for s in times]
    return {
        "events": events,
        "seconds": [round(s, 6) for s in times],
        "events_per_s_median": round(statistics.median(rates)),
        "events_per_s_min": round(min(rates)),
        "events_per_s_max": round(max(rates)),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "m4" / "bench_replay.json")
    a = ap.parse_args(argv)

    results = {
        "feed_only": _measure(_feed_only, a.repeat),
        "engine": _measure(lambda: _engine(OKX_CFG, False), a.repeat),
        "engine_with_events": _measure(lambda: _engine(OKX_CFG, True), a.repeat),
        "ashare_engine": _measure(lambda: _engine(ASHARE_CFG, False), a.repeat),
    }
    report = {
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")),
        "generated_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "machine": {
            "cpu": _cpu_name(),
            "cpu_count": os.cpu_count(),
            "arch": platform.machine(),
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "implementation": platform.python_implementation(),
        },
        "dataset": {
            "okx": "tests/fixtures/okx_btcusdt_sample.jsonl.gz",
            "ashare": "tests/fixtures/ashare_daily_sample.csv",
        },
        "repeat": a.repeat,
        "results": results,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, r in results.items():
        print(
            f"{name:20s} events={r['events']:>6d}  median={r['events_per_s_median']:>8d}/s  "
            f"min={r['events_per_s_min']:>8d}/s  max={r['events_per_s_max']:>8d}/s"
        )
    print(f"写入 {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

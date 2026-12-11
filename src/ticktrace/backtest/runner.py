"""按 YAML 配置组装并运行一次回测，写出留档（design §8.6）。

配置示例见 ``tests/fixtures/bt_okx_mm.yaml``、``tests/fixtures/bt_ashare_ma.yaml``。
数据文件路径相对于配置文件所在目录。
小数一律写成字符串（YAML 浮点数也能接受，按十进制精确解析）。

``config_sha256`` 是解析后的配置字典按规范 JSON 序列化后的 sha256，与配置文件的空白、注释、键顺序无关。
``run_id`` 默认取 ``{name}-{config_sha256 前 12 位}``，同一配置的运行落在同一目录（覆盖），不用时间戳。
"""

from __future__ import annotations

import json
import platform
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ticktrace.backtest.account import Account
from ticktrace.backtest.archive import (
    EventLog,
    canonical_json,
    equity_csv,
    fills_csv,
    git_state,
    orders_csv,
    result_sha256,
    sha256_text,
)
from ticktrace.backtest.daily import DailyMatcher, DailyMatcherConfig
from ticktrace.backtest.engine import Engine, EngineConfig, Venue
from ticktrace.backtest.feeds import DailyBarFeed, Feed, RawFeed
from ticktrace.backtest.matcher import CryptoMatcherConfig, Matcher
from ticktrace.backtest.strategies import build_strategy
from ticktrace.backtest.units import cash_from_decimal, fmt_cash, parse_decimal

KINDS = ("crypto", "ashare")


def load_config(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not isinstance(cfg, dict):
        raise ValueError(f"配置文件必须是映射: {path}")
    return cfg


def _section(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    value = cfg.get(name) or {}
    if not isinstance(value, dict):
        raise ValueError(f"配置节 {name} 必须是映射")
    return value


def _opt(d: dict[str, Any], key: str, default: str, what: str) -> int:
    return parse_decimal(d.get(key, default), what)


@dataclass(slots=True)
class Assembled:
    feed: Feed
    venue: Venue
    account: Account
    engine_cfg: EngineConfig


def assemble(cfg: dict[str, Any], base_dir: Path, feed: Feed | None = None) -> tuple[Assembled, Any]:
    """按配置构造 Feed、撮合器、账户、策略。返回 (组件, 策略)。

    ``feed`` 不为空时用它代替 ``data.files``（实时模拟盘传入实时 Feed，design §8.7），
    撮合器、账户、策略的构造与回测完全相同。
    """
    kind = cfg.get("kind")
    if kind not in KINDS:
        raise ValueError(f"kind 必须是 {KINDS} 之一: {kind!r}")
    data = _section(cfg, "data")
    files = [base_dir / str(f) for f in data.get("files", [])]
    if not files and feed is None:
        raise ValueError("data.files 不能为空")
    eng = _section(cfg, "engine")
    engine_cfg = EngineConfig(
        order_latency_ns=int(eng.get("order_latency_ns", 0)),
        equity_interval_ns=int(eng.get("equity_interval_ns", 0)),
    )
    acct = _section(cfg, "account")
    positions = {str(k): parse_decimal(v, f"positions.{k}") for k, v in (acct.get("positions") or {}).items()}
    account = Account.open(cash_from_decimal(acct.get("cash", "0"), "account.cash"), positions)
    m = _section(cfg, "matcher")
    venue: Venue
    if kind == "crypto":
        insts = [str(i) for i in data.get("insts", [])]
        if not insts:
            raise ValueError("crypto 回测需要 data.insts")
        if feed is None:
            feed = RawFeed(files, insts=insts, root=base_dir)
        venue = Matcher(
            insts,
            account,
            CryptoMatcherConfig(
                maker_fee_bps_e8=_opt(m, "maker_fee_bps", "0", "maker_fee_bps"),
                taker_fee_bps_e8=_opt(m, "taker_fee_bps", "0", "taker_fee_bps"),
                slippage_bps_e8=_opt(m, "slippage_bps", "0", "slippage_bps"),
                tick_size=_opt(m, "tick_size", "0", "tick_size"),
                min_size=_opt(m, "min_size", "0", "min_size"),
            ),
        )
    else:
        if feed is not None:
            raise ValueError("A 股日线回测不支持实时 Feed")
        codes = data.get("codes")
        feed = DailyBarFeed(files, codes=[str(c) for c in codes] if codes else None, root=base_dir)
        venue = DailyMatcher(
            account,
            DailyMatcherConfig(
                price_field=str(m.get("price_field", "open")),
                volume_limit_e8=_opt(m, "volume_limit", "0.25", "volume_limit"),
                slippage_bps_e8=_opt(m, "slippage_bps", "0", "slippage_bps"),
                commission_bps_e8=_opt(m, "commission_bps", "2.5", "commission_bps"),
                min_commission=cash_from_decimal(m.get("min_commission", "5"), "min_commission"),
                stamp_bps_e8_before=_opt(m, "stamp_bps_before", "10", "stamp_bps_before"),
                stamp_bps_e8_after=_opt(m, "stamp_bps_after", "5", "stamp_bps_after"),
                stamp_change_date=str(m.get("stamp_change_date", "2023-08-28")),
                cancel_unreached_limit=bool(m.get("cancel_unreached_limit", True)),
            ),
        )
    st = _section(cfg, "strategy")
    strategy = build_strategy(str(st.get("name")), dict(st.get("params") or {}))
    return Assembled(feed, venue, account, engine_cfg), strategy


@dataclass(slots=True)
class RunResult:
    run_id: str
    out_dir: Path
    manifest: dict[str, Any]
    engine: Engine

    @property
    def result_sha256(self) -> str:
        return str(self.manifest["result_sha256"])


def write_archive(
    out: Path,
    rid: str,
    cfg: dict[str, Any],
    parts: Assembled,
    engine: Engine,
    log: EventLog | None,
    elapsed: float,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """引擎运行结束后写出 fills/equity/orders 和 manifest（design §8.6），返回 manifest。"""
    stats = engine.stats
    events_sha = log.close() if log is not None else None
    fills_text = fills_csv(engine.fills)
    equity_text = equity_csv(engine.equity)
    (out / "fills.csv").write_text(fills_text, encoding="utf-8", newline="")
    (out / "equity.csv").write_text(equity_text, encoding="utf-8", newline="")
    (out / "orders.csv").write_text(orders_csv(engine.orders.values()), encoding="utf-8", newline="")

    fills_by_reason: dict[str, int] = {}
    for f in engine.fills:
        fills_by_reason[f.reason.value] = fills_by_reason.get(f.reason.value, 0) + 1
    orders_by_outcome: dict[str, int] = {}
    for o in engine.orders.values():
        key = f"{o.status.value}:{o.reason}" if o.reason else o.status.value
        orders_by_outcome[key] = orders_by_outcome.get(key, 0) + 1
    final = engine.equity[-1] if engine.equity else None
    manifest: dict[str, Any] = {
        "run_id": rid,
        **git_state(),
        "config": cfg,
        "config_sha256": sha256_text(canonical_json(cfg)),
        "data": parts.feed.describe(),
        "result_sha256": result_sha256(fills_text, equity_text),
        "events_sha256": events_sha,
        "events": dict(sorted(stats.events.items())),
        "events_total": stats.total,
        "events_dropped": dict(sorted(stats.dropped.items())),
        "start_ts_ns": stats.start_ts,
        "end_ts_ns": stats.end_ts,
        "fills": len(engine.fills),
        "fills_by_reason": dict(sorted(fills_by_reason.items())),
        "orders": len(engine.orders),
        "orders_by_outcome": dict(sorted(orders_by_outcome.items())),
        "fees_total": fmt_cash(parts.account.fees),
        "final_equity": fmt_cash(final.equity) if final else None,
        "conserved": parts.account.conserved(),
        "elapsed_s": round(elapsed, 6),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        **(extra or {}),
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def run_config(
    cfg: dict[str, Any],
    base_dir: Path,
    runs_dir: Path,
    run_id: str | None = None,
    record_events: bool = True,
) -> RunResult:
    config_sha = sha256_text(canonical_json(cfg))
    name = str(cfg.get("name", "run"))
    rid = run_id or f"{name}-{config_sha[:12]}"
    out = runs_dir / rid
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    parts, strategy = assemble(cfg, base_dir)
    log = EventLog(out / "events.jsonl.gz") if record_events else None
    engine = Engine(parts.feed, parts.venue, parts.account, strategy, parts.engine_cfg, sink=log)
    # 只在引擎外计时；耗时不进入任何哈希
    t0 = time.perf_counter()
    engine.run()
    elapsed = time.perf_counter() - t0
    manifest = write_archive(out, rid, cfg, parts, engine, log, elapsed)
    return RunResult(rid, out, manifest, engine)


def run_file(
    config_path: Path, runs_dir: Path, run_id: str | None = None, record_events: bool = True
) -> RunResult:
    cfg = load_config(config_path)
    return run_config(cfg, config_path.resolve().parent, runs_dir, run_id, record_events)

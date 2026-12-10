"""`ticktrace ashare …` 与 `ticktrace quality …` 的参数解析。"""

from __future__ import annotations

from pathlib import Path

import pytest

from ticktrace import cli


def test_ashare_subcommands_parse() -> None:
    p = cli.build_parser()
    a = p.parse_args(["ashare", "ingest", "--codes", "sh.600519", "--today", "2026-12-10"])
    assert (a.codes, a.today, a.config) == (["sh.600519"], "2026-12-10", Path("config/ashare.yaml"))
    assert p.parse_args(["ashare", "adjust"]).codes is None
    assert p.parse_args(["ashare", "reload", "--rebuild"]).rebuild is True


def test_quality_subcommands_parse() -> None:
    p = cli.build_parser()
    a = p.parse_args(["quality", "run", "--date", "2026-12-08", "--rules", "trades_seq_gap"])
    assert (a.date, a.rules, a.max_quarantine, a.strict) == ("2026-12-08", ["trades_seq_gap"], 10_000, False)
    assert p.parse_args(["quality", "latency", "--date", "2026-12-08"]).date == "2026-12-08"


def test_quality_run_requires_dates() -> None:
    with pytest.raises(SystemExit, match="--date"):
        cli.main(["quality", "run"])

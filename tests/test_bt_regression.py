"""固定数据集回归：示例策略的 result_sha256 必须与 regression_hashes.json 一致（design §8.6，G5）。

哈希变了说明撮合、账户或留档格式的行为变了：如果是有意的改动，运行
``uv run python scripts/bt_determinism.py --update-regression`` 更新基线，并在提交信息里说明原因。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from ticktrace.backtest.archive import canonical_json, sha256_text
from ticktrace.backtest.runner import load_config, run_file
from ticktrace.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
REGRESSION = json.loads((FIXTURES / "regression_hashes.json").read_text(encoding="utf-8"))
ROOT = FIXTURES.parent.parent


@pytest.mark.parametrize("name", sorted(REGRESSION))
def test_regression_hash(name: str, tmp_path: Path) -> None:
    entry = REGRESSION[name]
    result = run_file(ROOT / entry["config"], tmp_path)
    m = result.manifest
    assert m["result_sha256"] == entry["result_sha256"]
    assert m["events_sha256"] == entry["events_sha256"]
    assert m["events_total"] == entry["events_total"]
    assert m["fills"] == entry["fills"]
    assert m["conserved"] is True
    # result_sha256 可以由留档文件独立重算
    out = result.out_dir
    h = hashlib.sha256((out / "fills.csv").read_bytes() + (out / "equity.csv").read_bytes()).hexdigest()
    assert h == m["result_sha256"]


def test_market_maker_hits_every_fill_reason(tmp_path: Path) -> None:
    m = run_file(FIXTURES / "bt_okx_mm.yaml", tmp_path, record_events=False).manifest
    assert {"QUEUE", "CROSSED", "TAKER", "BOOK_CROSS"} <= set(m["fills_by_reason"])
    assert m["events_sha256"] is None
    assert m["data"]["files"][0]["path"] == "okx_btcusdt_sample.jsonl.gz"
    # 数据区间约 10 分钟
    assert 500 * 10**9 < m["end_ts_ns"] - m["start_ts_ns"] < 700 * 10**9


def test_cli_run_writes_archive(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cfg_path = FIXTURES / "bt_ashare_ma.yaml"
    code = main(["backtest", "run", "--config", str(cfg_path), "--runs-dir", str(tmp_path), "--run-id", "x"])
    assert code == 0
    out = tmp_path / "x"
    assert sorted(p.name for p in out.iterdir()) == [
        "equity.csv",
        "events.jsonl.gz",
        "fills.csv",
        "manifest.json",
        "orders.csv",
    ]
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["config_sha256"] == sha256_text(canonical_json(load_config(cfg_path)))
    assert manifest["result_sha256"] == REGRESSION["ashare_ma"]["result_sha256"]
    for key in ("git_commit", "git_dirty", "data", "events", "elapsed_s", "start_ts_ns", "end_ts_ns"):
        assert key in manifest
    assert "result_sha256: " + manifest["result_sha256"] in capsys.readouterr().out
    # 默认 run_id = {name}-{配置哈希前 12 位}；再次运行覆盖同一目录
    first = run_file(cfg_path, tmp_path, record_events=False)
    again = run_file(cfg_path, tmp_path, record_events=False)
    assert first.run_id == again.run_id == f"ashare_ma-{manifest['config_sha256'][:12]}"
    assert first.result_sha256 == again.result_sha256

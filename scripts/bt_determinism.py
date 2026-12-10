"""回测确定性检查（design §3 G5、§10“回测确定性”）。

对每个配置连跑两次，两次都在独立子进程里执行 ``ticktrace backtest run``，并使用不同的 ``PYTHONHASHSEED``
（排除字符串哈希随机化对 dict/set 顺序的影响）。比较：

- ``result_sha256``（fills.csv + equity.csv，design §8.6）；
- ``events_sha256``（全量事件流的未压缩内容）；
- ``fills.csv``、``equity.csv``、``orders.csv``、``events.jsonl.gz`` 的字节是否完全相同；
- 与 ``tests/fixtures/regression_hashes.json`` 中记录的回归哈希是否一致。

全部一致输出 PASS，否则 FAIL（退出码 1）。结果写入 ``results/m4/determinism.json``。

用法::

    uv run python scripts/bt_determinism.py
    uv run python scripts/bt_determinism.py --update-regression   # 有意改变撮合结果后，更新回归哈希
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
REGRESSION = FIXTURES / "regression_hashes.json"
CONFIGS = {"okx_mm": FIXTURES / "bt_okx_mm.yaml", "ashare_ma": FIXTURES / "bt_ashare_ma.yaml"}
COMPARED_FILES = ("fills.csv", "equity.csv", "orders.csv", "events.jsonl.gz")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _run_once(config: Path, runs_dir: Path, hash_seed: str) -> dict[str, Any]:
    env = dict(os.environ, PYTHONHASHSEED=hash_seed)
    cmd = [sys.executable, "-m", "ticktrace.cli", "backtest", "run", "--config", str(config)]
    cmd += ["--runs-dir", str(runs_dir), "--run-id", "run"]
    subprocess.run(cmd, cwd=ROOT, env=env, check=True, capture_output=True, text=True)
    out = runs_dir / "run"
    manifest: dict[str, Any] = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    files = {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in COMPARED_FILES}
    return {"manifest": manifest, "file_sha256": files}


def check(name: str, config: Path, regression: dict[str, Any]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        a = _run_once(config, Path(tmp) / "a", "1")
        b = _run_once(config, Path(tmp) / "b", "2")
    ma, mb = a["manifest"], b["manifest"]
    expected = regression.get(name, {})
    checks = {
        "result_sha256_equal": ma["result_sha256"] == mb["result_sha256"],
        "events_sha256_equal": ma["events_sha256"] == mb["events_sha256"],
        "files_equal": a["file_sha256"] == b["file_sha256"],
        "conserved": bool(ma["conserved"] and mb["conserved"]),
        "regression_match": expected.get("result_sha256") == ma["result_sha256"],
    }
    return {
        "config": config.relative_to(ROOT).as_posix(),
        "result_sha256": [ma["result_sha256"], mb["result_sha256"]],
        "events_sha256": [ma["events_sha256"], mb["events_sha256"]],
        "file_sha256": [a["file_sha256"], b["file_sha256"]],
        "regression_result_sha256": expected.get("result_sha256"),
        "events_total": ma["events_total"],
        "fills": ma["fills"],
        "fills_by_reason": ma["fills_by_reason"],
        "elapsed_s": [ma["elapsed_s"], mb["elapsed_s"]],
        "checks": checks,
        "pass": all(checks.values()),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--update-regression", action="store_true", help="两次一致时把哈希写入回归文件")
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "m4" / "determinism.json")
    a = ap.parse_args(argv)

    regression: dict[str, Any] = (
        json.loads(REGRESSION.read_text(encoding="utf-8")) if REGRESSION.exists() else {}
    )
    results = {name: check(name, cfg, regression) for name, cfg in CONFIGS.items()}

    if a.update_regression:
        if not all(
            r["checks"]["result_sha256_equal"] and r["checks"]["files_equal"] for r in results.values()
        ):
            print("两次运行不一致，拒绝更新回归哈希", file=sys.stderr)
            return 1
        regression = {
            name: {
                "config": r["config"],
                "result_sha256": r["result_sha256"][0],
                "events_sha256": r["events_sha256"][0],
                "events_total": r["events_total"],
                "fills": r["fills"],
            }
            for name, r in results.items()
        }
        REGRESSION.write_text(json.dumps(regression, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for r in results.values():
            r["checks"]["regression_match"] = True
            r["pass"] = all(r["checks"].values())

    ok = all(r["pass"] for r in results.values())
    report = {
        "verdict": "PASS" if ok else "FAIL",
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        # 结果文件的生成时间，只用于留档，不参与任何哈希
        "generated_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "runs": results,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, r in results.items():
        flag = "PASS" if r["pass"] else "FAIL"
        sha = r["result_sha256"][0]
        print(f"{flag} {name}: result_sha256={sha} events={r['events_total']} fills={r['fills']}")
        for k, v in r["checks"].items():
            if not v:
                print(f"  失败项: {k}")
    print(report["verdict"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

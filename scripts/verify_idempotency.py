"""G1 验证：同一天归档反复导入，行数和校验和不变（design §3、§5.4）。

步骤：清掉该交易对该日数据 → 正常导入 1 次 → 绕过批次日志强制再导入 N-1 次（物理上写入重复行，
检验行级去重）→ 再按正常路径导入 1 次（检验批次日志跳过）→ OPTIMIZE FINAL 后物理行数回到唯一值。

用法：uv run python scripts/verify_idempotency.py --inst BTC-USDT --day 2026-12-08 --times 3
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from ticktrace.config import load
from ticktrace.pipeline.load_archive import load_day
from ticktrace.pipeline.rebuild import drop_day
from ticktrace.results import write_result
from ticktrace.store.checksums import trade_checksum
from ticktrace.store.clickhouse import connect


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inst", default="BTC-USDT")
    ap.add_argument("--day", default="2026-12-08")
    ap.add_argument("--times", type=int, default=3)
    ap.add_argument("--out", default="results/m1")
    args = ap.parse_args()
    settings = load()
    client = connect(settings.clickhouse)
    day = date.fromisoformat(args.day)

    drop_day(client, args.inst, day)
    runs: list[dict[str, Any]] = []
    for i in range(args.times):
        rep = load_day(client, settings.paths.raw, args.inst, day, ignore_batch_log=i > 0)
        cs = trade_checksum(client, args.inst, day)
        runs.append({"run": i + 1, "forced_reinsert": i > 0, "load": rep.as_dict(), "checksum": cs.as_dict()})
        print(json.dumps(runs[-1]["checksum"]))
    normal = load_day(client, settings.paths.raw, args.inst, day)
    client.command(f"OPTIMIZE TABLE trades PARTITION ID '{day:%Y%m%d}' FINAL", settings={"alter_sync": 2})
    after = trade_checksum(client, args.inst, day)

    first = runs[0]["checksum"]
    keys = ("rows", "volume", "min_id", "max_id", "content", "lineage")
    stable = all(all(r["checksum"][k] == first[k] for k in keys) for r in runs) and all(
        after.as_dict()[k] == first[k] for k in keys
    )
    batch_log_skips_all = normal.batches_skipped == normal.batches_total and normal.rows_inserted == 0
    physical_dedup = after.physical_rows == after.rows == after.physical_unique
    passed = stable and batch_log_skips_all and physical_dedup
    payload = {
        "guarantee": "G1 不重",
        "inst_id": args.inst,
        "day": args.day,
        "runs": runs,
        "normal_rerun": normal.as_dict(),
        "after_optimize": after.as_dict(),
        "checks": {
            "final_rows_and_checksums_stable": stable,
            "batch_log_skips_all": batch_log_skips_all,
            "physical_rows_equal_unique_after_optimize": physical_dedup,
        },
        "result": "PASS" if passed else "FAIL",
    }
    out = write_result(Path(args.out) / f"idempotency-{args.inst}-{args.day}.json", __file__, payload)
    print("PASS" if passed else "FAIL", out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

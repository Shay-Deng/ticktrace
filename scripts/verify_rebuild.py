"""G4 验证：删除标准层数据后从原始层重建，校验和一致，并逐行回指原始层抽查（design §3、§5.1）。

用法：uv run python scripts/verify_rebuild.py --inst BTC-USDT --day 2026-12-08 --sample 5000
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

from ticktrace.config import load
from ticktrace.pipeline.rebuild import check_lineage, drop_day, rebuild_trades_day
from ticktrace.raw.store import verify
from ticktrace.results import write_result
from ticktrace.store.checksums import trade_checksum
from ticktrace.store.clickhouse import connect


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inst", default="BTC-USDT")
    ap.add_argument("--day", default="2026-12-08")
    ap.add_argument("--sample", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=20261210)
    ap.add_argument("--out", default="results/m1")
    args = ap.parse_args()
    settings = load()
    client = connect(settings.clickhouse)
    day = date.fromisoformat(args.day)
    part = f"OPTIMIZE TABLE trades PARTITION ID '{day:%Y%m%d}' FINAL"

    raw_report = verify(settings.paths.raw)
    before = trade_checksum(client, args.inst, day)
    if before.rows == 0:
        print("标准层没有该日数据，先执行 ticktrace backfill archive", file=sys.stderr)
        return 2
    drop_day(client, args.inst, day)
    emptied = trade_checksum(client, args.inst, day)
    t0 = time.perf_counter()
    rows = rebuild_trades_day(client, settings.paths.raw, args.inst, day)
    client.command(part, settings={"alter_sync": 2})
    seconds = time.perf_counter() - t0
    after = trade_checksum(client, args.inst, day)
    lineage = check_lineage(client, settings.paths.raw, args.inst, day, args.sample, args.seed)

    checks = {
        "raw_layer_verified": raw_report.ok,
        "emptied_before_rebuild": emptied.rows == 0,
        "content_checksum_equal": before.same_content(after),
        "lineage_checksum_equal": before.lineage == after.lineage,
        "lineage_sample_all_match": lineage.sampled > 0 and lineage.matched == lineage.sampled,
    }
    passed = all(checks.values())
    payload = {
        "guarantee": "G4 可重建",
        "inst_id": args.inst,
        "day": args.day,
        "raw_files_checked": raw_report.checked,
        "before": before.as_dict(),
        "after": after.as_dict(),
        "rebuilt_rows": rows,
        "rebuild_seconds": round(seconds, 3),
        "lineage_sample": {
            "sampled": lineage.sampled,
            "matched": lineage.matched,
            "mismatches": lineage.mismatches,
        },
        "checks": checks,
        "result": "PASS" if passed else "FAIL",
    }
    print(json.dumps(checks))
    out = write_result(Path(args.out) / f"rebuild-{args.inst}-{args.day}.json", __file__, payload)
    print("PASS" if passed else "FAIL", out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

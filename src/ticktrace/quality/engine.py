"""规则引擎：按配置逐条执行规则，每条规则写一行 dq_results，违规行写 dq_quarantine（design §7.1）。

规则只读标准层和衍生层，不修改、不删除任何数据。
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ticktrace.quality.config import Rule, Scope
from ticktrace.quality.rules import KINDS, Context
from ticktrace.quality.store import QuarantineRow, ResultRow, new_run_id, write_quarantine, write_results

log = logging.getLogger(__name__)


@dataclass(slots=True)
class RunReport:
    run_id: str
    scope: str
    results: list[ResultRow] = field(default_factory=list)
    quarantined: int = 0

    @property
    def failed_rules(self) -> list[str]:
        return [r.rule for r in self.results if not r.passed and r.severity == "error"]


def select_rules(rules: Sequence[Rule], names: Sequence[str] | None) -> list[Rule]:
    """选出要执行的规则：指定名字时按名字（即使 enabled 为 false 也执行），否则执行全部启用的规则。"""
    if not names:
        return [r for r in rules if r.enabled]
    by_name = {r.name: r for r in rules}
    unknown = [n for n in names if n not in by_name]
    if unknown:
        raise KeyError(f"未知规则: {unknown}")
    return [by_name[n] for n in names]


def run_rules(
    client: Any,
    rules: Sequence[Rule],
    scope: Scope,
    names: Sequence[str] | None = None,
    max_quarantine: int = 10_000,
    run_id: str | None = None,
) -> RunReport:
    started = datetime.now(UTC)
    report = RunReport(run_id or new_run_id("dq", started), scope.describe())
    for rule in select_rules(rules, names):
        t0 = time.perf_counter()
        rule_start = datetime.now(UTC)
        outcome = KINDS[rule.kind](Context(client, rule, scope, max_quarantine))
        duration_ms = (time.perf_counter() - t0) * 1000
        if outcome.failed_rows > len(outcome.violations):
            outcome.detail["quarantine_truncated"] = True
        row = ResultRow(
            report.run_id,
            rule.name,
            rule.kind,
            rule.severity,
            rule.table,
            report.scope,
            outcome.checked_rows,
            outcome.failed_rows,
            int(outcome.failed_rows == 0),
            duration_ms,
            json.dumps(outcome.detail, ensure_ascii=False, sort_keys=True),
            rule_start,
        )
        write_results(client, [row])
        write_quarantine(
            client,
            [
                QuarantineRow(
                    report.run_id,
                    rule.name,
                    rule.severity,
                    rule.table,
                    v.batch_id,
                    v.row_key,
                    v.row_json,
                    v.reason,
                    rule_start,
                )
                for v in outcome.violations
            ],
        )
        report.results.append(row)
        report.quarantined += len(outcome.violations)
        log.info(
            "%s: 检查 %d 行，不合格 %d 行，%.1f ms",
            rule.name,
            outcome.checked_rows,
            outcome.failed_rows,
            duration_ms,
        )
    return report

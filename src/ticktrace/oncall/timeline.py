"""事件时间线（design §15.8）：把规则先取到的睡眠、断线、延迟尖峰整理成带编号的事件，
并由代码标出时间上的先后和重叠。

模型只需要判断根因是哪个事件（submit_report 的 root_event），受影响时段由代码按事件起止填写。
这里的合并和关联规则对任何时段都一样，不针对具体事故：
- 睡眠：两段睡眠之间醒着不到 SLEEP_JOIN 就并成一个事件。醒来几分钟又睡，采集来不及恢复稳定
  （重连、补档、消化积压），对数据的影响是连续的一段；SLEEP_JOIN 取延迟告警规则的统计窗口 10 分钟
  （deploy/prometheus/rules/ticktrace.yml）。
- 断线：相隔不超过 DISCONNECT_JOIN 的断线并成一个事件（同一次网络问题往往两条连接先后断开、重试多次）。
- 延迟尖峰：P99 超过 1 秒的分钟，相隔不超过 LATENCY_JOIN 的并成一个事件；孤立的单分钟各自成一个事件，不并进
  相邻的睡眠，因为睡眠之前就存在的异常不能用睡眠解释。
- 关联：断线或延迟尖峰落在某次睡眠期间、或在唤醒后 AFTER_WAKE 之内开始，标为"落在该睡眠期间或唤醒后"；
  延迟尖峰和断线时间重叠，标为"与该断线同时"。只标时间关系，不下结论。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from ticktrace.oncall.report import Evidence

SLEEP_JOIN = timedelta(minutes=10)
DISCONNECT_JOIN = timedelta(minutes=2)
LATENCY_JOIN = timedelta(minutes=2)
AFTER_WAKE = timedelta(minutes=10)
# 延迟尖峰的阈值，与 LatencyP99High 告警和 §10 的目标一致
LATENCY_MS = 1000
# 时间线最多列出的事件数；多出来的孤立延迟尖峰只给个数
MAX_EVENTS = 25


@dataclass(slots=True)
class Event:
    id: str
    kind: str
    start: datetime
    end: datetime
    detail: str
    evidence: str
    related: list[str] = field(default_factory=list)
    relation: str = ""

    def line(self) -> str:
        name = {"sleep": "主机睡眠", "disconnect": "断线", "latency": f"采集延迟 P99 超过 {LATENCY_MS:,} ms"}
        tail = f"：{self.relation}" if self.relation else ""
        span = f"{_iso(self.start)} → {_iso(self.end)}"
        return f"{self.id} {name[self.kind]} {span}（{self.detail}）〔{self.evidence}〕{tail}"


def _iso(ts: datetime) -> str:
    return ts.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _ts(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def _payload(ev: Evidence) -> Any:
    if not ev.ok:
        return None
    try:
        return json.loads(ev.text)
    except ValueError:
        return None


def _rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    cols = payload.get("columns") or []
    return [dict(zip(cols, r, strict=False)) for r in payload.get("rows") or [] if isinstance(r, list)]


def latency_minutes_sql(start: str, end: str) -> str:
    """窗口内每个交易对 P99 超过阈值的分钟，带当分钟成交笔数和它相对窗口内每分钟中位数的倍数。"""
    return (
        "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, "
        "quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades "
        f"WHERE source = 'ws' AND exch_ts >= '{start}' AND exch_ts < '{end}' GROUP BY inst_id, m) "
        "SELECT p.inst_id AS inst_id, p.m AS minute, p.n AS trades, p.p99 AS p99_ms, "
        "round(p.n / b.med, 1) AS trades_vs_median FROM per AS p INNER JOIN "
        "(SELECT inst_id, quantileExact(0.5)(n) AS med FROM per GROUP BY inst_id) AS b USING (inst_id) "
        f"WHERE p.p99 > {LATENCY_MS} ORDER BY minute, inst_id"
    )


def disconnect_minutes_sql(start: str, end: str) -> str:
    """窗口内每分钟的断开和恢复次数、断开原因、首末时刻。"""
    return (
        "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, "
        "countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, "
        "min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events "
        f"WHERE ts >= '{start}' AND ts < '{end}' AND kind IN ('disconnect', 'recovered') "
        "GROUP BY minute ORDER BY minute"
    )


def _sleeps(ev: Evidence, window_end: datetime) -> list[Event]:
    p = _payload(ev)
    if not isinstance(p, dict):
        return []
    periods = []
    for s in p.get("asleep_periods") or []:
        start = _ts(s.get("start"))
        if start is None:
            continue
        end = _ts(s.get("end"))
        periods.append((start, end, str(s.get("sleep_reason") or ""), str(s.get("wake_reason") or "")))
    periods.sort(key=lambda x: x[0])
    groups: list[list[tuple[datetime, datetime | None, str, str]]] = []
    for per in periods:
        last = groups[-1][-1] if groups else None
        if last is not None and last[1] is not None and per[0] - last[1] < SLEEP_JOIN:
            groups[-1].append(per)
        else:
            groups.append([per])
    out = []
    for g in groups:
        start, end = g[0][0], g[-1][1]
        reasons = "、".join(sorted({x[2] for x in g if x[2]})) or "原因未记录"
        if end is None:
            span = "窗口结束时仍在睡"
            end = window_end
        else:
            span = (
                f"{(end - start).total_seconds() / 60:.0f} 分钟"
                if end - start < timedelta(hours=2)
                else (f"{(end - start).total_seconds() / 3600:.2f} 小时")
            )
        parts = f"{len(g)} 段睡眠，中间 {len(g) - 1} 次醒来不到 10 分钟，" if len(g) > 1 else ""
        out.append(Event("", "sleep", start, end, f"{parts}入睡原因 {reasons}，共 {span}", ev.id))
    return out


def _disconnects(ev: Evidence) -> list[Event]:
    rows = [r for r in _rows(_payload(ev)) if int(r.get("disconnects") or 0) > 0]
    spans: list[dict[str, Any]] = []
    for r in rows:
        first, last = _ts(r.get("first_ts")), _ts(r.get("last_ts"))
        if first is None or last is None:
            continue
        reasons = set(r.get("reasons") or [])
        if spans and first - spans[-1]["end"] <= DISCONNECT_JOIN:
            s = spans[-1]
            s["end"] = max(s["end"], last)
            s["n"] += int(r["disconnects"])
            s["rec"] += int(r.get("recovered") or 0)
            s["reasons"] |= reasons
        else:
            spans.append(
                {
                    "start": first,
                    "end": last,
                    "n": int(r["disconnects"]),
                    "rec": int(r.get("recovered") or 0),
                    "reasons": reasons,
                }
            )
    # 断线之后几秒内的恢复记录落在下一分钟时，按它所在的分钟补进恢复次数
    for r in _rows(_payload(ev)):
        if int(r.get("disconnects") or 0) == 0 and int(r.get("recovered") or 0) > 0:
            first = _ts(r.get("first_ts"))
            for s in spans:
                if first is not None and s["end"] <= first <= s["end"] + DISCONNECT_JOIN:
                    s["rec"] += int(r["recovered"])
                    s["end"] = max(s["end"], _ts(r.get("last_ts")) or first)
                    break
    return [
        Event(
            "",
            "disconnect",
            s["start"],
            s["end"],
            f"断开 {s['n']} 次，原因 {'、'.join(sorted(s['reasons'])) or '未记录'}，恢复 {s['rec']} 次",
            ev.id,
        )
        for s in spans
    ]


def _latency(ev: Evidence) -> list[Event]:
    by_minute: dict[datetime, list[dict[str, Any]]] = {}
    for r in _rows(_payload(ev)):
        m = _ts(r.get("minute"))
        if m is not None:
            by_minute.setdefault(m, []).append(r)
    spans: list[list[datetime]] = []
    for m in sorted(by_minute):
        if spans and m - spans[-1][-1] <= LATENCY_JOIN:
            spans[-1].append(m)
        else:
            spans.append([m])
    out = []
    for minutes in spans:
        rows = [r for m in minutes for r in by_minute[m]]
        insts = "、".join(sorted({str(r.get("inst_id")) for r in rows}))
        top = max(int(r.get("p99_ms") or 0) for r in rows)
        ratio = max(float(r.get("trades_vs_median") or 0) for r in rows)
        out.append(
            Event(
                "",
                "latency",
                minutes[0],
                minutes[-1] + timedelta(minutes=1),
                f"{insts}，{len(minutes)} 个分钟，最高 {top:,} ms；"
                f"当分钟成交笔数最高是窗口内每分钟中位数的 {ratio:g} 倍",
                ev.id,
            )
        )
    return out


def _relate(events: list[Event]) -> None:
    sleeps = [e for e in events if e.kind == "sleep"]
    discs = [e for e in events if e.kind == "disconnect"]
    for e in events:
        if e.kind == "sleep":
            continue
        hit = [s for s in sleeps if e.start < s.end + AFTER_WAKE and e.end > s.start]
        if hit:
            e.related = [s.id for s in hit]
            e.relation = f"落在 {'、'.join(e.related)} 期间或唤醒后 10 分钟内开始"
            continue
        if e.kind == "latency":
            near = [d for d in discs if e.start <= d.end + DISCONNECT_JOIN and e.end >= d.start]
            if near:
                e.related = [d.id for d in near]
                e.relation = f"与断线 {'、'.join(e.related)} 同时"
                continue
        e.relation = "附近没有睡眠" + ("和断线" if e.kind == "latency" else "")


def build_timeline(evidence: list[Evidence], *, window_end: datetime) -> list[Event]:
    """从规则先取到的证据（电源日志、断线分钟、延迟分钟）整理出时间线，按开始时间排序并编号。"""
    events: list[Event] = []
    for ev in evidence:
        if ev.tool == "host_power_log":
            events += _sleeps(ev, window_end)
        elif ev.tool == "run_sql":
            sql = str(ev.args.get("sql", ""))
            if "groupUniqArrayIf(detail" in sql:
                events += _disconnects(ev)
            elif "trades_vs_median" in sql:
                events += _latency(ev)
    events.sort(key=lambda e: (e.start, e.kind))
    counters = {"sleep": 0, "disconnect": 0, "latency": 0}
    prefix = {"sleep": "S", "disconnect": "D", "latency": "L"}
    for e in events:
        counters[e.kind] += 1
        e.id = f"{prefix[e.kind]}{counters[e.kind]}"
    _relate(events)
    return events


def render(events: list[Event]) -> list[str]:
    """时间线的文字行。事件太多时，没有和睡眠、断线对上的孤立延迟尖峰只列前几个，其余给个数。"""
    if len(events) <= MAX_EVENTS:
        return [e.line() for e in events]
    keep = [e for e in events if e.kind != "latency" or e.related]
    rest = [e for e in events if e not in keep]
    room = max(MAX_EVENTS - len(keep), 0)
    shown = sorted(keep + rest[:room], key=lambda e: (e.start, e.kind))
    lines = [e.line() for e in shown]
    if len(rest) > room:
        lines.append(f"另有 {len(rest) - room} 个延迟尖峰附近没有睡眠和断线，未逐个列出。")
    return lines


def root_window(report: dict[str, Any], events: list[Event]) -> tuple[dict[str, Any], str | None]:
    """root_event 填了时间线里的事件：返回按该事件起止改写 window 的报告副本；编号不存在时返回复核意见。"""
    rid = report.get("root_event")
    if not rid:
        return report, None
    hit = next((e for e in events if e.id == str(rid).strip()), None)
    if hit is None:
        ids = "、".join(e.id for e in events) or "（时间线为空）"
        return report, (
            f"root_event 填的 {rid} 不在事件时间线里（现有 {ids}）；"
            "根因不是时间线里的事件就不要填 root_event。"
        )
    out = dict(report)
    out["window"] = {"start": _iso(hit.start), "end": _iso(hit.end)}
    return out, None

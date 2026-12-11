"""主机电源日志（design §15.2）：读事先导出的 `pmset -g log` 文本，只留睡眠、唤醒事件。

不执行任何命令，只读配置路径下的文件。输出只含时间（UTC）、事件类型、原因（固定白名单）、供电，
不含主机名、用户名、进程号和进程名、UUID、路径：这些内容会发给外部大模型。
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ticktrace.agent.errors import INVALID_ARGUMENT, NOT_FOUND, SERVICE_UNAVAILABLE, AgentToolError

# 一行：本地时间、时区偏移、事件类型（列宽补空格后接制表符）、说明。"Wake Requests" 这类只隔一个空格，不匹配
LINE_RE = re.compile(
    r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) ([+-]\d{4}) (Sleep|Wake|DarkWake)(?:\s{2,}|\t)\s*(.*)$"
)
SLEEP_REASON_RE = re.compile(r"due to '([^']{1,60})'")
POWER_RE = re.compile(r"Using (AC|Batt|BATT)\b")

# 入睡原因：系统给出的固定说法，白名单之外一律记 other
SLEEP_REASONS = frozenset(
    {
        "Clamshell Sleep",
        "Maintenance Sleep",
        "Idle Sleep",
        "Software Sleep",
        "Sleep Service Back to Sleep",
        "Notification Wake Back to Sleep",
        "Power Button Sleep",
        "Low Power Sleep",
        "Thermal Emergency Sleep",
    }
)

# 唤醒原因：原始日志里的硬件触发源映射成几个标签；导出后的文本直接写标签，同样能解析回来
WAKE_REASONS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("lid", re.compile(r"\blid\b")),
    ("user_activity", re.compile(r"UserActivity|HID Activity|user_activity")),
    ("notification", re.compile(r"Notification|notification")),
    ("maintenance", re.compile(r"rtc/Maintenance|\bmaintenance\b")),
    ("sleep_service", re.compile(r"rtc/SleepService|sleep_service")),
    ("network", re.compile(r"wifibt|\bnetwork\b")),
    ("power_adapter", re.compile(r"USB-C_plug|power_adapter")),
    ("power_button", re.compile(r"PWR\.?BUTTON|pwrbtn|power_button", re.IGNORECASE)),
)

KINDS = {"Sleep": "sleep", "Wake": "wake", "DarkWake": "darkwake"}

# 两段睡眠之间的完整唤醒短于这个秒数时，并成同一个睡眠时段（例如通知点亮屏幕几秒又睡回去）
BRIEF_WAKE_S = 60
MAX_FILE_BYTES = 64 << 20
MAX_WINDOW = timedelta(days=7)
# 窗口开始时主机可能已经在睡：往前多读这么久，找到这段睡眠真正的起点
LOOKBACK = timedelta(days=2)
MAX_EVENTS_KEPT = 100_000


@dataclass(frozen=True, slots=True)
class PowerEvent:
    ts: datetime
    offset: str
    kind: str
    reason: str
    power: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ts": _iso(self.ts),
            "kind": self.kind,
            "reason": self.reason,
            "power": self.power,
        }


def _iso(ts: datetime) -> str:
    return ts.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _wake_reason(text: str) -> str:
    labels = [name for name, pat in WAKE_REASONS if pat.search(text)]
    return ",".join(labels) if labels else "other"


def parse_line(line: str) -> PowerEvent | None:
    """解析一行；不是睡眠、唤醒事件的行返回 None。原始说明只用来取原因，不保留。"""
    m = LINE_RE.match(line.rstrip("\r\n"))
    if m is None:
        return None
    local, offset, typ, text = m.groups()
    ts = datetime.strptime(f"{local} {offset}", "%Y-%m-%d %H:%M:%S %z").astimezone(UTC)
    kind = KINDS[typ]
    if kind == "sleep":
        found = SLEEP_REASON_RE.search(text)
        reason = found.group(1) if found and found.group(1) in SLEEP_REASONS else "other"
    else:
        reason = _wake_reason(text.split(" Using ")[0])
        if kind == "wake" and text.startswith("DarkWake to FullWake"):
            reason = f"from_darkwake,{reason}"
    pm = POWER_RE.search(text)
    power = None if pm is None else ("ac" if pm.group(1) == "AC" else "battery")
    return PowerEvent(ts, offset, kind, reason, power)


def format_line(ev: PowerEvent) -> str:
    """导出用的清洗后文本：格式与原始日志相同（本地时间加偏移），说明里只有白名单字段。"""
    tz = datetime.strptime(ev.offset, "%z").tzinfo
    local = ev.ts.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")
    typ = {v: k for k, v in KINDS.items()}[ev.kind]
    using = {"ac": " Using AC", "battery": " Using Batt", None: ""}[ev.power]
    if ev.kind == "sleep":
        text = f"Entering Sleep state due to '{ev.reason}'{using}"
    elif ev.reason.startswith("from_darkwake,"):
        text = f"DarkWake to FullWake from Deep Idle due to {ev.reason.split(',', 1)[1]}{using}"
    else:
        text = f"{typ} from Deep Idle due to {ev.reason}{using}"
    return f"{local} {ev.offset} {typ:<20}\t{text}"


def sanitize(lines: Iterable[str], since: datetime | None = None) -> Iterator[str]:
    """把原始 `pmset -g log` 清洗成只含睡眠、唤醒事件白名单字段的文本（`ticktrace oncall export-power`）。"""
    for line in lines:
        ev = parse_line(line)
        if ev is not None and (since is None or ev.ts >= since):
            yield format_line(ev)


def _read_lines(path: Path, max_bytes: int) -> tuple[Iterator[str], bool]:
    """文件太大时只读末尾 max_bytes（排查的通常是最近的事），丢掉被截断的第一行。"""
    size = path.stat().st_size
    f = path.open("r", encoding="utf-8", errors="replace")
    truncated = size > max_bytes
    if truncated:
        f.seek(size - max_bytes)
        f.readline()

    def gen() -> Iterator[str]:
        with f:
            yield from f

    return gen(), truncated


@dataclass(slots=True)
class _Period:
    start: datetime
    sleep_reason: str
    end: datetime | None = None
    wake_reason: str | None = None
    darkwakes: int = 0
    brief_wakes: int = 0
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        hours = None if self.end is None else round((self.end - self.start).total_seconds() / 3600, 2)
        return {
            "start": _iso(self.start),
            "end": None if self.end is None else _iso(self.end),
            "hours": hours,
            "sleep_reason": self.sleep_reason,
            "wake_reason": self.wake_reason,
            "maintenance_darkwakes": self.darkwakes,
            "brief_full_wakes_merged": self.brief_wakes,
        }

    def overlaps(self, start: datetime, end: datetime) -> bool:
        return self.start < end and (self.end is None or self.end > start)


def asleep_periods(events: list[PowerEvent]) -> list[_Period]:
    """睡眠时段：从睡眠开始到下一次完整唤醒；期间的维护唤醒（DarkWake）只计数。

    两段之间的完整唤醒短于 BRIEF_WAKE_S 时并成一段，记入 brief_full_wakes_merged。
    """
    raw: list[_Period] = []
    cur: _Period | None = None
    for ev in events:
        if ev.kind == "sleep":
            if cur is None:
                cur = _Period(ev.ts, ev.reason)
        elif ev.kind == "darkwake":
            if cur is not None:
                cur.darkwakes += 1
        elif cur is not None:
            cur.end, cur.wake_reason = ev.ts, ev.reason
            raw.append(cur)
            cur = None
    if cur is not None:
        raw.append(cur)
    merged: list[_Period] = []
    for p in raw:
        last = merged[-1] if merged else None
        if last is not None and last.end is not None and (p.start - last.end).total_seconds() < BRIEF_WAKE_S:
            last.end, last.wake_reason = p.end, p.wake_reason
            last.darkwakes += p.darkwakes
            last.brief_wakes += 1
        else:
            merged.append(p)
    return merged


def host_power_log(
    path: Path | None,
    start: datetime,
    end: datetime,
    *,
    include_darkwake: bool,
    min_minutes: int,
    max_events: int,
    max_bytes: int = MAX_FILE_BYTES,
) -> dict[str, Any]:
    if path is None:
        raise AgentToolError(
            SERVICE_UNAVAILABLE, "没有配置电源日志文件（TICKTRACE_HOST_POWER_LOG），无法查看主机睡眠记录"
        )
    start, end = (t if t.tzinfo else t.replace(tzinfo=UTC) for t in (start, end))
    if end <= start:
        raise AgentToolError(INVALID_ARGUMENT, "end 必须晚于 start")
    if end - start > MAX_WINDOW:
        raise AgentToolError(INVALID_ARGUMENT, "时间窗口不能超过 7 天")
    if not path.is_file():
        raise AgentToolError(NOT_FOUND, "电源日志文件不存在，请先导出（ticktrace oncall export-power）")
    try:
        lines, file_truncated = _read_lines(path, max_bytes)
        # 睡眠时段用往前多读 LOOKBACK 的事件来算，事件列表和计数只用窗口内的
        context: list[PowerEvent] = []
        for line in lines:
            ev = parse_line(line)
            if ev is not None and start - LOOKBACK <= ev.ts < end and len(context) < MAX_EVENTS_KEPT:
                context.append(ev)
    except OSError as exc:
        raise AgentToolError(SERVICE_UNAVAILABLE, "电源日志文件读不出来") from exc
    context.sort(key=lambda e: e.ts)
    events = [e for e in context if e.ts >= start]
    periods = [p for p in asleep_periods(context) if p.overlaps(start, end)]
    long_periods = [
        p for p in periods if p.end is None or (p.end - p.start).total_seconds() >= min_minutes * 60
    ]
    shown = [
        e
        for e in events
        if include_darkwake
        or (e.kind == "wake")
        or (e.kind == "sleep" and e.reason not in ("Maintenance Sleep", "Sleep Service Back to Sleep"))
    ]
    counts = {k: sum(1 for e in events if e.kind == k) for k in ("sleep", "wake", "darkwake")}
    payload: dict[str, Any] = {
        "query": {"start": _iso(start), "end": _iso(end), "min_minutes": min_minutes},
        "counts": counts,
        "asleep_periods": [p.as_dict() for p in long_periods],
        "short_periods_omitted": len(periods) - len(long_periods),
        "events": [e.as_dict() for e in shown[:max_events]],
        "events_truncated": len(shown) > max_events,
        "note": (
            "时间为 UTC。asleep_periods 是从入睡到下一次完整唤醒（wake）的时段，期间的维护唤醒（darkwake）"
            f"只计数；两段之间不到 {BRIEF_WAKE_S // 60} 分钟的完整唤醒已并入同一段。"
            "睡眠期间用户进程（含容器）暂停运行。与窗口有重叠的睡眠时段按真实起止给出，起点可能早于窗口；"
            "end 为 null 表示到窗口结束时还在睡。"
        ),
    }
    if not include_darkwake:
        payload["note"] += "events 未列出维护唤醒及其后的维护性入睡，include_darkwake=true 可列出。"
    if file_truncated:
        payload["file_truncated"] = f"文件超过 {max_bytes >> 20} MiB，只读了末尾部分"
    if not events:
        payload["note"] += "窗口内没有任何睡眠、唤醒记录（日志可能没有覆盖这段时间）。"
    return payload

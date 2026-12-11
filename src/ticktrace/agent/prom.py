"""从 Prometheus HTTP API 读取告警规则、正在触发的告警和阈值（design §9、§14.1）。"""

from __future__ import annotations

import re
from typing import Any

import httpx

from ticktrace.agent.errors import SERVICE_UNAVAILABLE, AgentToolError

# 规则表达式末尾的比较：`... > 1000`、`up == 0`
_THRESHOLD = re.compile(r"(==|!=|>=|<=|>|<)\s*(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*$")


def parse_threshold(expr: str) -> dict[str, Any] | None:
    m = _THRESHOLD.search(expr.strip())
    if not m:
        return None
    value = float(m.group(2))
    return {"op": m.group(1), "value": int(value) if value.is_integer() else value}


def _num(v: Any) -> float | str | None:
    try:
        return round(float(v), 3)
    except (TypeError, ValueError):
        return None if v is None else str(v)


class Prometheus:
    def __init__(self, base_url: str, *, timeout: float = 5.0, http: httpx.Client | None = None) -> None:
        self._http = http if http is not None else httpx.Client(base_url=base_url, timeout=timeout)

    def alert_rules(self) -> list[dict[str, Any]]:
        try:
            resp = self._http.get("/api/v1/rules", params={"type": "alert"})
            body = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AgentToolError(SERVICE_UNAVAILABLE, "Prometheus 不可用，暂时取不到告警") from exc
        if resp.status_code != 200 or body.get("status") != "success":
            raise AgentToolError(SERVICE_UNAVAILABLE, "Prometheus 返回错误，暂时取不到告警")
        rules: list[dict[str, Any]] = []
        for group in body.get("data", {}).get("groups", []):
            for rule in group.get("rules", []):
                if rule.get("type", "alerting") == "alerting":
                    rules.append({**rule, "group": group.get("name", "")})
        return rules


def summarize(rules: list[dict[str, Any]], include_rules: bool) -> dict[str, Any]:
    """正在触发（firing）和等待中（pending，条件已满足但未到 for 时长）的告警，带阈值。"""
    alerts: list[dict[str, Any]] = []
    for rule in rules:
        threshold = parse_threshold(str(rule.get("query", "")))
        for a in rule.get("alerts", []):
            labels = {k: v for k, v in a.get("labels", {}).items() if k not in ("alertname", "severity")}
            alerts.append(
                {
                    "alert": rule.get("name"),
                    "state": a.get("state"),
                    "severity": a.get("labels", {}).get("severity"),
                    "labels": labels,
                    "value": _num(a.get("value")),
                    "threshold": threshold,
                    "for_s": rule.get("duration", 0),
                    "active_at": a.get("activeAt"),
                    "summary": a.get("annotations", {}).get("summary"),
                }
            )
    alerts.sort(key=lambda x: (x["state"] != "firing", str(x["alert"]), str(x["labels"])))
    out: dict[str, Any] = {
        "firing": sum(1 for a in alerts if a["state"] == "firing"),
        "pending": sum(1 for a in alerts if a["state"] == "pending"),
        "alerts": alerts,
        "rules_total": len(rules),
    }
    if include_rules:
        out["rules"] = [
            {
                "alert": r.get("name"),
                "state": r.get("state"),
                "severity": r.get("labels", {}).get("severity"),
                "expr": r.get("query"),
                "threshold": parse_threshold(str(r.get("query", ""))),
                "for_s": r.get("duration", 0),
                "summary": r.get("annotations", {}).get("summary"),
            }
            for r in rules
        ]
    return out

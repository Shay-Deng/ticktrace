"""值班 Agent 的职责范围（design §15.9）：延迟告警和延迟问题不处理，由代码直接判为范围外，不调用模型。

原因：多轮测评里延迟告警的根因定位一直最不稳，改进后在没见过的新题上也没有提升（design §15.7、§15.8）。
延迟告警规则本身照常在 Prometheus 里触发，延迟分位数照常每天计算；只是值班 Agent 不对延迟下结论，由人工处理。
"""

from __future__ import annotations

import json
import re

from ticktrace.oncall.report import Evidence

# 不在范围内的告警（deploy/prometheus/rules/ticktrace.yml 里的规则名）
OUT_OF_SCOPE_ALERTS = frozenset({"LatencyP99High"})
# 值班人员的问题里出现这些词就算延迟问题
LATENCY_QUESTION_RE = re.compile(r"延迟|latency", re.IGNORECASE)
NOTE = (
    "采集延迟（LatencyP99High 告警和延迟问题）不在值班 Agent 的范围内，请人工查看延迟面板和 latency_daily。"
)


def firing_alerts(evidence: list[Evidence]) -> list[str]:
    """规则先取的 active_alerts 里正在触发的告警名。"""
    names: list[str] = []
    for ev in evidence:
        if ev.tool != "active_alerts" or not ev.ok:
            continue
        # 输出里有像指令的文字时，末尾会追加一段安全提示：只解析开头的 JSON
        try:
            payload, _ = json.JSONDecoder().raw_decode(ev.text)
        except ValueError:
            continue
        if not isinstance(payload, dict):
            continue
        for a in payload.get("alerts") or []:
            if a.get("state") == "firing":
                names.append(str(a.get("alert")))
    return names


def out_of_scope_reason(*, question: str | None, alert: bool, alerts: list[str]) -> str | None:
    """问题问的是延迟，或者告警触发而正在触发的只有延迟告警：返回范围外的理由；否则返回 None。

    每日检查不受影响；告警里同时有别的告警时照常排查，延迟告警只记录、不分析。
    """
    if question and LATENCY_QUESTION_RE.search(question):
        return "值班人员的问题涉及采集延迟。" + NOTE
    if alert and not question and alerts and all(a in OUT_OF_SCOPE_ALERTS for a in alerts):
        return f"正在触发的告警只有 {'、'.join(sorted(set(alerts)))}。" + NOTE
    return None

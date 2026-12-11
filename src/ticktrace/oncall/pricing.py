"""模型单价与费用计算（design §15.1）。

单价取自阿里云百炼官方价格页（北京地域原价，元/百万 token），按单次请求的输入 token 数分档：
https://help.aliyun.com/zh/model-studio/model-pricing 、https://help.aliyun.com/zh/model-studio/qwen3-7-flash
与官方页不一致时以官方页为准并改这里。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Tier:
    # 单次请求输入 token 不超过这个数时用本档
    max_input: int
    input_per_m: float
    output_per_m: float


@dataclass(frozen=True, slots=True)
class Price:
    model: str
    tiers: tuple[Tier, ...]
    source: str

    def tier(self, prompt_tokens: int) -> Tier:
        for t in self.tiers:
            if prompt_tokens <= t.max_input:
                return t
        return self.tiers[-1]

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        """一次请求的费用（元）。"""
        t = self.tier(prompt_tokens)
        return (prompt_tokens * t.input_per_m + completion_tokens * t.output_per_m) / 1_000_000


PRICES: dict[str, Price] = {
    "qwen3.7-flash": Price(
        "qwen3.7-flash",
        (
            Tier(32_000, 0.2, 0.8),
            Tier(256_000, 0.6, 2.4),
            Tier(1_000_000, 1.2, 4.8),
        ),
        "https://help.aliyun.com/zh/model-studio/qwen3-7-flash",
    ),
    "qwen3.8-flash": Price(
        "qwen3.8-flash",
        (Tier(1_000_000, 0.8, 2.7),),
        "https://help.aliyun.com/zh/model-studio/qwen3-8-flash",
    ),
}

DEFAULT_MODEL = "qwen3.7-flash"


def price_of(model: str) -> Price:
    if model not in PRICES:
        known = "、".join(PRICES)
        raise ValueError(f"没有 {model} 的单价，请先在 oncall/pricing.py 按官方价格页补上（已有：{known}）")
    return PRICES[model]

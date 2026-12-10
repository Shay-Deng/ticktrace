"""测试公共夹具。"""

from __future__ import annotations

import os

import pytest

# 测试一律使用独立的库，绝不写入正式库 ticktrace（连续运行期间正式库在持续采集）
os.environ["TICKTRACE_CH_DB"] = os.environ.get("TICKTRACE_TEST_CH_DB", "ticktrace_test")

from ticktrace.core import Lineage, Source


@pytest.fixture
def lineage() -> Lineage:
    return Lineage(Source.WS, "test-conn", "raw/test.jsonl.gz", 0, "b1")

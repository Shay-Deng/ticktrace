"""测试公共夹具。"""

from __future__ import annotations

import pytest

from ticktrace.core import Lineage, Source


@pytest.fixture
def lineage() -> Lineage:
    return Lineage(Source.WS, "test-conn", "raw/test.jsonl.gz", 0, "b1")

"""重放日志：记录“已在原始层、但没能进入标准层”的报文位置（design §6.1）。

队列满时丢弃的内存消息、数据库长时间不可用时被丢弃的批次，都把原始层位置追加到这里；
重放协程在数据库恢复后读取这些位置，从原始层重新解析入库（G1 保证重放不产生重复）。
"""

from __future__ import annotations

import json
import os
from pathlib import Path


class ReplayJournal:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.processing = path.with_name(path.name + ".processing")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.added = 0

    def add(self, positions: list[tuple[str, int]], reason: str) -> None:
        if not positions:
            return
        with self.path.open("a", encoding="utf-8") as f:
            for raw_file, offset in positions:
                f.write(json.dumps({"f": raw_file, "o": offset, "why": reason}) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self.added += len(positions)

    def take(self) -> list[tuple[str, int, str]]:
        """取出待重放的位置。上次处理中断留下的 .processing 会先被并入。"""
        if self.path.exists():
            with self.path.open("rb") as src, self.processing.open("ab") as dst:
                dst.write(src.read())
            self.path.unlink()
        if not self.processing.exists():
            return []
        out = []
        seen = set()
        for line in self.processing.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            key = (str(obj["f"]), int(obj["o"]))
            if key in seen:
                continue
            seen.add(key)
            out.append((key[0], key[1], str(obj["why"])))
        return out

    def done(self) -> None:
        if self.processing.exists():
            self.processing.unlink()

    def pending(self) -> bool:
        return self.path.exists() or self.processing.exists()

"""A 股原始响应的最小追加写入器（design §5.1）。

主线正在 `ticktrace.raw` 中实现正式的原始层。这里只提供 A 股入库需要的窄接口：
打开一个段 → 逐条追加 → 封存（gzip、fsync、sha256、MANIFEST、chmod 0444）→ 按偏移读回。
记录编码、清单字段与主线保持一致，合并时可以直接换成 `ticktrace.raw.store` 的实现。
"""

from __future__ import annotations

import fcntl
import gzip
import hashlib
import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PART_SUFFIX = ".part"
SEALED_SUFFIX = ".jsonl.gz"
MANIFEST = "MANIFEST.jsonl"
_READ_ONLY = 0o444


@dataclass(frozen=True, slots=True)
class RawRecord:
    """一条原始记录。text 为数据源返回的一行原文，query 为请求参数。"""

    recv_ns: int
    conn_id: str
    text: str
    query: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class RawPos:
    """记录在原始层中的位置：相对 raw 根目录的路径、解压后字节流中的起始偏移。"""

    raw_file: str
    offset: int


@dataclass(frozen=True, slots=True)
class SealedSegment:
    raw_file: str
    sha256: str
    bytes: int
    records: int
    first_recv_ns: int
    last_recv_ns: int


def encode_record(rec: RawRecord) -> bytes:
    """一条记录编码成一行 JSON（与主线 `raw.store.encode_record` 相同的字段与顺序）。"""
    obj: dict[str, Any] = {"r": rec.recv_ns, "c": rec.conn_id, "m": rec.text}
    if rec.query is not None:
        obj["q"] = rec.query
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def decode_record(line: bytes) -> RawRecord:
    obj = json.loads(line)
    return RawRecord(int(obj["r"]), str(obj["c"]), str(obj["m"]), obj.get("q"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _append_manifest(root: Path, entry: dict[str, Any]) -> None:
    # 多个进程可能同时封存，用 flock 串行化追加
    line = (json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n").encode()
    with (root / MANIFEST).open("ab") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


class SegmentWriter:
    """一个原始段：`{root}/{group}/{YYYY-MM-DD}/{start_ns}.jsonl.gz`。

    追加阶段写明文 `.part`；`seal()` 之后文件只读。一次 A 股拉取只开一个段，数据量很小，
    所以不做按时间的 flush/轮转，封存前统一 fsync。
    """

    def __init__(self, root: Path, group: str, start_ns: int) -> None:
        day = datetime.fromtimestamp(start_ns / 1e9, UTC).strftime("%Y-%m-%d")
        final = root / group / day / f"{start_ns}{SEALED_SUFFIX}"
        final.parent.mkdir(parents=True, exist_ok=True)
        self.root = root
        self.final = final
        self.part = final.with_name(final.name + PART_SUFFIX)
        self.raw_file = final.relative_to(root).as_posix()
        self._f = self.part.open("xb")
        self._offset = 0
        self._records = 0
        self._first = 0
        self._last = 0

    def append(self, rec: RawRecord) -> RawPos:
        data = encode_record(rec)
        pos = RawPos(self.raw_file, self._offset)
        self._f.write(data)
        self._offset += len(data)
        if self._records == 0:
            self._first = rec.recv_ns
        self._last = rec.recv_ns
        self._records += 1
        return pos

    def seal(self) -> SealedSegment | None:
        """压缩、fsync、计算 sha256、登记清单、设为只读。空段直接删除并返回 None。"""
        self._f.flush()
        os.fsync(self._f.fileno())
        self._f.close()
        if self._records == 0:
            self.part.unlink()
            return None
        tmp = self.final.with_name(self.final.name + ".tmp")
        with self.part.open("rb") as src, gzip.open(tmp, "wb", compresslevel=6) as dst:
            for chunk in iter(lambda: src.read(1 << 20), b""):
                dst.write(chunk)
        with tmp.open("rb") as f:
            os.fsync(f.fileno())
        tmp.rename(self.final)
        seg = SealedSegment(
            self.raw_file,
            sha256_file(self.final),
            self.final.stat().st_size,
            self._records,
            self._first,
            self._last,
        )
        _append_manifest(
            self.root,
            {
                "path": seg.raw_file,
                "sha256": seg.sha256,
                "bytes": seg.bytes,
                "records": seg.records,
                "first_recv_ns": seg.first_recv_ns,
                "last_recv_ns": seg.last_recv_ns,
                "kind": "segment",
                "sealed_at": datetime.now(UTC).isoformat(),
            },
        )
        self.final.chmod(_READ_ONLY)
        self.part.unlink()
        return seg


def iter_lines(root: Path, raw_file: str) -> Iterator[tuple[int, int, RawRecord]]:
    """按顺序读取一个已封存的段，产出 (解压后偏移, 该行字节数, 记录)。"""
    offset = 0
    with gzip.open(root / raw_file, "rb") as f:
        for line in f:
            yield offset, len(line), decode_record(line)
            offset += len(line)


def iter_records(root: Path, raw_file: str) -> Iterator[tuple[int, RawRecord]]:
    """按顺序读取一个已封存的段，产出 (解压后偏移, 记录)。"""
    for offset, _, rec in iter_lines(root, raw_file):
        yield offset, rec


def read_manifest(root: Path) -> list[dict[str, Any]]:
    path = root / MANIFEST
    if not path.exists():
        return []
    with path.open("rb") as f:
        return [json.loads(ln) for ln in f if ln.strip()]

"""原始层：交易所报文原样落盘、分段封存、清单与校验（design §5.1，保证 G4）。

- 活动段：`*.jsonl.part`，明文追加，定期 flush/fsync。
- 封存：压缩为 `.jsonl.gz` → fsync → 计算 sha256 → 追加 MANIFEST.jsonl → chmod 0444 → 删除 `.part`。
- 偏移：记录在**解压后**字节流中的起始位置。活动段与封存后的文件偏移一致。
- 文件内的 raw_file 一律是相对 raw 根目录的路径，且在追加时就确定为封存后的最终文件名。
"""

from __future__ import annotations

import fcntl
import gzip
import hashlib
import json
import os
import shutil
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any, cast

PART_SUFFIX = ".part"
SEALED_SUFFIX = ".jsonl.gz"
MANIFEST = "MANIFEST.jsonl"
_READ_ONLY = 0o444


@dataclass(frozen=True, slots=True)
class RawRecord:
    """原始层中的一条记录。text 为交易所原始文本，query 为请求参数（WS 推送为 None）。"""

    recv_ns: int
    conn_id: str
    text: str
    query: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class RawPos:
    """一条记录在原始层中的位置（写入标准层的 raw_file / raw_offset）。"""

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
    """一条记录编码成一行 JSON。ensure_ascii=False 保证原文字符不被转义改写。"""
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


def append_manifest(root: Path, entry: dict[str, Any]) -> None:
    """追加清单一行。多个进程可能同时写，用 flock 串行化并 fsync。"""
    root.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n").encode()
    with (root / MANIFEST).open("ab") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def read_manifest(root: Path) -> list[dict[str, Any]]:
    path = root / MANIFEST
    if not path.exists():
        return []
    with path.open("rb") as f:
        return [json.loads(ln) for ln in f if ln.strip()]


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def seal_part(root: Path, part: Path) -> SealedSegment | None:
    """把一个 `.part` 活动段封存成只读 `.jsonl.gz` 并登记清单。空段直接删除，返回 None。

    崩溃恢复也走这里：如果 `.gz` 已存在且已登记，说明上次封存已完成，只删除残留的 `.part`。
    """
    final = part.with_name(part.name.removesuffix(PART_SUFFIX))
    rel = final.relative_to(root).as_posix()
    if final.exists():
        if any(e.get("path") == rel for e in read_manifest(root)):
            part.unlink()
            return None
        # 压缩完成但未登记：重新从 .part 生成，覆盖不完整的产物
        final.chmod(0o644)
        final.unlink()
    records = 0
    first = last = 0
    with part.open("rb") as src:
        for line in src:
            if not line.endswith(b"\n"):
                # 崩溃时最后一行可能只写了一半：截掉不完整的尾行，它不属于任何已处理的数据
                break
            rec = decode_record(line)
            if records == 0:
                first = rec.recv_ns
            last = rec.recv_ns
            records += 1
    if records == 0:
        part.unlink()
        return None
    tmp = final.with_name(final.name + ".tmp")
    with part.open("rb") as src, gzip.open(tmp, "wb", compresslevel=6) as dst:
        remaining = records
        for line in src:
            if remaining == 0:
                break
            dst.write(line)
            remaining -= 1
    with tmp.open("rb") as f:
        os.fsync(f.fileno())
    tmp.rename(final)
    _fsync_dir(final.parent)
    seg = SealedSegment(rel, sha256_file(final), final.stat().st_size, records, first, last)
    append_manifest(
        root,
        {
            "path": rel,
            "sha256": seg.sha256,
            "bytes": seg.bytes,
            "records": seg.records,
            "first_recv_ns": first,
            "last_recv_ns": last,
            "kind": "segment",
            "sealed_at": datetime.now(UTC).isoformat(),
        },
    )
    final.chmod(_READ_ONLY)
    part.unlink()
    return seg


def recover_parts(root: Path) -> list[SealedSegment]:
    """封存 root 下所有残留的 `.part`（进程崩溃后启动时调用）。"""
    sealed = []
    for part in sorted(root.rglob(f"*{PART_SUFFIX}")):
        seg = seal_part(root, part)
        if seg is not None:
            sealed.append(seg)
    return sealed


class RawWriter:
    """单个分组（如 `okx/ws/business`）的追加写入器。非线程安全，由一个协程独占使用。

    append 只写进用户态缓冲；maybe_flush 按时间/条数 flush，并按时间 fsync。
    轮转只切换文件，封存（压缩、哈希）由调用方决定在当前线程还是工作线程执行。
    """

    def __init__(
        self,
        root: Path,
        group: str,
        name_prefix: str,
        *,
        rotate_seconds: float = 900.0,
        rotate_bytes: int = 64 << 20,
        flush_seconds: float = 0.2,
        flush_records: int = 1000,
        fsync_seconds: float = 1.0,
        clock_ns: Callable[[], int] = time.time_ns,
    ) -> None:
        self.root = root
        self.group = group
        self.prefix = name_prefix
        self.rotate_ns = int(rotate_seconds * 1e9)
        self.rotate_bytes = rotate_bytes
        self.flush_ns = int(flush_seconds * 1e9)
        self.flush_records = flush_records
        self.fsync_ns = int(fsync_seconds * 1e9)
        self.clock_ns = clock_ns
        self._f: Any = None
        self._part: Path | None = None
        self._raw_file = ""
        self._offset = 0
        self._opened_ns = 0
        self._last_flush_ns = 0
        self._last_fsync_ns = 0
        self._pending = 0
        self.bytes_written = 0

    def _open(self, now_ns: int) -> None:
        day = datetime.fromtimestamp(now_ns / 1e9, UTC).strftime("%Y-%m-%d")
        directory = self.root / self.group / day
        directory.mkdir(parents=True, exist_ok=True)
        final = directory / f"{self.prefix}-{now_ns}{SEALED_SUFFIX}"
        self._part = final.with_name(final.name + PART_SUFFIX)
        self._raw_file = final.relative_to(self.root).as_posix()
        self._f = self._part.open("ab", buffering=1 << 20)
        self._offset = 0
        self._opened_ns = now_ns
        self._last_flush_ns = now_ns
        self._last_fsync_ns = now_ns

    def append(self, rec: RawRecord) -> RawPos:
        """追加一条记录，返回其位置。"""
        now = self.clock_ns()
        if self._f is None:
            self._open(now)
        data = encode_record(rec)
        pos = RawPos(self._raw_file, self._offset)
        self._f.write(data)
        self._offset += len(data)
        self.bytes_written += len(data)
        self._pending += 1
        return pos

    def maybe_flush(self) -> bool:
        """按策略 flush/fsync。返回 True 表示应该轮转（由调用方执行 rotate）。"""
        if self._f is None:
            return False
        now = self.clock_ns()
        if self._pending >= self.flush_records or now - self._last_flush_ns >= self.flush_ns:
            self._f.flush()
            self._pending = 0
            self._last_flush_ns = now
        if now - self._last_fsync_ns >= self.fsync_ns:
            self._f.flush()
            os.fsync(self._f.fileno())
            self._last_fsync_ns = now
        return now - self._opened_ns >= self.rotate_ns or self._offset >= self.rotate_bytes

    def rotate(self) -> Path | None:
        """关闭当前活动段并返回其路径（待封存）。下一次 append 会开启新段。"""
        if self._f is None:
            return None
        self._f.flush()
        os.fsync(self._f.fileno())
        self._f.close()
        part = self._part
        self._f = None
        self._part = None
        return part

    def close(self) -> SealedSegment | None:
        part = self.rotate()
        return seal_part(self.root, part) if part is not None else None


@contextmanager
def _open_segment(root: Path, raw_file: str) -> Iterator[IO[bytes]]:
    """打开一个原始段的解压后字节流；未封存时打开 `.part`。"""
    final = root / raw_file
    if final.exists():
        with gzip.open(final, "rb") as gz:
            yield cast(IO[bytes], gz)
    else:
        with final.with_name(final.name + PART_SUFFIX).open("rb") as f:
            yield f


def iter_records(root: Path, raw_file: str) -> Iterator[tuple[int, RawRecord]]:
    """按顺序读取一个原始段，产出 (偏移, 记录)。段未封存时读取 `.part`（忽略不完整尾行）。"""
    offset = 0
    with _open_segment(root, raw_file) as f:
        for line in f:
            if not line.endswith(b"\n"):
                break
            yield offset, decode_record(line)
            offset += len(line)


def read_at(root: Path, raw_file: str, offset: int) -> RawRecord:
    """读取指定偏移的一条记录（用于逐行回指校验）。"""
    with _open_segment(root, raw_file) as f:
        f.seek(offset)
        line = f.readline()
    if not line.endswith(b"\n"):
        raise ValueError(f"偏移 {offset} 处没有完整记录: {raw_file}")
    return decode_record(line)


def store_blob(root: Path, rel_path: str, src: Path, meta: dict[str, Any]) -> str:
    """把下载的原文件（如归档 zip）原样放进原始层并登记清单，返回 sha256。

    目标已存在且已登记时校验哈希一致后直接返回（幂等）；内容不一致视为原始层被篡改，报错。
    """
    dst = root / rel_path
    digest = sha256_file(src)
    entries = {e["path"]: e for e in read_manifest(root)}
    if dst.exists():
        known = entries.get(rel_path)
        if known is None or known["sha256"] != digest or sha256_file(dst) != digest:
            raise RuntimeError(f"原始层文件已存在但内容或登记不一致: {rel_path}")
        return digest
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    shutil.copyfile(src, tmp)
    with tmp.open("rb") as f:
        os.fsync(f.fileno())
    tmp.rename(dst)
    _fsync_dir(dst.parent)
    entry = {"path": rel_path, "sha256": digest, "bytes": dst.stat().st_size, "kind": "blob"}
    entry.update(meta)
    entry["sealed_at"] = datetime.now(UTC).isoformat()
    append_manifest(root, entry)
    dst.chmod(_READ_ONLY)
    return digest


@dataclass(frozen=True, slots=True)
class VerifyReport:
    checked: int
    bad_hash: list[str]
    missing: list[str]
    writable: list[str]
    unregistered: list[str]

    @property
    def ok(self) -> bool:
        return not (self.bad_hash or self.missing or self.writable or self.unregistered)


def verify(root: Path) -> VerifyReport:
    """全量复核原始层：清单中的每个文件哈希一致、只读；目录里没有未登记的封存文件。"""
    entries = read_manifest(root)
    bad, missing, writable = [], [], []
    registered = set()
    for e in entries:
        rel = e["path"]
        registered.add(rel)
        path = root / rel
        if not path.exists():
            missing.append(rel)
            continue
        if path.stat().st_mode & 0o222:
            writable.append(rel)
        if sha256_file(path) != e["sha256"]:
            bad.append(rel)
    unregistered = []
    for path in root.rglob("*"):
        if not path.is_file() or path.name == MANIFEST:
            continue
        if path.name.endswith((PART_SUFFIX, ".tmp")):
            continue
        rel = path.relative_to(root).as_posix()
        if rel not in registered:
            unregistered.append(rel)
    return VerifyReport(len(entries), bad, missing, writable, sorted(unregistered))

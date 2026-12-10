"""A 股原始层写入器（design §5.1）：偏移、封存、清单、只读。"""

from __future__ import annotations

import gzip
import hashlib
import stat
from pathlib import Path

import pytest

from ticktrace.ashare.rawlog import (
    RawRecord,
    SegmentWriter,
    decode_record,
    encode_record,
    iter_lines,
    iter_records,
    read_manifest,
)

START_NS = 1_796_925_412_887_039_000


def _records() -> list[RawRecord]:
    return [
        RawRecord(
            START_NS + i,
            "baostock:query_adjust_factor",
            f'{{"code":"sh.60000{i}","v":"中文"}}',
            {"i": str(i)},
        )
        for i in range(3)
    ]


def test_encode_decode_roundtrip() -> None:
    rec = _records()[0]
    line = encode_record(rec)
    assert line.endswith(b"\n")
    assert decode_record(line) == rec
    # 没有请求参数时不写 q 字段
    assert b'"q"' not in encode_record(RawRecord(1, "c", "m"))


def test_seal_offsets_manifest_readonly(tmp_path: Path) -> None:
    w = SegmentWriter(tmp_path, "baostock/adj_factor", START_NS)
    positions = [w.append(r) for r in _records()]
    assert w.raw_file == f"baostock/adj_factor/2026-12-10/{START_NS}.jsonl.gz"
    seg = w.seal()
    assert seg is not None
    final = tmp_path / seg.raw_file
    assert not w.part.exists()
    assert stat.S_IMODE(final.stat().st_mode) == 0o444
    assert seg.sha256 == hashlib.sha256(final.read_bytes()).hexdigest()
    assert (seg.records, seg.first_recv_ns, seg.last_recv_ns) == (3, START_NS, START_NS + 2)
    # 偏移指向解压后字节流中每条记录的起点
    data = gzip.decompress(final.read_bytes())
    for pos, rec in zip(positions, _records(), strict=True):
        assert data[pos.offset :].startswith(encode_record(rec))
    assert [o for o, _ in iter_records(tmp_path, seg.raw_file)] == [p.offset for p in positions]
    lengths = [n for _, n, _ in iter_lines(tmp_path, seg.raw_file)]
    assert sum(lengths) == len(data)
    manifest = read_manifest(tmp_path)
    assert len(manifest) == 1
    assert manifest[0]["path"] == seg.raw_file
    assert manifest[0]["sha256"] == seg.sha256
    assert manifest[0]["records"] == 3


def test_empty_segment_removed(tmp_path: Path) -> None:
    w = SegmentWriter(tmp_path, "baostock/k_daily", START_NS)
    assert w.seal() is None
    assert not w.part.exists()
    assert read_manifest(tmp_path) == []


def test_segment_never_overwrites(tmp_path: Path) -> None:
    SegmentWriter(tmp_path, "g", START_NS)
    with pytest.raises(FileExistsError):
        SegmentWriter(tmp_path, "g", START_NS)

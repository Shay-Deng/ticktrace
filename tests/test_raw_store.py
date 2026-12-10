"""原始层：落盘、偏移、封存、崩溃恢复、篡改检测（design §5.1，保证 G4）。"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from ticktrace.raw.store import (
    PART_SUFFIX,
    RawRecord,
    RawWriter,
    decode_record,
    encode_record,
    iter_records,
    read_at,
    read_manifest,
    recover_parts,
    seal_part,
    store_blob,
    verify,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_796_923_000_000_000_000

    def __call__(self) -> int:
        return self.now


def make_writer(
    root: Path, clock: FakeClock, rotate_seconds: float = 900.0, rotate_bytes: int = 64 << 20
) -> RawWriter:
    return RawWriter(
        root,
        "okx/ws/public",
        "conn1",
        rotate_seconds=rotate_seconds,
        rotate_bytes=rotate_bytes,
        clock_ns=clock,
    )


def test_encode_roundtrip_keeps_text_bytes_exact() -> None:
    text = '{"arg":{"channel":"books"},"data":[{"asks":[["1","2","0","3"]]}]}  中文'
    rec = RawRecord(5, "c", text, {"after": "9"})
    line = encode_record(rec)
    assert line.endswith(b"\n")
    assert decode_record(line) == rec


def test_append_offsets_and_read_back(tmp_path: Path) -> None:
    clock = FakeClock()
    w = make_writer(tmp_path, clock)
    positions = [w.append(RawRecord(i, "c", f"msg-{i}")) for i in range(5)]
    # 未到 flush 间隔时不落盘；推进时钟后 flush
    clock.now += 10**9
    w.maybe_flush()
    # 未封存时可以从 .part 读
    assert [r.text for _, r in iter_records(tmp_path, positions[0].raw_file)] == [
        f"msg-{i}" for i in range(5)
    ]
    seg = w.close()
    assert seg is not None
    assert seg.records == 5
    assert (seg.first_recv_ns, seg.last_recv_ns) == (0, 4)
    got = list(iter_records(tmp_path, seg.raw_file))
    assert [off for off, _ in got] == [p.offset for p in positions]
    assert read_at(tmp_path, seg.raw_file, positions[3].offset).text == "msg-3"
    final = tmp_path / seg.raw_file
    assert final.stat().st_mode & 0o777 == 0o444
    assert not final.with_name(final.name + PART_SUFFIX).exists()
    (entry,) = read_manifest(tmp_path)
    assert entry["path"] == seg.raw_file
    assert entry["records"] == 5
    assert verify(tmp_path).ok


def test_rotation_by_time_and_size(tmp_path: Path) -> None:
    clock = FakeClock()
    w = make_writer(tmp_path, clock, rotate_seconds=10, rotate_bytes=10_000)
    w.append(RawRecord(1, "c", "a"))
    assert not w.maybe_flush()
    clock.now += 11 * 10**9
    assert w.maybe_flush()
    part = w.rotate()
    assert part is not None
    clock.now += 1
    pos = w.append(RawRecord(2, "c", "x" * 20_000))
    assert w.maybe_flush()
    assert pos.raw_file != part.name
    assert seal_part(tmp_path, part) is not None
    assert w.close() is not None
    assert len(read_manifest(tmp_path)) == 2


def test_recover_truncated_part(tmp_path: Path) -> None:
    clock = FakeClock()
    w = make_writer(tmp_path, clock)
    w.append(RawRecord(1, "c", "ok-1"))
    w.append(RawRecord(2, "c", "ok-2"))
    part = w.rotate()
    assert part is not None
    # 模拟崩溃：尾部写了半行
    with part.open("ab") as f:
        f.write(b'{"r":3,"c":"c","m":"half')
    (seg,) = recover_parts(tmp_path)
    assert seg.records == 2
    assert [r.text for _, r in iter_records(tmp_path, seg.raw_file)] == ["ok-1", "ok-2"]
    # 再次恢复无事可做
    assert recover_parts(tmp_path) == []


def test_recover_after_crash_between_compress_and_manifest(tmp_path: Path) -> None:
    clock = FakeClock()
    w = make_writer(tmp_path, clock)
    w.append(RawRecord(1, "c", "a"))
    part = w.rotate()
    assert part is not None
    final = part.with_name(part.name.removesuffix(PART_SUFFIX))
    # 压缩产物已存在但未登记（崩溃在登记清单之前）：恢复时重新生成并登记
    with gzip.open(final, "wb") as f:
        f.write(b"garbage")
    (seg,) = recover_parts(tmp_path)
    assert seg.records == 1
    assert verify(tmp_path).ok


def test_seal_empty_part_is_removed(tmp_path: Path) -> None:
    part = tmp_path / "g" / "x.jsonl.gz.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(b"")
    assert seal_part(tmp_path, part) is None
    assert not part.exists()
    assert make_writer(tmp_path, FakeClock()).rotate() is None


def test_verify_detects_tamper_and_orphans(tmp_path: Path) -> None:
    clock = FakeClock()
    w = make_writer(tmp_path, clock)
    w.append(RawRecord(1, "c", "a"))
    seg = w.close()
    assert seg is not None
    path = tmp_path / seg.raw_file
    path.chmod(0o644)
    path.write_bytes(gzip.compress(b'{"r":1,"c":"c","m":"b"}\n'))
    (tmp_path / "orphan.zip").write_bytes(b"x")
    rep = verify(tmp_path)
    assert rep.bad_hash == [seg.raw_file]
    assert rep.writable == [seg.raw_file]
    assert rep.unregistered == ["orphan.zip"]
    path.unlink()
    assert verify(tmp_path).missing == [seg.raw_file]


def test_store_blob_idempotent_and_tamper(tmp_path: Path) -> None:
    root = tmp_path / "raw"
    src = tmp_path / "a.zip"
    src.write_bytes(b"zipdata")
    d1 = store_blob(root, "okx/archive/a.zip", src, {"recv_ns": 1})
    d2 = store_blob(root, "okx/archive/a.zip", src, {"recv_ns": 2})
    assert d1 == d2
    assert len(read_manifest(root)) == 1
    assert json.loads((root / "MANIFEST.jsonl").read_text())["recv_ns"] == 1
    src.write_bytes(b"other")
    with pytest.raises(RuntimeError, match="不一致"):
        store_blob(root, "okx/archive/a.zip", src, {})


def test_read_at_rejects_bad_offset(tmp_path: Path) -> None:
    w = make_writer(tmp_path, FakeClock())
    pos = w.append(RawRecord(1, "c", "abc"))
    seg = w.close()
    assert seg is not None
    with pytest.raises(ValueError, match="完整记录"):
        read_at(tmp_path, pos.raw_file, 10_000)

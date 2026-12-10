"""OKX 官方逐笔日归档：下载进原始层、按字节偏移流式读取（design §2.2、§6.4）。"""

from __future__ import annotations

import tempfile
import time
import zipfile
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import httpx

from ticktrace.raw.store import read_manifest, store_blob
from ticktrace.sources.okx.parse import ARCHIVE_HEADER

URL_TEMPLATE = "https://static.okx.com/cdn/okex/traderecords/trades/daily/{ymd}/{inst}-trades-{day}.zip"


def archive_url(inst_id: str, day: date) -> str:
    return URL_TEMPLATE.format(ymd=day.strftime("%Y%m%d"), inst=inst_id, day=day.isoformat())


def archive_rel_path(inst_id: str, day: date) -> str:
    return f"okx/archive/trades/{inst_id}/{day.isoformat()}.zip"


class ArchiveNotReadyError(RuntimeError):
    """归档尚未发布（HTTP 404）。文档写 T+2 发布，调度任务应稍后重试。"""


def download(raw_root: Path, inst_id: str, day: date, *, timeout: float = 120.0) -> tuple[str, int]:
    """下载归档到原始层，返回 (相对路径, 下载完成时间 ns)。已下载过则直接返回清单中的记录。"""
    rel = archive_rel_path(inst_id, day)
    for e in read_manifest(raw_root):
        if e["path"] == rel:
            return rel, int(e["recv_ns"])
    url = archive_url(inst_id, day)
    tmp_root = raw_root.parent / "tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
        dst = Path(tmp) / "download.zip"
        with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as r:
            if r.status_code == 404:
                raise ArchiveNotReadyError(f"归档尚未发布: {url}")
            r.raise_for_status()
            with dst.open("wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
        recv_ns = time.time_ns()
        # 下载结果必须是完整可读的 zip，否则不进原始层
        with zipfile.ZipFile(dst) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeError(f"归档损坏: {url} 成员 {bad}")
        store_blob(
            raw_root,
            rel,
            dst,
            {"url": url, "inst_id": inst_id, "date": day.isoformat(), "recv_ns": recv_ns, "source": "okx"},
        )
    return rel, recv_ns


def iter_csv_rows(zip_path: Path) -> Iterator[tuple[int, list[str]]]:
    """流式读取归档 CSV，产出 (该行在解压后 CSV 中的字节偏移, 字段列表)。

    归档字段不含引号和逗号，直接按逗号切分；表头不符时报错，避免静默解析错列。
    """
    with zipfile.ZipFile(zip_path) as zf:
        members = [n for n in zf.namelist() if n.endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"归档应恰好包含一个 CSV: {members}")
        with zf.open(members[0]) as stream:
            header = stream.readline()
            offset = len(header)
            # 文档提到旧文件表头可能混有中文，这里只接受当前格式，遇到旧格式时显式失败
            cols = tuple(header.decode("utf-8-sig").strip().split(","))
            if cols != ARCHIVE_HEADER:
                raise ValueError(f"归档表头不符: {cols}")
            for line in stream:
                text = line.decode("utf-8").rstrip("\r\n")
                if text:
                    yield offset, text.split(",")
                offset += len(line)


def read_row_at(zip_path: Path, offset: int) -> list[str]:
    """读取归档 CSV 中指定字节偏移处的一行（逐行回指校验用，G4）。"""
    with zipfile.ZipFile(zip_path) as zf:
        (member,) = [n for n in zf.namelist() if n.endswith(".csv")]
        with zf.open(member) as stream:
            stream.seek(offset)
            line = stream.readline()
    return line.decode("utf-8").rstrip("\r\n").split(",")

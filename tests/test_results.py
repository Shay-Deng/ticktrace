"""结果文件不记录本机路径（results.py）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from ticktrace import results


def test_argv_paths_are_relative(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    (repo / "data" / "raw").mkdir(parents=True)
    home = tmp_path / "home"
    (home / "x").mkdir(parents=True)
    monkeypatch.chdir(repo)
    monkeypatch.setattr(Path, "home", staticmethod(lambda: home))
    argv = [
        "prog",
        "--raw",
        str(repo / "data" / "raw"),
        "--other",
        str(home / "x"),
        "--root",
        str(repo),
        "/opt/y",
        "--n",
        "3",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    out = results.write_result(tmp_path / "r.json", str(repo / "s.py"), {"v": 1})
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["argv"] == ["--raw", "data/raw", "--other", "~/x", "--root", ".", "/opt/y", "--n", "3"]
    assert str(tmp_path) not in out.read_text(encoding="utf-8")

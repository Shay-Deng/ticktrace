"""发给外部模型前的文本清洗（design §15.2）：本机用户名、主机名、家目录路径换成占位符。

工具输出本来只有行情和运维数据，这里是第二道防线：万一某段日志、错误信息带出了本机信息，也不会发出去。
"""

from __future__ import annotations

import contextlib
import getpass
import re
import socket
from functools import lru_cache
from pathlib import Path

HOME_PATH_RE = re.compile(r"(/Users|/home)/[^/\s\"']+")


@lru_cache(maxsize=1)
def _local_names() -> tuple[str, ...]:
    names: set[str] = set()
    with contextlib.suppress(KeyError, OSError):
        names.add(getpass.getuser())
    host = socket.gethostname()
    names.update({host, host.split(".")[0]})
    # 太短的名字（如 "a"）会误伤正常文本，不替换
    return tuple(sorted((n for n in names if len(n) >= 3), key=len, reverse=True))


def scrub(text: str, names: tuple[str, ...] | None = None) -> str:
    home = str(Path.home())
    if home and home != "/":
        text = text.replace(home, "<home>")
    text = HOME_PATH_RE.sub(r"\1/<user>", text)
    for n in names if names is not None else _local_names():
        text = re.sub(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", "<local>", text, flags=re.IGNORECASE)
    return text

"""命令行：`ticktrace api serve`（design §13）。"""

# 子命令按需延迟导入，避免每次启动命令行都加载 FastAPI、uvicorn

from __future__ import annotations

import argparse
from typing import Any


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    # factory=True：每个工作进程各自调用 create_app()，各有一份缓存和连接池
    uvicorn.run(
        "ticktrace.api.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        workers=args.workers,
        access_log=not args.no_access_log,
        log_level="info",
    )
    return 0


def register(sub: Any) -> None:
    parser = sub.add_parser("api", help="只读数据查询服务（design §13）")
    api = parser.add_subparsers(dest="sub", required=True)
    serve = api.add_parser("serve", help="启动 HTTP 服务，OpenAPI 文档在 /docs")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=18000)
    serve.add_argument("--workers", type=int, default=1, help="uvicorn 工作进程数")
    serve.add_argument("--no-access-log", action="store_true", help="关闭逐请求日志（压测时用）")
    serve.set_defaults(handler=_serve)

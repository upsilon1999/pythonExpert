"""M06-L05 L2 实验应用：演示多阶段镜像瘦身、非 root 运行、多 Worker 与 Nginx 负载均衡。

路径：demos/M06/L05/app.py
"""

from __future__ import annotations

import getpass
import os
import socket
from typing import Any

from fastapi import FastAPI, Response, status

app = FastAPI(title="M06-L05 Container & Nginx Lab", version="1.0.0")


@app.get("/whoami")
async def whoami() -> dict[str, Any]:
    """返回当前处理请求的容器节点、进程 PID 与操作系统运行用户。"""
    return {
        "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
        "os_user": getpass.getuser(),
        "uid": os.getuid() if hasattr(os, "getuid") else -1,
    }


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """存活探针（Liveness）：零外部 I/O，只证明应用进程与事件循环活着。"""
    return {"status": "alive", "instance": os.getenv("INSTANCE_NAME", socket.gethostname())}


@app.get("/readyz")
async def readyz(response: Response) -> dict[str, str]:
    """就绪探针（Readiness）：检查服务是否准备好接收真实业务流量。"""
    is_ready = os.getenv("APP_READY", "true").lower() == "true"
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": "APP_READY is false"}
    return {"status": "ready", "instance": os.getenv("INSTANCE_NAME", socket.gethostname())}


@app.get("/large-json")
async def large_json() -> dict[str, Any]:
    """返回约 20 KB 的重复结构 JSON，用于实测 Nginx Gzip 压缩带宽收益。"""
    items = [
        {
            "sku": f"GPU-RTX-5090-{i:04d}",
            "title": "限量秒杀旗舰显卡（生产级容器化高可用测试商品）",
            "price": "12999.00",
            "category": "graphics-card",
            "in_stock": True,
        }
        for i in range(150)
    ]
    return {
        "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
        "count": len(items),
        "items": items,
    }

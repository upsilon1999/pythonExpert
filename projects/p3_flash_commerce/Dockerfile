# ==============================================================================
# P3-flash-commerce 生产级多阶段构建 Dockerfile（MS-4 v3.1.0）
# 路径：projects/p3_flash_commerce/Dockerfile
# 核心实践：
#   1. 多阶段构建（builder -> runtime）：构建与运行分离，镜像瘦身且剥离编译工具链
#   2. 精准层缓存：先装 requirements.txt 再拷贝业务代码，改代码重构建只需数秒
#   3. 最小权限安全：创建固定 UID/GID(10001) 非 root 用户 appuser 运行应用
#   4. 零外部工具健康检查：内置基于 Python stdlib urllib 的 /healthz 存活探针
#   5. 生产并发模型：Gunicorn Master 进程守护 + 多 UvicornWorker ASGI 异步并发
# ==============================================================================

# -------------------- Stage 1: builder（依赖装配与打包阶段）--------------------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# 创建独立虚拟环境，Stage 2 直接整包搬运即可，干净彻底
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 第 1 步（高复用缓存层）：仅安装生产第三方依赖
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 第 2 步（高频变动层）：仅安装本项目包（--no-deps 避免重复联网解析）
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps .


# -------------------- Stage 2: runtime（极简生产运行阶段）----------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PROMETHEUS_MULTIPROC_DIR="/tmp/prom_multiproc"

# 1. 创建固定 UID/GID 的非特权系统账号与 Prometheus 多进程指标共享目录
RUN groupadd --system --gid 10001 appgroup \
    && useradd --system --uid 10001 --gid appgroup --no-create-home appuser \
    && mkdir -p /tmp/prom_multiproc \
    && chown -R appuser:appgroup /tmp/prom_multiproc

WORKDIR /app

# 2. 从 builder 拷贝虚拟环境（包含已安装的 flash_commerce 包与全部生产依赖）
COPY --from=builder --chown=appuser:appgroup /opt/venv /opt/venv

# 3. 拷贝 Alembic 数据库迁移脚本与源码（支撑 migrate 一次性容器与清晰异常定位）
COPY --chown=appuser:appgroup alembic.ini ./
COPY --chown=appuser:appgroup alembic ./alembic
COPY --chown=appuser:appgroup src ./src

# 4. 切换为非 root 用户运行
USER appuser

EXPOSE 8000

# 5. 存活探针（Liveness）：调用零外部 I/O 的 /healthz
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)" || exit 1

# 6. Gunicorn 主进程守护 + 2 个 Uvicorn ASGI Worker（容器场景按分配核数调参）
#    --max-requests + jitter：定期优雅滚动重启 Worker，防范长跑期潜在内存碎片堆积
CMD [ \
    "gunicorn", "flash_commerce.main:app", \
    "-k", "uvicorn.workers.UvicornWorker", \
    "--workers", "2", \
    "--bind", "0.0.0.0:8000", \
    "--graceful-timeout", "30", \
    "--timeout", "60", \
    "--max-requests", "2000", \
    "--max-requests-jitter", "200", \
    "--access-logfile", "-", \
    "--error-logfile", "-" \
]

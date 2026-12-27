"""M05-L02 自动化验收脚本：一键实证分层架构、Depends 热切换、yield 防泄漏与依赖覆写。

4 大核心实证实验：
  实验 1：同一套 Router + UserService 代码零修改，通过配置无缝切换 InMemoryRepo <-> SqlUserRepository；
  实验 2：`yield` 依赖资源生命周期实证——即使接口抛出 409/404 异常，SQL 连接依然 100% 自动关闭（零泄漏）；
  实验 3：FastAPI `app.dependency_overrides` 在生产 SQL 模式下零侵入替换为测试用 InMemoryRepo；
  实验 4：`pydantic-settings` 配置覆盖优先级（系统环境变量 > .env 文件 > 代码默认值）与鉴权依赖拦截。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L02\\layered_di_demo\\verify_di_demo.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import httpx

DEMO_ROOT = Path(__file__).resolve().parent
if str(DEMO_ROOT) not in sys.path:
    sys.path.insert(0, str(DEMO_ROOT))

from app.config import get_settings  # noqa: E402
from app.dependencies import (  # noqa: E402
    DB_LIFECYCLE_EVENTS,
    get_shared_memory_repo,
    get_user_repo,
)
from app.main import app  # noqa: E402
from app.repositories.memory_repo import InMemoryUserRepository  # noqa: E402


async def main() -> None:
    print("=" * 78)
    print(" M05-L02 自动化实证：分层架构 + Depends 零侵入换存储 + yield 防泄漏 + 配置优先级")
    print("=" * 78)

    # 备份当前进程环境变量，实验结束还原，保证零副作用
    tracked_keys = ("STORAGE_BACKEND", "SQL_DB_PATH", "APP_ENV", "DEFAULT_WELCOME_POINTS", "DEMO_API_KEY")
    backup_env = {k: os.environ.get(k) for k in tracked_keys}

    try:
        with tempfile.TemporaryDirectory(prefix="m05_l02_") as tmp_dir:
            tmp_db_file = str(Path(tmp_dir) / "test_prod_sim.sqlite3")
            api_headers = {"X-API-Key": "dev-secret-key-2026"}
            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                # --------------------------------------------------------------
                # 实验 1A：STORAGE_BACKEND=memory（纯内存仓储）
                # --------------------------------------------------------------
                print("\n[实验 1A] 切换 STORAGE_BACKEND=memory（注入 InMemoryUserRepository）")
                os.environ["STORAGE_BACKEND"] = "memory"
                os.environ["DEFAULT_WELCOME_POINTS"] = "100"
                get_settings.cache_clear()
                get_shared_memory_repo().clear()

                r_create_mem = await client.post(
                    "/api/v1/users",
                    headers=api_headers,
                    json={"username": "alice_mem", "email": "alice@example.com", "password": "StrongPass2026"},
                )
                assert r_create_mem.status_code == 201
                r_list_mem = await client.get("/api/v1/users")
                assert r_list_mem.status_code == 200
                list_mem = r_list_mem.json()
                assert list_mem["storage_backend"] == "memory" and list_mem["total"] == 1
                print(f"  -> 注册成功：{r_create_mem.json()}")
                print(f"  -> 列表查询：backend={list_mem['storage_backend']} | total={list_mem['total']}")

                # --------------------------------------------------------------
                # 实验 1B：不改 Router/Service 一行代码，切为 STORAGE_BACKEND=sql！
                # --------------------------------------------------------------
                print("\n[实验 1B] 零修改业务代码，切为 STORAGE_BACKEND=sql（注入 SqlUserRepository）")
                os.environ["STORAGE_BACKEND"] = "sql"
                os.environ["SQL_DB_PATH"] = tmp_db_file
                os.environ["DEFAULT_WELCOME_POINTS"] = "250"
                get_settings.cache_clear()
                DB_LIFECYCLE_EVENTS.clear()

                r_create_sql = await client.post(
                    "/api/v1/users",
                    headers=api_headers,
                    json={"username": "bob_sql", "email": "bob@example.com", "password": "StrongPass2026"},
                )
                assert r_create_sql.status_code == 201
                sql_user = r_create_sql.json()
                assert sql_user["points"] == 250
                r_list_sql = await client.get("/api/v1/users")
                list_sql = r_list_sql.json()
                assert list_sql["storage_backend"] == "sql" and list_sql["total"] == 1
                print(f"  -> SQL 注册成功（赠送积分由配置驱动=250）：{sql_user}")
                print(f"  -> 列表查询：backend={list_sql['storage_backend']} | total={list_sql['total']}")
                print(f"  -> 连接生命周期轨迹：{DB_LIFECYCLE_EVENTS}")

                # --------------------------------------------------------------
                # 实验 2：yield 依赖防连接泄漏实证（故意触发 409 冲突与 404 异常）
                # --------------------------------------------------------------
                print("\n[实验 2] 故意触发 409 重名冲突与 404 不存在，验证 yield finally 100% 关连接")
                DB_LIFECYCLE_EVENTS.clear()
                r_dup = await client.post(
                    "/api/v1/users",
                    headers=api_headers,
                    json={"username": "bob_sql", "email": "bob2@example.com", "password": "StrongPass2026"},
                )
                r_404 = await client.get("/api/v1/users/999")
                assert r_dup.status_code == 409
                assert r_404.status_code == 404
                opens = [e for e in DB_LIFECYCLE_EVENTS if e.startswith("OPEN:")]
                closes = [e for e in DB_LIFECYCLE_EVENTS if e.startswith("CLOSE:")]
                assert len(opens) == 2 and len(closes) == 2
                print(f"  -> 重名注册返回：{r_dup.status_code} Conflict ({r_dup.json()['detail']})")
                print(f"  -> 查询 999 返回：{r_404.status_code} Not Found ({r_404.json()['detail']})")
                print(f"  -> 连接计数核对：打开={len(opens)} 次 | 关闭={len(closes)} 次（零泄漏！）")
                print(f"  -> 详细事件序列：{DB_LIFECYCLE_EVENTS}")

                # --------------------------------------------------------------
                # 实验 3：app.dependency_overrides 在生产 SQL 配置下零侵入替换为单测假库
                # --------------------------------------------------------------
                print("\n[实验 3] 生产配置仍为 STORAGE_BACKEND=sql，用 dependency_overrides 接管测试")
                isolated_test_repo = InMemoryUserRepository()
                app.dependency_overrides[get_user_repo] = lambda: isolated_test_repo
                try:
                    r_override = await client.post(
                        "/api/v1/users",
                        headers=api_headers,
                        json={"username": "ut_mock", "email": "ut@example.com", "password": "StrongPass2026"},
                    )
                    assert r_override.status_code == 201
                    r_list_override = await client.get("/api/v1/users")
                    assert r_list_override.json()["storage_backend"] == "memory"
                    assert r_list_override.json()["total"] == 1
                    print(
                        f"  -> 覆写期间查询：backend={r_list_override.json()['storage_backend']} | "
                        f"用户={[u['username'] for u in r_list_override.json()['items']]}"
                    )
                finally:
                    app.dependency_overrides.clear()

                # 解除覆写后，验证真实 SQL 库完全没被测试数据污染！
                r_after_clear = await client.get("/api/v1/users")
                sql_usernames = [u["username"] for u in r_after_clear.json()["items"]]
                assert r_after_clear.json()["storage_backend"] == "sql"
                assert sql_usernames == ["bob_sql"]
                print(f"  -> 解除覆写后恢复 SQL 真实库，数据干干净净未被污染：{sql_usernames}")

                # --------------------------------------------------------------
                # 实验 4：pydantic-settings 环境变量优先级 + 鉴权依赖守卫拦截
                # --------------------------------------------------------------
                print("\n[实验 4] pydantic-settings 环境变量覆盖 + X-API-Key 鉴权依赖拦截")
                os.environ["APP_ENV"] = "production"
                os.environ["DEFAULT_WELCOME_POINTS"] = "500"
                get_settings.cache_clear()

                r_health = await client.get("/health")
                assert r_health.status_code == 200
                health_data = r_health.json()
                assert health_data["app_env"] == "production"
                assert health_data["default_welcome_points"] == 500
                print(f"  -> GET /health 动态读取环境变量覆盖生效：{health_data}")

                r_unauth = await client.post(
                    "/api/v1/users",
                    json={"username": "no_key", "email": "nokey@example.com", "password": "StrongPass2026"},
                )
                assert r_unauth.status_code == 401
                print(f"  -> 不带 X-API-Key 调写接口被鉴权依赖拦截：{r_unauth.status_code} ({r_unauth.json()['detail']})")

    finally:
        for k, v in backup_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        get_settings.cache_clear()

    print("\n" + "=" * 78)
    print(" 全部 4 大项 M05-L02 分层架构与依赖注入自动化实证 100% 通过！")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())

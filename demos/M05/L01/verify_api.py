"""M05-L01 自动化验收脚本：一键实证 fastapi_basics_app.py 全部核心行为。

无需手工敲 10 次 curl，本脚本通过 httpx.AsyncClient + ASGITransport 直接在内存中
向 FastAPI 应用发送标准 HTTP 请求，完整验证：
  1. 未配 response_model 的敏感字段泄露事故 vs 配置 response_model=UserPublic 自动脱敏；
  2. RESTful 201 创建用户 + 自动去除首尾空格（str_strip_whitespace=True）；
  3. Pydantic v2 强校验（弱密码 / 密码不一致 / extra='forbid' 拦截伪造 is_admin 字段）；
  4. 静态路由 `/users/me` 优先于动态路由 `/users/{user_id}`；
  5. PATCH 局部更新（exclude_unset=True）与 DELETE 204 No Content；
  6. `/openapi.json` 自动生成 OpenAPI 3.1 契约且对外 Schema 零敏感字段。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L01\\verify_api.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

# 确保无论从哪个工作目录运行，都能稳稳导入同目录的 fastapi_basics_app.py
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from fastapi_basics_app import app, reset_demo_db  # noqa: E402


async def main() -> None:
    reset_demo_db()
    transport = httpx.ASGITransport(app=app)

    print("=" * 78)
    print(" M05-L01 自动化实证：Pydantic v2 强校验 + response_model 防泄密 + RESTful CRUD")
    print("=" * 78)

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # ----------------------------------------------------------------------
        # 实验 1：高危泄露事故 vs response_model 白名单脱敏
        # ----------------------------------------------------------------------
        print("\n[实验 1] 对比未配 response_model（泄露事故）vs response_model=UserPublic（安全脱敏）")
        leak_resp = await client.get("/api/v1/users/1/unsafe-leak")
        safe_resp = await client.get("/api/v1/users/1")
        assert leak_resp.status_code == 200
        assert safe_resp.status_code == 200

        leak_body = leak_resp.json()
        safe_body = safe_resp.json()
        print("  -> [反面教材] GET /api/v1/users/1/unsafe-leak 返回字段：", list(leak_body.keys()))
        print("     危险泄露内容：", {k: leak_body[k] for k in ("password_hash", "internal_risk_score", "is_admin")})
        assert "password_hash" in leak_body and "internal_risk_score" in leak_body

        print("  -> [安全标准] GET /api/v1/users/1 返回字段：", list(safe_body.keys()))
        print("     安全脱敏响应：", safe_body)
        assert "password_hash" not in safe_body
        assert "internal_risk_score" not in safe_body
        assert "is_admin" not in safe_body

        # ----------------------------------------------------------------------
        # 实验 2：POST 201 注册用户（自动去首尾空格 + 自动脱敏）
        # ----------------------------------------------------------------------
        print("\n[实验 2] POST /api/v1/users 正常注册（带首尾空格与大写邮箱自动归一化）")
        create_resp = await client.post(
            "/api/v1/users",
            json={
                "username": "  bob_dev  ",
                "email": "  Bob.Dev@Example.COM ",
                "nickname": "  后端练习生  ",
                "password": "StrongPass2026",
                "confirm_password": "StrongPass2026",
            },
        )
        assert create_resp.status_code == 201
        created = create_resp.json()
        print(f"  -> HTTP 状态码：{create_resp.status_code} Created")
        print("  -> 返回 JSON：", created)
        assert created["id"] == 2
        assert created["username"] == "bob_dev"
        assert created["email"] == "bob.dev@example.com"
        assert "password" not in created and "password_hash" not in created

        # ----------------------------------------------------------------------
        # 实验 3：Pydantic v2 三重校验防线（422 Unprocessable Entity）
        # ----------------------------------------------------------------------
        print("\n[实验 3] Pydantic v2 强校验自动拦截 3 类恶意/错误请求体（均返回 422）")
        bad_cases = [
            (
                "3a. 弱密码（缺少数字）",
                {
                    "username": "charlie",
                    "email": "charlie@example.com",
                    "password": "OnlyLettersPassword",
                    "confirm_password": "OnlyLettersPassword",
                },
            ),
            (
                "3b. 两次密码不一致（跨字段 @model_validator）",
                {
                    "username": "charlie",
                    "email": "charlie@example.com",
                    "password": "StrongPass2026",
                    "confirm_password": "DifferentPass2026",
                },
            ),
            (
                "3c. 批量赋值攻击：恶意夹带未声明字段 is_admin=True（extra='forbid'）",
                {
                    "username": "hacker_01",
                    "email": "hacker@example.com",
                    "password": "StrongPass2026",
                    "confirm_password": "StrongPass2026",
                    "is_admin": True,
                },
            ),
        ]
        for case_name, bad_payload in bad_cases:
            resp = await client.post("/api/v1/users", json=bad_payload)
            assert resp.status_code == 422
            first_err = resp.json()["detail"][0]
            print(
                f"  -> {case_name}\n"
                f"     状态码={resp.status_code} | 定位={first_err['loc']} | "
                f"类型={first_err['type']} | 原因={first_err['msg']}"
            )

        # ----------------------------------------------------------------------
        # 实验 4：静态路由 `/users/me` 优先级 vs 动态参数类型校验
        # ----------------------------------------------------------------------
        print("\n[实验 4] 静态路由 `/users/me` 优先匹配 vs 非法路径参数 `/users/abc` 拦截")
        me_resp = await client.get("/api/v1/users/me")
        bad_id_resp = await client.get("/api/v1/users/abc")
        assert me_resp.status_code == 200 and me_resp.json()["username"] == "alice"
        assert bad_id_resp.status_code == 422
        print(f"  -> GET /api/v1/users/me  => {me_resp.status_code}（命中：{me_resp.json()['username']}）")
        print(f"  -> GET /api/v1/users/abc => {bad_id_resp.status_code}（int 类型校验拦截：{bad_id_resp.json()['detail'][0]['msg']}）")

        # ----------------------------------------------------------------------
        # 实验 5：PATCH 局部更新（exclude_unset=True）与 DELETE 204
        # ----------------------------------------------------------------------
        print("\n[实验 5] PATCH 局部更新仅改 nickname（保留原 email）+ DELETE 返回 204")
        patch_resp = await client.patch("/api/v1/users/2", json={"nickname": "资深后端候选人"})
        assert patch_resp.status_code == 200
        patched = patch_resp.json()
        assert patched["nickname"] == "资深后端候选人"
        assert patched["email"] == "bob.dev@example.com"  # 未传 email，原值稳稳保留！
        print("  -> PATCH /api/v1/users/2 => 200 OK，更新后：", patched)

        del_resp = await client.delete("/api/v1/users/2")
        assert del_resp.status_code == 204 and del_resp.text == ""
        after_del_resp = await client.get("/api/v1/users/2")
        assert after_del_resp.status_code == 404
        print(f"  -> DELETE /api/v1/users/2 => {del_resp.status_code} No Content（响应体为空）")
        print(f"  -> 再次 GET /api/v1/users/2 => {after_del_resp.status_code} Not Found（{after_del_resp.json()['detail']}）")

        # ----------------------------------------------------------------------
        # 实验 6：OpenAPI 3.1 契约自动生成检查
        # ----------------------------------------------------------------------
        print("\n[实验 6] 检视自动生成的 OpenAPI 3.1 规范（/openapi.json）")
        openapi_resp = await client.get("/openapi.json")
        assert openapi_resp.status_code == 200
        spec = openapi_resp.json()
        public_props = list(spec["components"]["schemas"]["UserPublic"]["properties"].keys())
        print(f"  -> OpenAPI 版本：{spec['openapi']} | 已自动收录路径数：{len(spec['paths'])}")
        print(f"  -> Swagger UI 展示的 UserPublic 字段：{public_props}")
        assert "password_hash" not in public_props

    print("\n" + "=" * 78)
    print(" 全部 6 项 M05-L01 自动化实证断言 100% 通过！")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())

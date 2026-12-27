# M05-L04｜身份认证与权限控制：密码学基础、JWT 与 RBAC（+ 启动项目 3 MS-1）

> **所属阶段**：M05 现代 Python Web 工程化实战（第 4 / 7 单元｜**`L2~L3` · 旗舰项目 3 `P3-flash-commerce` 正式启航！**）  
> **前置依赖**：`M05-L02`（分层架构与 `Depends` 依赖注入）、`M05-L03`（SQLAlchemy 2.0 Async + Alembic）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M05/L04/jwt_rbac_demo/jwt_tamper_and_rbac_lab.py`（L2/L3 核心安全实证：MD5 vs 慢哈希、JWT 透明解剖与 `role=admin` 篡改秒拒、双 Token 轮换与 `jti` 吊销、RBAC 精准区分 `401` vs `403`）
> - `projects/p3_flash_commerce/`（**正式启动旗舰项目 3 MS-1**：完整用户注册/登录、Argon2id/scrypt 慢哈希、PyJWT 双 Token + Redis 黑名单吊销、RBAC 角色守卫与 Alembic 0001 迁移！）

---

## 0. 本节学习导航与知识点难度分析

从今天开始，我们将正式起航贯穿后期全程的 **旗舰项目 3——`P3-flash-commerce`（高并发秒杀与订单履约后端系统）**！

在写下第一条商品和下单代码之前，后端工程师必须先给整座系统装上最坚固的安全防盗门。任何生产级 API 都要回答两个彼此独立的核心安全问题：
1. **身份认证（Authentication，简称 AuthN）**：“**你是谁？**” —— 通过账号密码登录换取凭证，未登录或凭证造假/过期时返回 **`401 Unauthorized`**；
2. **权限控制 / 授权（Authorization，简称 AuthZ）**：“**你有权干这件事吗？**” —— 哪怕你已经合法登录了，但你只是普通买家（`user`），试图访问管理员审计接口或配置秒杀库存，系统必须坚决返回 **`403 Forbidden`**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **密码严禁明文 / MD5：加盐慢哈希（Argon2id / bcrypt / scrypt）** | `L2` | ① 把**哈希（Hash，单向不可逆指纹）**和**加密（Encryption，拿密钥可双向解密还原）**混为一谈；② 觉得“我用 MD5 或 SHA-256 算一下不就变成乱码了吗？”——完全不知道 MD5 **算得太快**（1 万次只需 5 ms！）且**相同密码密文完全一样**，黑客拿**彩虹表（Rainbow Table，提前算好海量常见密码对应 MD5 的速查字典）**和显卡几秒就能反推整库密码！ |
| **Session vs JWT（Header / Payload / Signature 原理与优劣）** | `L2` | **头号认知误区**：看到 JWT 是一长串乱码 `eyJhbGci...`，就误以为 JWT 把数据“加密”了，往 Payload 里塞手机号、身份证号甚至密码！真相是：JWT 的 Header 和 Payload **仅仅做了 Base64URL 编码（透明玻璃信封），任何人无需密钥 1 行代码就能看光明文！** JWT 真正保护的是通过 Signature（数字签名）保证**内容绝未被篡改**！ |
| **双 Token 机制（Access Token + Refresh Token 吊销思路）** | `L3` | 一直纳闷：**“既然 JWT 声称无状态、服务端不用存，那用户点了退出登录或者手机丢了，怎么立刻把已经发出去的 JWT 作废掉？”** —— 这正是 JWT 最大的架构痛点！工业界标准解法是 **短命 Access Token（15 分钟）+ 长命 Refresh Token（7 天，带唯一 `jti`）+ 刷新轮换（Rotation）+ Redis 带剩余 TTL 吊销黑名单**！ |
| **RBAC（基于角色的访问控制）依赖项封装** | `L2` | 不知道怎么用优雅的工程代码做权限拦截，结果在每个路由函数里手写重复的 `if user.role != "admin": raise ...`；其实利用 FastAPI 高阶依赖工厂 **`Depends(require_roles("admin", "operator"))`**，一行声明即可为任意接口加上零入侵权限守卫！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象（Windows 11 本地实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo（核心 L2/L3）：慢哈希防撞库 + JWT 伪造篡改秒拒 + 双 Token 吊销 + RBAC 401/403 实证** | **皇室火漆封蜡的透明玻璃信封（JWT）+ 游乐园双门票制（双 Token）**：<br>• 信封透明（Base64URL），路人都能读到里面的“持有者：alice，角色：普通游客”，但信封口盖着国王私印火漆（Signature）；黑客想把“普通游客”涂改成“管理员”，火漆瞬间崩裂被守卫秒拒 `401`！<br>• 进场手环（Access Token）每 15 分钟失效，凭身份证大票（Refresh Token）去服务台换新手环；一旦挂失注销（进 Redis 黑名单），旧大票立刻作废！ | `demos/M05/L04/jwt_rbac_demo/jwt_tamper_and_rbac_lab.py` | ① MD5 算 10,000 次仅 `5.16 ms` 且密文相同 vs 慢哈希单次 `34.3 ms` 且随机盐密文截然不同；<br>② 篡改 JWT 的 `role="admin"` 访问管理员接口 → 秒拒 **`401 InvalidSignatureError`**；<br>③ 拿 Refresh 冒充 Access、重放旧 Refresh、注销后续期全部秒拒 **`401`**；<br>④ 匿名→`401`、买家访管理员→`403`、运营访活动→`200` / 访管理员→`403`、管理员→`200`！ | 加盐内存困难慢哈希防 GPU/彩虹表；HMAC-SHA256 签名防篡改与算法白名单防 `alg=none`；Refresh Rotation + `jti` Redis TTL 黑名单；FastAPI 闭包依赖工厂实现 RBAC。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **筑牢密码学与 JWT 安全底线**：能清晰解释为什么严禁明文/MD5 存密码、为什么 JWT Payload 不能放敏感隐私，并能徒手写出安全验签代码（含算法白名单、`token_type` 校验与模糊登录错误防账号枚举）。
2. **落地双 Token 轮换与 RBAC 守卫**：吃透 Access + Refresh 双 Token 架构及 Redis 吊销黑名单，熟练编写 `Depends(require_roles(...))` 守卫并准确区分 `401` 与 `403`。
3. **成功启航旗舰项目 3（`P3-flash-commerce` MS-1）**：在本地跑通 `pytest -v`、Alembic `0001_create_users_table` 迁移与零漂移体检，并验通真实 PG 16 + Redis 7 下的注册/登录/刷新/注销/RBAC 全链路！

---

## 1. 环境准备：安装 `PyJWT` 与 `argon2-cffi`

> **现代选型说明（远离过时坑！）**：  
> 网上很多老教程还在教 `python-jose` 和 `passlib`——这两个老库已多年停止维护，在 Python 3.12+ 和新版 `bcrypt` 下频繁报兼容性错！FastAPI 官方文档早已全面切换为维护极活跃的 **`PyJWT`** 与 **`argon2-cffi`**（**OWASP（Open Worldwide Application Security Project，全球最权威的 Web 应用安全开放社区）** 排名第一的密码哈希算法 **Argon2id**）。

在 Windows 11 PowerShell 激活 `pyexpert`（或直接创建项目 3 专属环境 `conda env create -f .\projects\p3_flash_commerce\environment.yml`）并安装：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "PyJWT>=2.9,<3.0" "argon2-cffi>=23.1,<26.0"
```

验证安装：

```powershell
python -c "import jwt; print('PyJWT:', jwt.__version__)"
```

**预期终端输出**：

```text
PyJWT: 2.13.0
```

> **零阻力设计说明**：本节 Demo 与 P3 `security.py` 均优先使用 `argon2-cffi`（Argon2id）；即使你暂时还没装 `argon2-cffi`，代码也会自动回退到 Python 标准库自带的 **OpenSSL `hashlib.scrypt`**（同样是 OWASP 官方推荐的内存困难慢哈希算法！），绝不妥协安全性且 100% 开箱即跑！

---

## 2. 密码学底线与 JWT / 双 Token / RBAC 架构精讲（L2 / L3）

### 2.1 为什么存密码必须用“加盐内存困难慢哈希”？

1. **为什么绝不能“加密（Encrypt）”存密码？** 因为加密是可逆的！一旦黑客拿走数据库和密钥（或内部员工泄密），全站百万用户的真实明文密码瞬间裸奔，而大家在各大网站常共用同一密码，后果不堪设想！密码必须用**单向不可逆哈希**，连公司 CTO 也绝对不可能反推出用户原密码。
2. **为什么绝不能用 MD5 / SHA-256？** MD5 原本是为“校验大文件有没有下载损坏”设计的，追求极致速度——一块消费级显卡每秒能算几百亿次 MD5！再加上**彩虹表（Rainbow Table）**，弱密码毫秒告破。
3. **工业标准解法（Argon2id / bcrypt / scrypt）的三重护城河**：
   - **随机盐（Salt）**：每个用户每次设置密码时，系统随机生成 16 字节唯一乱码拼进密码里一起哈希，保证两个人都设 `"123456"` 存出来的密文也截然不同，彻底废掉彩虹表！
   - **刻意拖慢 + 内存困难（Memory-hard）**：单次哈希刻意消耗 `20~80 ms` 和数十 MB 内存——正常用户登录一次根本感觉不到 0.03 秒延迟，但黑客用 GPU 并行暴力猜解成本直接暴涨百万倍！
   - **常量时间比对（`hmac.compare_digest`）**：用 `==` 比对字符串会在第 1 个不匹配字符立刻返回，黑客可通过微秒级响应时间差逐字节猜密文（**时序攻击，Timing Attack**）；常量时间比对强制耗时恒定，彻底堵死 **侧信道漏洞（不直接硬破数学公式，而是靠响应耗时等物理旁路线索偷窥机密）**！
4. **顺手防住账号枚举攻击（Account Enumeration）**：登录失败时，无论“用户名不存在”还是“密码输错”，接口**必须统一返回完全相同的模糊提示 `"用户名或密码错误"`（401）**，绝不能告诉黑客“这个手机号已注册，只是密码不对”！

### 2.2 Session vs JWT，以及 JWT 三段式解剖

| 对比维度 | 传统 Session + Cookie（有状态） | JWT（JSON Web Token，无状态签名令牌） |
| :--- | :--- | :--- |
| **状态存放位置** | 服务端内存 / Redis 存 Session 字典，浏览器只拿一串 `session_id` | 用户 `sub`/`role`/`exp` 直接编码进令牌里发给客户端，每次放 `Authorization: Bearer <token>` 带来 |
| **横向扩展能力** | 多台服务器必须共享中心 Redis 查 Session（每次请求 1 次 Redis 读） | 天然无状态！任意微服务节点只要有密钥，**零数据库/Redis 查询**即可毫秒验签 |
| **移动端 / 跨域友好度** | Cookie 强绑定浏览器域，App/小程序适配麻烦 | 通用 HTTP Header，Web / iOS / Android / 小程序通吃 |
| **最大短板：主动踢下线** | 删掉 Redis 里的 Session 立刻生效（秒踢！） | **签发出去的 JWT 在 `exp` 到期前天然有效，无法直接撤销！** → 必须靠**双 Token 机制**破局！ |

**一张 JWT 长这样（用两个英文句点 `.` 隔开的三段 `Base64URL` 字符串——Base64URL 是把任意文本/二进制转成纯 URL 安全字符的公开可逆编码，毫无保密性！）**：
```text
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9 . eyJzdWIiOiIxMDAxIiwicm9sZSI6InVzZXIiLCJleHAiOjE3OTg... . SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c
         ▲ Header (头部)                           ▲ Payload (明文载荷，绝非加密！)                      ▲ Signature (数字签名防篡改！)
```
- **Signature 怎么算出来的？** 使用 **`HMAC_SHA256`（带服务端密钥的消息认证码签名算法）** 计算 `HMAC_SHA256(base64url(Header) + "." + base64url(Payload), JWT_SECRET_KEY)`。只要黑客改动 Payload 里哪怕 1 个字母（如把 `user` 改成 `admin`），他没有服务端机密 `JWT_SECRET_KEY`，就绝对算不出匹配的新签名！
- **JWT 载荷常见 3 字母标准字段 & HTTP 认证头速查**：
  - `sub`（Subject，主体）：存放用户唯一主键 ID（必须为字符串）；
  - `iat`（Issued At，签发时间）：Unix 秒级时间戳；
  - `exp`（Expiration Time，过期时间）：超过该时间戳验签自动报错；
  - `jti`（JWT ID）：每张令牌全球唯一的 UUID 编号，供 Redis 黑名单精准吊销；
  - `WWW-Authenticate: Bearer`：HTTP `401` 标准响应头，告诉客户端“请通过 `Authorization: Bearer <token>` 提交令牌”。
- **致命安全红线（`alg=none` 算法降级攻击）**：早期不少漏洞库允许黑客把 Header 改成 `{"alg": "none"}` 并删掉签名绕过验签！因此调用 `jwt.decode(...)` 时**必须显式传算法白名单 `algorithms=["HS256"]`**！（跨多团队微服务场景也可使用非对称算法 `RS256`：认证中心握私钥签发、其他业务服务只握公钥验签。）

### 2.3 双 Token 轮换 + Redis 吊销黑名单（L3 架构全流程）

```mermaid
sequenceDiagram
    autonumber
    participant C as 客户端 (浏览器/App)
    participant API as FastAPI 认证服务
    participant R as Redis 吊销黑名单

    C->>API: POST /api/v1/auth/login (账号 + 密码)
    API-->>C: 签发短命 Access Token (15m) + 长命 Refresh Token (7d, 带唯一 jti_1)
    C->>API: GET /api/v1/auth/me (Header: Bearer Access Token)
    API-->>C: 200 OK（零查 Redis，极速本地验签放行！）

    Note over C,API: 15 分钟后 Access Token 过期（401），客户端静默拿 Refresh Token 续期
    C->>API: POST /api/v1/auth/refresh (refresh_token: jti_1)
    API->>R: EXISTS p3:auth:revoked_jti:jti_1（检查是否已被吊销）
    R-->>API: 0（未被吊销）
    API->>R: SET p3:auth:revoked_jti:jti_1 1 EX <剩余秒数>（轮换作废旧 jti_1！）
    API-->>C: 颁发全新 Access Token + 新 Refresh Token (jti_2)

    Note over C,API: 用户点击退出登录（或黑客重放旧 jti_1）
    C->>API: POST /api/v1/auth/logout (refresh_token: jti_2)
    API->>R: SET p3:auth:revoked_jti:jti_2 1 EX <剩余秒数>
    API-->>C: 200 注销成功（旧 jti_1 与 jti_2 均永久失效，到期后 Redis 自动清理零内存泄漏！）
```

---

## 3. 核心安全实证 Lab：`jwt_tamper_and_rbac_lab.py`（L2 / L3 完整代码）

> **文件路径**：`demos/M05/L04/jwt_rbac_demo/jwt_tamper_and_rbac_lab.py`（零省略，与磁盘逐字节一致）

```python
"""M05-L04 核心 L2/L3 Demo：密码慢哈希对比 + JWT 篡改攻击实证 + 双 Token 吊销 + FastAPI RBAC 守卫。

4 大安全核心实证：
  实验 1：MD5 裸哈希（同密码同密文、毫秒算万次）vs 加盐内存困难慢哈希（Argon2id / scrypt）；
  实验 2：Base64URL 无密钥解剖 JWT 明文 + 黑客篡改 `role: user -> admin` 被服务端签名秒拒 401；
  实验 3：双 Token（Access + Refresh）续期轮换 + `jti` 吊销黑名单 + 防 Refresh 冒充 Access；
  实验 4：FastAPI RBAC 角色守卫 `require_roles(...)` 精准区分 `401 未认证` 与 `403 无权限`。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L04\\jwt_rbac_demo\\jwt_tamper_and_rbac_lab.py
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

# ==============================================================================
# 1. 密码慢哈希引擎（优先 Argon2id，未装 argon2-cffi 时无缝使用 OWASP 推荐标准库 scrypt）
# ==============================================================================
try:
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2.exceptions import VerifyMismatchError as _Argon2Mismatch

    _ARGON2 = _Argon2Hasher()
except ImportError:
    _ARGON2 = None
    _Argon2Mismatch = Exception  # type: ignore[assignment,misc]


def hash_password_slow(raw_password: str) -> str:
    """使用加盐内存困难慢哈希（Argon2id 或 OpenSSL scrypt）生成不可逆密码摘要。"""
    if _ARGON2 is not None:
        return _ARGON2.hash(raw_password)
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(raw_password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"$scrypt$n={n},r={r},p={p}${salt.hex()}${dk.hex()}"


def verify_password_slow(raw_password: str, stored_hash: str) -> bool:
    """使用常量时间比对校验密码，防御时序侧信道攻击。"""
    if stored_hash.startswith("$argon2") and _ARGON2 is not None:
        try:
            return bool(_ARGON2.verify(stored_hash, raw_password))
        except _Argon2Mismatch:
            return False
    if stored_hash.startswith("$scrypt$"):
        _, _scheme, params_str, salt_hex, expected_hex = stored_hash.split("$", maxsplit=4)
        kv = dict(item.split("=") for item in params_str.split(","))
        actual = hashlib.scrypt(
            raw_password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(kv["n"]),
            r=int(kv["r"]),
            p=int(kv["p"]),
            dklen=32,
        )
        return hmac.compare_digest(actual.hex(), expected_hex)
    return False


# ==============================================================================
# 2. JWT 签发、验签与 Refresh Token 吊销黑名单（生产环境黑名单存 Redis 带 TTL！）
# ==============================================================================
JWT_SECRET_KEY = "demo-only-super-long-random-secret-key-at-least-32-bytes-2026"
JWT_ALGORITHM = "HS256"

# 模拟 Redis 吊销黑名单：记录被退出登录或已轮换作废的 Refresh Token jti
REVOKED_REFRESH_JTIS: set[str] = set()


def create_token(
    *,
    subject: str,
    username: str,
    role: str,
    token_type: str,
    expires_delta: timedelta,
) -> tuple[str, str]:
    now = datetime.now(UTC)
    jti = uuid.uuid4().hex
    payload = {
        "sub": subject,
        "username": username,
        "role": role,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    encoded = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded, jti


def decode_and_verify_token(token: str, *, expected_type: str) -> dict[str, object]:
    """严格校验签名、过期时间、算法白名单与 token_type，缺一不可！"""
    try:
        payload: dict[str, object] = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],  # 安全铁律：必须显式传算法白名单，防 alg=none 攻击！
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token 已过期，请刷新或重新登录") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"无效或被篡改的 Token（{type(exc).__name__}）",
        ) from exc

    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token 类型不匹配：预期 {expected_type!r}，实际 {payload.get('type')!r}",
        )
    return payload


def decode_jwt_payload_without_secret(token: str) -> dict[str, object]:
    """证明 JWT Payload 仅仅是 Base64URL 编码（透明玻璃信封，任何人无需密钥即可偷看！）。"""
    parts = token.split(".")
    payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))


# ==============================================================================
# 3. FastAPI RBAC 鉴权依赖与演示接口
# ==============================================================================
app = FastAPI(title="M05-L04 JWT 与 RBAC 安全实验室", version="1.0.0")
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class CurrentUser:
    user_id: str
    username: str
    role: str


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> CurrentUser:
    """身份认证依赖（Authentication）：验证你是谁，失败返回 401。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未提供 Bearer Authorization 请求头",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_and_verify_token(credentials.credentials, expected_type="access")
    return CurrentUser(
        user_id=str(payload["sub"]),
        username=str(payload["username"]),
        role=str(payload["role"]),
    )


def require_roles(*allowed_roles: str) -> Callable[[CurrentUser], CurrentUser]:
    """权限控制工厂（RBAC Authorization）：验证你有没有权，失败返回 403！"""

    def _checker(current_user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：当前角色 '{current_user.role}' 无权访问，仅允许 {list(allowed_roles)}",
            )
        return current_user

    return _checker


class RefreshRequest(BaseModel):
    refresh_token: str


@app.post("/api/v1/auth/refresh")
async def refresh_tokens(body: RefreshRequest) -> dict[str, str]:
    """双 Token 轮换（Rotation）：验证 Refresh Token 未被吊销后，吊销旧 jti 并签发新一对 Token！"""
    payload = decode_and_verify_token(body.refresh_token, expected_type="refresh")
    old_jti = str(payload["jti"])
    if old_jti in REVOKED_REFRESH_JTIS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh Token 已被吊销或已使用过，请重新登录！",
        )
    REVOKED_REFRESH_JTIS.add(old_jti)
    new_access, _ = create_token(
        subject=str(payload["sub"]),
        username=str(payload["username"]),
        role=str(payload["role"]),
        token_type="access",
        expires_delta=timedelta(minutes=15),
    )
    new_refresh, _ = create_token(
        subject=str(payload["sub"]),
        username=str(payload["username"]),
        role=str(payload["role"]),
        token_type="refresh",
        expires_delta=timedelta(days=7),
    )
    return {"access_token": new_access, "refresh_token": new_refresh, "token_type": "bearer"}


@app.post("/api/v1/auth/logout")
async def logout(body: RefreshRequest) -> dict[str, str]:
    payload = decode_and_verify_token(body.refresh_token, expected_type="refresh")
    REVOKED_REFRESH_JTIS.add(str(payload["jti"]))
    return {"message": "已注销登录并吊销当前 Refresh Token"}


@app.get("/api/v1/me")
async def read_profile(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict[str, str]:
    return {"user_id": user.user_id, "username": user.username, "role": user.role}


@app.get("/api/v1/campaigns")
async def manage_campaigns(
    user: Annotated[CurrentUser, Depends(require_roles("operator", "admin"))],
) -> dict[str, str]:
    return {"message": f"欢迎运营/管理员 {user.username} 进入秒杀活动配置台"}


@app.get("/api/v1/admin/audit")
async def admin_audit_logs(
    user: Annotated[CurrentUser, Depends(require_roles("admin"))],
) -> dict[str, str]:
    return {"message": f"最高权限通行：管理员 {user.username} 正在查看核心财务审计日志"}


# ==============================================================================
# 4. 自动化 4 大安全实证主程序
# ==============================================================================
async def main() -> None:
    print("=" * 78)
    print(" M05-L04 安全实证：慢哈希 vs MD5 + JWT 篡改防御 + 双 Token 吊销 + RBAC 401/403")
    print("=" * 78)

    # --------------------------------------------------------------------------
    # 实验 1：MD5 裸哈希 vs 加盐内存困难慢哈希
    # --------------------------------------------------------------------------
    print("\n[实验 1] 密码学底线：MD5 裸哈希（危险！）vs 加盐慢哈希（Argon2id / scrypt）")
    raw = "Pass123456"
    t0 = time.perf_counter()
    md5_1 = hashlib.md5(raw.encode()).hexdigest()
    md5_2 = hashlib.md5(raw.encode()).hexdigest()
    for _ in range(10_000):
        hashlib.md5(raw.encode()).hexdigest()
    md5_10k_ms = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    slow_1 = hash_password_slow(raw)
    slow_2 = hash_password_slow(raw)
    slow_single_ms = (time.perf_counter() - t1) * 1000 / 2
    algo_label = "Argon2id" if _ARGON2 is not None else "OpenSSL scrypt (OWASP 内存困难慢哈希)"

    print(f"  -> ❌ MD5 两次结果完全相同：{md5_1 == md5_2} ({md5_1[:16]}...) | 算 10,000 次仅需 {md5_10k_ms:.2f} ms！")
    print(f"  -> ✅ {algo_label} 两次随机盐密文完全不同：{slow_1 != slow_2} | 单次耗时 ≈ {slow_single_ms:.1f} ms")
    print(f"     密文 1：{slow_1[:56]}...")
    print(f"     密文 2：{slow_2[:56]}...")
    assert verify_password_slow(raw, slow_1) and verify_password_slow(raw, slow_2)
    assert not verify_password_slow("WrongPass", slow_1)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # ----------------------------------------------------------------------
        # 实验 2：JWT 明文解剖 + 篡改 role: user -> admin 攻击被秒拒 401！
        # ----------------------------------------------------------------------
        print("\n[实验 2] JWT 透明解剖 + 黑客伪造 role='admin' 篡改实验")
        alice_access, _ = create_token(
            subject="1001",
            username="alice",
            role="user",
            token_type="access",
            expires_delta=timedelta(minutes=15),
        )
        alice_refresh, _ = create_token(
            subject="1001",
            username="alice",
            role="user",
            token_type="refresh",
            expires_delta=timedelta(days=7),
        )
        unverified = decode_jwt_payload_without_secret(alice_access)
        print(f"  -> 无需密钥即可 Base64URL 看到明文 Payload：{unverified}")
        print("     ⚠️ 安全铁律：JWT 是防篡改的“透明封蜡信封”，绝不是加密保险箱！严禁塞入敏感隐私！")

        # 构造篡改后的 Token：把 Payload 的 role 改成 admin，但黑客没有密钥，只能保留原签名
        header_b64, _payload_b64, sig_b64 = alice_access.split(".")
        forged_payload = {**unverified, "role": "admin"}
        forged_b64 = base64.urlsafe_b64encode(
            json.dumps(forged_payload, separators=(",", ":")).encode("utf-8")
        ).decode("ascii").rstrip("=")
        tampered_token = f"{header_b64}.{forged_b64}.{sig_b64}"

        r_tampered = await client.get(
            "/api/v1/admin/audit",
            headers={"Authorization": f"Bearer {tampered_token}"},
        )
        assert r_tampered.status_code == 401
        print(f"  -> 🛡️ 提交篡改版 JWT（role=admin）访问管理员接口 => 秒拒 {r_tampered.status_code}：{r_tampered.json()['detail']}")

        # ----------------------------------------------------------------------
        # 实验 3：双 Token 机制（防 Refresh 冒充 Access + 轮换 + 吊销拦截）
        # ----------------------------------------------------------------------
        print("\n[实验 3] 双 Token 机制：防混用 + Refresh 轮换 + 注销吊销拦截")
        r_wrong_type = await client.get(
            "/api/v1/me",
            headers={"Authorization": f"Bearer {alice_refresh}"},
        )
        assert r_wrong_type.status_code == 401
        print(f"  -> 拿 Refresh Token 冒充 Access Token 访问 /me => 拦截 {r_wrong_type.status_code}：{r_wrong_type.json()['detail']}")

        r_refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": alice_refresh})
        assert r_refreshed.status_code == 200
        new_refresh = r_refreshed.json()["refresh_token"]
        print("  -> 使用 Refresh Token 续期成功，已颁发新 Access + Refresh，并自动作废旧 jti！")

        r_replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": alice_refresh})
        assert r_replay.status_code == 401
        print(f"  -> 攻击者重放旧 Refresh Token => 拦截 {r_replay.status_code}：{r_replay.json()['detail']}")

        r_logout = await client.post("/api/v1/auth/logout", json={"refresh_token": new_refresh})
        assert r_logout.status_code == 200
        r_after_logout = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
        assert r_after_logout.status_code == 401
        print(f"  -> 用户注销后再拿新 Refresh Token 续期 => 拦截 {r_after_logout.status_code}：{r_after_logout.json()['detail']}")

        # ----------------------------------------------------------------------
        # 实验 4：RBAC 权限守卫精准区分 401（未登录）vs 403（已登录但无权）
        # ----------------------------------------------------------------------
        print("\n[实验 4] RBAC 角色权限守卫：精准区分 401 Unauthorized vs 403 Forbidden")
        op_access, _ = create_token(
            subject="1002", username="op_bob", role="operator", token_type="access", expires_delta=timedelta(minutes=15)
        )
        admin_access, _ = create_token(
            subject="1003", username="root_carol", role="admin", token_type="access", expires_delta=timedelta(minutes=15)
        )

        r_no_auth = await client.get("/api/v1/me")
        r_user_me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {alice_access}"})
        r_user_admin = await client.get("/api/v1/admin/audit", headers={"Authorization": f"Bearer {alice_access}"})
        r_op_camp = await client.get("/api/v1/campaigns", headers={"Authorization": f"Bearer {op_access}"})
        r_op_admin = await client.get("/api/v1/admin/audit", headers={"Authorization": f"Bearer {op_access}"})
        r_admin_ok = await client.get("/api/v1/admin/audit", headers={"Authorization": f"Bearer {admin_access}"})

        assert r_no_auth.status_code == 401
        assert r_user_me.status_code == 200
        assert r_user_admin.status_code == 403
        assert r_op_camp.status_code == 200
        assert r_op_admin.status_code == 403
        assert r_admin_ok.status_code == 200

        print(f"  -> 未带 Token 访 /me                 => {r_no_auth.status_code} Unauthorized")
        print(f"  -> 普通用户 alice 访 /me             => {r_user_me.status_code} OK ({r_user_me.json()})")
        print(f"  -> 普通用户 alice 访 /admin/audit    => {r_user_admin.status_code} Forbidden ({r_user_admin.json()['detail']})")
        print(f"  -> 运营 op_bob 访 /campaigns         => {r_op_camp.status_code} OK ({r_op_camp.json()['message']})")
        print(f"  -> 运营 op_bob 访 /admin/audit       => {r_op_admin.status_code} Forbidden")
        print(f"  -> 管理员 root_carol 访 /admin/audit => {r_admin_ok.status_code} OK ({r_admin_ok.json()['message']})")

    print("\n" + "=" * 78)
    print(" 全部 4 大项 M05-L04 安全与 RBAC 自动化实证 100% 通过！")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
```

#### 运行实测命令

```powershell
python .\demos\M05\L04\jwt_rbac_demo\jwt_tamper_and_rbac_lab.py
```

**预期终端输出（Windows 11 本地真实实测）**：

```text
==============================================================================
 M05-L04 安全实证：慢哈希 vs MD5 + JWT 篡改防御 + 双 Token 吊销 + RBAC 401/403
==============================================================================

[实验 1] 密码学底线：MD5 裸哈希（危险！）vs 加盐慢哈希（Argon2id / scrypt）
  -> ❌ MD5 两次结果完全相同：True (40609cd1f3efda1c...) | 算 10,000 次仅需 5.16 ms！
  -> ✅ OpenSSL scrypt (OWASP 内存困难慢哈希) 两次随机盐密文完全不同：True | 单次耗时 ≈ 34.3 ms
     密文 1：$scrypt$n=16384,r=8,p=1$5c3607d948fb4619588f11fb932efc12...
     密文 2：$scrypt$n=16384,r=8,p=1$990b65d6f88c4199ef7d1df8119cd20f...

[实验 2] JWT 透明解剖 + 黑客伪造 role='admin' 篡改实验
  -> 无需密钥即可 Base64URL 看到明文 Payload：{'sub': '1001', 'username': 'alice', 'role': 'user', 'type': 'access', 'jti': 'ae416c440f6044aea5ed1aa96abaa917', 'iat': 1798341570, 'exp': 1798342470}
     ⚠️ 安全铁律：JWT 是防篡改的“透明封蜡信封”，绝不是加密保险箱！严禁塞入敏感隐私！
  -> 🛡️ 提交篡改版 JWT（role=admin）访问管理员接口 => 秒拒 401：无效或被篡改的 Token（InvalidSignatureError）

[实验 3] 双 Token 机制：防混用 + Refresh 轮换 + 注销吊销拦截
  -> 拿 Refresh Token 冒充 Access Token 访问 /me => 拦截 401：Token 类型不匹配：预期 'access'，实际 'refresh'
  -> 使用 Refresh Token 续期成功，已颁发新 Access + Refresh，并自动作废旧 jti！
  -> 攻击者重放旧 Refresh Token => 拦截 401：Refresh Token 已被吊销或已使用过，请重新登录！
  -> 用户注销后再拿新 Refresh Token 续期 => 拦截 401：Refresh Token 已被吊销或已使用过，请重新登录！

[实验 4] RBAC 角色权限守卫：精准区分 401 Unauthorized vs 403 Forbidden
  -> 未带 Token 访 /me                 => 401 Unauthorized
  -> 普通用户 alice 访 /me             => 200 OK ({'user_id': '1001', 'username': 'alice', 'role': 'user'})
  -> 普通用户 alice 访 /admin/audit    => 403 Forbidden (权限不足：当前角色 'user' 无权访问，仅允许 ['admin'])
  -> 运营 op_bob 访 /campaigns         => 200 OK (欢迎运营/管理员 op_bob 进入秒杀活动配置台)
  -> 运营 op_bob 访 /admin/audit       => 403 Forbidden
  -> 管理员 root_carol 访 /admin/audit => 200 OK (最高权限通行：管理员 root_carol 正在查看核心财务审计日志)

==============================================================================
 全部 4 大项 M05-L04 安全与 RBAC 自动化实证 100% 通过！
==============================================================================
```

---

## 4. 启动旗舰项目 3（MS-1）：`P3-flash-commerce` 用户与鉴权模块

今天我们正式在 `projects/p3_flash_commerce/` 搭起旗舰项目的工业级骨架，并交付 **MS-1 第一核心模块——用户认证、双 Token + Redis 黑名单与 RBAC 守卫**！

### 4.1 目录架构一览

```text
projects/p3_flash_commerce/
├── README.md
├── environment.yml              # 专属 Conda 环境（Python 3.12 + FastAPI + SQLAlchemy 2.0 + PyJWT + argon2-cffi + Redis）
├── pyproject.toml               # src/ 标准布局 + pytest asyncio_mode="auto" + Ruff + Mypy
├── docker-compose.yml           # PG 16 (15443) + Redis 7 (16393)，后续 M06 按 --profile 增量扩展 MQ/监控
├── .env.example                 # 环境变量模板（含强随机密钥生成命令）
├── alembic.ini                  # 纯 ASCII（免疫中文 Windows 11 GBK 坑）
├── alembic/
│   ├── env.py                   # 异步 Alembic 迁移入口
│   └── versions/
│       └── 0001_create_users_table.py  # users 表 + 唯一约束 + role 枚举检查约束
├── src/flash_commerce/
│   ├── core/
│   │   ├── config.py            # pydantic-settings（强校验 jwt_secret_key >= 32 字节）
│   │   ├── db.py                # AsyncEngine + async_sessionmaker(expire_on_commit=False)
│   │   ├── exceptions.py        # 纯领域异常（与 HTTP 解耦）
│   │   └── security.py          # Argon2id/scrypt 慢哈希 + PyJWT 双 Token 签发/验签
│   ├── models/user.py           # Base / UserRole(StrEnum: user/operator/admin) / User ORM 模型
│   ├── schemas/auth.py          # UserRegisterRequest(extra='forbid' 禁传 role!) / TokenPairResponse / UserPublic
│   ├── repositories/
│   │   ├── base.py              # AsyncUserRepositoryProtocol / TokenBlacklistProtocol
│   │   ├── user_repo.py         # SqlAlchemyUserRepository + InMemoryUserRepository
│   │   └── token_blacklist.py   # RedisTokenBlacklist (SET EX 剩余秒数) + InMemoryTokenBlacklist
│   ├── services/auth_service.py # AuthService（注册、模糊报错登录、Refresh Rotation、注销）
│   ├── api/
│   │   ├── dependencies.py      # HTTPBearer + get_current_claims(401) + require_roles(403)
│   │   └── routers/auth.py      # /register, /login, /refresh, /logout, /me, /operator/ping, /admin/ping
│   └── main.py                  # create_app() + lifespan 连接池托管
└── tests/
    └── test_auth_rbac.py        # 4 组全覆盖异步测试（防批量赋值、篡改拒签、轮换防重放、RBAC 401/403/200）
```

### 4.2 关键核心代码精读（完整零省略）

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/core/security.py`

```python
"""密码慢哈希（Argon2id 优先 + OWASP 标准库 scrypt 兜底）与 PyJWT 双 Token 引擎。"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from flash_commerce.core.config import Settings
from flash_commerce.core.exceptions import InvalidTokenError

try:
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2.exceptions import VerifyMismatchError as _Argon2Mismatch

    _ARGON2 = _Argon2Hasher()
except ImportError:
    _ARGON2 = None
    _Argon2Mismatch = Exception  # type: ignore[assignment,misc]


def hash_password(raw_password: str) -> str:
    """使用加盐内存困难慢哈希生成密码摘要（优先 Argon2id，无扩展包时自动使用 OpenSSL scrypt）。"""
    if _ARGON2 is not None:
        return _ARGON2.hash(raw_password)
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(raw_password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"$scrypt$n={n},r={r},p={p}${salt.hex()}${dk.hex()}"


def verify_password(raw_password: str, stored_hash: str) -> bool:
    """常量时间校验明文密码与存储哈希，防御时序攻击。"""
    if stored_hash.startswith("$argon2") and _ARGON2 is not None:
        try:
            return bool(_ARGON2.verify(stored_hash, raw_password))
        except _Argon2Mismatch:
            return False
    if stored_hash.startswith("$scrypt$"):
        _, _scheme, params_str, salt_hex, expected_hex = stored_hash.split("$", maxsplit=4)
        kv = dict(item.split("=") for item in params_str.split(","))
        actual = hashlib.scrypt(
            raw_password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(kv["n"]),
            r=int(kv["r"]),
            p=int(kv["p"]),
            dklen=32,
        )
        return hmac.compare_digest(actual.hex(), expected_hex)
    return False


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """验签通过后的结构化 JWT 声明载荷。"""

    user_id: int
    username: str
    role: str
    token_type: str
    jti: str
    exp_timestamp: int


def create_jwt_token(
    *,
    user_id: int,
    username: str,
    role: str,
    token_type: str,
    expires_delta: timedelta,
    settings: Settings,
) -> tuple[str, str, int]:
    """签发带唯一 jti 与过期时间的 JWT，返回 (token_str, jti, expires_in_seconds)。"""
    now = datetime.now(UTC)
    exp = now + expires_delta
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    encoded = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return encoded, jti, int(expires_delta.total_seconds())


def decode_jwt_token(token: str, *, expected_type: str, settings: Settings) -> TokenClaims:
    """严格验证签名、算法白名单、有效期与 token_type。"""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise InvalidTokenError("Token 已过期，请刷新或重新登录") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError(f"Token 无效或签名被篡改（{type(exc).__name__}）") from exc

    actual_type = str(payload.get("type", ""))
    if actual_type != expected_type:
        raise InvalidTokenError(f"Token 类型错误：预期 {expected_type!r}，实际 {actual_type!r}")

    try:
        return TokenClaims(
            user_id=int(payload["sub"]),
            username=str(payload["username"]),
            role=str(payload["role"]),
            token_type=actual_type,
            jti=str(payload["jti"]),
            exp_timestamp=int(payload["exp"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidTokenError("Token 载荷缺少必要声明字段") from exc
```

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/api/dependencies.py`

```python
"""P3 FastAPI 依赖注入装配中心：AsyncSession、AuthService、JWT 认证与 RBAC 角色守卫。"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.exceptions import InvalidTokenError
from flash_commerce.core.security import TokenClaims, decode_jwt_token
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import AsyncUserRepositoryProtocol, TokenBlacklistProtocol
from flash_commerce.repositories.token_blacklist import RedisTokenBlacklist
from flash_commerce.repositories.user_repo import SqlAlchemyUserRepository
from flash_commerce.services.auth_service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_user_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncUserRepositoryProtocol:
    return SqlAlchemyUserRepository(session)


async def get_token_blacklist(request: Request) -> TokenBlacklistProtocol:
    return RedisTokenBlacklist(request.app.state.redis_client)


async def get_auth_service(
    user_repo: Annotated[AsyncUserRepositoryProtocol, Depends(get_user_repo)],
    blacklist: Annotated[TokenBlacklistProtocol, Depends(get_token_blacklist)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(user_repo=user_repo, blacklist=blacklist, settings=settings)


def get_current_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenClaims:
    """身份认证依赖（Authentication）：验证 Bearer Access Token，失败返回 401。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少 Bearer 身份认证令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_jwt_token(
            credentials.credentials,
            expected_type="access",
            settings=settings,
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_roles(*allowed_roles: UserRole | str) -> Callable[[TokenClaims], TokenClaims]:
    """RBAC 权限守卫工厂（Authorization）：验证角色权限，不足时返回 403 Forbidden！"""
    allowed = {r.value if isinstance(r, UserRole) else r for r in allowed_roles}

    def _guard(claims: Annotated[TokenClaims, Depends(get_current_claims)]) -> TokenClaims:
        if claims.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：角色 '{claims.role}' 无权执行此操作（需要：{sorted(allowed)}）",
            )
        return claims

    return _guard
```

> **代码细节顺手科普（绝不留黑盒！）**：
> 1. **`HTTPBearer(auto_error=False)` 的妙用**：`HTTPBearer` 是 FastAPI 内置的标准 Bearer 令牌提取器，加上它后，Swagger UI 右上角会自动点亮一把绿色 **`Authorize 🔒`** 小锁！点开填入登录拿到的 `access_token`，后面所有接口就会自动带上 `Authorization: Bearer <token>` 请求头；设 `auto_error=False` 让我们自己统一控制返回 `401`（而不是 FastAPI 默认的 `403`）！
> 2. **`StrEnum`（在 `models/user.py` 中）**：Python 3.11+ 标准库字符串枚举，写 `UserRole.ADMIN` 时既能防拼写错误，又能直接与 `"admin"` 比较和 JSON 序列化！
> 3. **为什么 `RedisTokenBlacklist.revoke()` 要按剩余秒数设置 `EX`？** 一张有效期 7 天的 Refresh Token 在第 6 天被注销时，只剩 1 天就自然过期了——我们把 `jti` 存进 Redis 并设 `EX=86400`，1 天后 Redis 自动清理该 Key，彻底避免黑名单无限膨胀撑爆内存！

### 4.3 一键实操验通 P3 MS-1（pytest + Alembic + 真实 PG 16 / Redis 7！）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce

# 1. 运行认证与 RBAC 自动化异步测试（毫秒级零 Docker 全绿）
pytest -v
```

**预期终端输出（真实实测）**：

```text
============================= test session starts =============================
collected 4 items

tests/test_auth_rbac.py::test_register_login_profile_and_password_sanitization PASSED [ 25%]
tests/test_auth_rbac.py::test_jwt_tampering_rejected PASSED              [ 50%]
tests/test_auth_rbac.py::test_dual_token_rotation_and_logout_revocation PASSED [ 75%]
tests/test_auth_rbac.py::test_rbac_role_guards_401_vs_403_vs_200 PASSED  [100%]

============================== 4 passed in 1.14s ==============================
```

```powershell
# 2. 启动 P3 专属 PG 16 (15443) + Redis 7 (16393)，并执行 Alembic 建表与零漂移体检
Copy-Item .\.env.example .\.env
docker compose up -d --wait
alembic upgrade head
alembic check

# 3. 启动 Uvicorn，浏览器访问 http://127.0.0.1:8000/docs 点击右上角 Authorize 🔒 完整体验！
uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000

# 4. 体验完毕清理容器
docker compose down -v
```

**Alembic 预期终端输出（真实实测）**：

```text
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_create_users_table, create users table with role for RBAC
No new upgrade operations detected.
```

> **Swagger UI 体验预期提示**：公开接口 `/api/v1/auth/register` 注册出的新账号默认角色严格锁定为普通买家 `user`，因此点完 `Authorize 🔒` 后访问 `/api/v1/auth/me` 会返回 `200 OK`，而访问 `/api/v1/auth/admin/ping` 恰好会如期收到 **`403 Forbidden`**——亲眼验证 RBAC 守卫已经生效！

---

## 5. Windows 11 与 JWT / 鉴权开发常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 用 `pip install jwt` 装错了包，运行代码报错：`AttributeError: module 'jwt' has no attribute 'encode'`！ | PyPI 上有个毫无关系的同名废包叫 `jwt`，**真正的库名是 `PyJWT`**！ | 执行 `pip uninstall -y jwt` 后安装正确的 **`pip install "PyJWT>=2.9,<3.0"`**（虽然安装名叫 `PyJWT`，但 Python 代码里依然写 `import jwt`）。 |
| **坑 2** | 没设 `HTTPBearer(auto_error=False)`，结果未登录访接口返回了 `403 Forbidden` 而不是 `401 Unauthorized`！ | FastAPI 默认 `HTTPBearer(auto_error=True)` 缺失请求头时会抛出 `403`，与 RFC 9110“未认证应返 `401`”的最佳实践不符！ | 务必写 **`HTTPBearer(auto_error=False)`**，在 `get_current_claims` 中亲自抛出带 `WWW-Authenticate: Bearer` 头的 **`401 Unauthorized`**！ |
| **坑 3** | JWT 验签报 `InvalidSubjectError: Subject must be a string` | `PyJWT >= 2.10` 严格遵循 RFC 7519 规范，要求标准声明 **`sub` 必须是字符串**，直接塞整数 `user.id` 会被拒！ | 签发时务必写成 **`"sub": str(user_id)`**，解码后再 `int(payload["sub"])`！ |
| **坑 4** | JWT 密钥直接写死 `"123456"` 或提交进了 Git 仓库 | 弱密钥几秒就被字典离线爆破，黑客拿到密钥就能任意签发管理员 Token！ | 生产环境必须用 `python -c "import secrets; print(secrets.token_urlsafe(48))"` 生成 ≥32 字节强随机密钥，并通过 `.env` / 环境变量注入（P3 `Settings` 已用 `min_length=32` 强制把关！）。 |
| **坑 5** | 在 Swagger UI 点击右上角 `Authorize 🔒` 时，手动多敲了一遍 `Bearer eyJ...` 导致服务端报 `401`！ | `HTTPBearer` 已经自动在前面帮你拼好了 `Bearer ` 前缀，你再手打一遍就会变成 `Bearer Bearer eyJ...`！ | 在 Swagger UI 的 `Authorize` 弹窗里，**直接粘贴纯 Token 字符串 `eyJ...`** 即可！ |
| **坑 6** | 忘了区分 `token_type`，用户把 7 天有效期的 Refresh Token 直接放进 `Authorization: Bearer ...` 竟然也能调业务接口！ | 两个 Token 用同一把密钥签发，如果验签时不校验 `type == "access"`，Refresh Token 就会沦为 7 天长命 Access Token！ | 验签函数强制传入 `expected_type="access"` 或 `"refresh"`，混用立刻秒拒 `401`！ |

---

## 6. 分层练习、参考答案与自测验收清单（DoD）

### 6.1 基础巩固题（3 题）

**题 1（灵魂拷问：`401` vs `403` 与 JWT 明文）**：  
1. 用户已成功登录拿到合法 Access Token（角色 `user`），请求 `DELETE /api/v1/products/1`（仅限管理员），应该返回 `401` 还是 `403`？如果他的 Access Token 刚好过期了，又应该返回 `401` 还是 `403`？
2. 某同事想把用户的身份证号、银行卡后四位放进 JWT Payload 以减少查数据库次数——请你从原理出发立刻制止他！

**题 2（识别 3 个真实安全漏洞）**：  
请一眼揪出下面这段简化登录与鉴权代码中的 **3 个高危漏洞**：
```python
@app.post("/login")
async def bad_login(username: str, password: str, db):
    user = await db.get_user(username)
    if not user:
        raise HTTPException(401, detail="该用户名尚未注册")
    if hashlib.sha256(password.encode()).hexdigest() != user.password_hash:
        raise HTTPException(401, detail="密码错误")
    return {"token": jwt.encode({"sub": str(user.id), "role": user.role}, "secret", algorithm="HS256")}
```

**题 3（为什么 Refresh Token 吊销黑名单要设 TTL 而不是永久存 Redis？）**：  
请说明如果把所有注销过的 `jti` 永久塞进 Redis 不设 `EX` 过期时间，运行 1 年后会发生什么？正确 `EX` 应该设为多少秒？

---

### 6.2 进阶实战题（2 题｜真刀真枪动手 + 架构权衡）

**题 4（动手扩展 P3 权限细粒度控制：防水平越权 IDOR 预览！）**：  
**水平越权（IDOR，同级别普通用户 A 仅靠把 URL 里的 ID 改成 B 的编号就偷看到用户 B 的数据）** 是最常见的业务安全漏洞之一。请在 `projects/p3_flash_commerce/src/flash_commerce/api/routers/auth.py` 中，尝试新增一个接口 `GET /api/v1/auth/users/{target_user_id}`：
- 要求：**只能查看自己的资料**（`claims.user_id == target_user_id`），**除非你是 `admin` 管理员**；否则哪怕你是已登录用户，试图偷看别人 ID 也必须立刻返回 **`403 Forbidden`**！

**题 5（资深后端权衡思考：如果管理员突然把某恶意账号封禁了，但他的 Access Token 还有 12 分钟才过期，怎么办？）**：  
在双 Token 架构下，吊销 Refresh Token 只能阻止他 15 分钟后继续续期，但那 12 分钟窗口期内他依然拿着有效 Access Token！请结合性能与安全，给出 2 种工业界常见的**“即时踢下线 / 封禁生效”**折中架构方案（并说明各自的性能代价）。

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. 合法 Token 但角色不足 → **`403 Forbidden`**（已认证但无权限）；Token 已过期 → **`401 Unauthorized`**（身份认证凭证已失效，需刷新或重新登录）。
2. JWT 的 Payload 仅仅做了 **Base64URL 编码（可逆编码，不是加密！）**，任何经过代理日志、浏览器插件、前端缓存拿到 Token 的人，无需密钥 1 行代码就能直接还原明文！严禁在 JWT 中放入密码、身份证号、银行卡等敏感隐私数据！

#### 题 2 参考答案
3 个高危漏洞：
1. **账号枚举漏洞**：分别提示 `"该用户名尚未注册"` 和 `"密码错误"`，暴露了哪些用户名存在 → 应统一返回 `"用户名或密码错误"`；
2. **使用快速无盐哈希 `SHA-256` 且用 `!=` 比对**：易遭彩虹表与 GPU 秒级暴力破解及潜在时序攻击 → 应换加盐内存困难慢哈希（Argon2id / scrypt）+ 常量时间比对；
3. **极弱硬编码密钥 `"secret"` 且缺少 `exp` 过期时间**：签发出的永不过期 Token 密钥毫秒可爆破 → 应使用 ≥32 字节环境变量随机密钥并强制设置短命 `exp`！

#### 题 3 参考答案
- 如果不设过期时间，Redis 里会无限堆积几千万条早已自然过期的僵尸 `jti`，最终把 Redis 内存彻底撑爆（OOM）！
- 正确 `EX` 秒数 = **`max(1, claims.exp_timestamp - 当前时间戳)`**（即该 Refresh Token 的**剩余存活秒数**）：一旦过了 `exp`，JWT 验签本身就会拒绝它，Redis 里的黑名单记录也就刚好自动过期释放！

#### 题 4 参考答案
```python
@router.get("/users/{target_user_id}", response_model=UserPublic)
async def get_user_by_id(
    target_user_id: int,
    claims: Annotated[TokenClaims, Depends(get_current_claims)],
    service: AuthServiceDep,
) -> UserDTO:
    if claims.user_id != target_user_id and claims.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="禁止跨账号访问他人隐私资料",
        )
    return await service.get_profile(target_user_id)
```
（这就是 `M06-L07` OWASP API Top 10 榜首漏洞 **IDOR 水平越权** 的核心防护心法！）

#### 题 5 参考答案
两种工业界常用方案：
1. **高敏感写接口回查 Redis 封禁集合 / `token_version`（推荐折中）**：普通高频读接口继续无状态验签（零 Redis 压力），但在支付、下单、改密等高敏感接口或全局中间件中查一次极轻量的 Redis `SISMEMBER p3:auth:banned_users <user_id>`（耗时 < 0.3 ms），一经封禁立刻全局拦截；
2. **进一步缩短 Access Token 有效期至 `5 分钟`**：以略高的静默续期频率换取极小的风险暴露窗口（对绝大多数电商业务已足够平衡性能与安全）。

</details>

---

### 6.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M05-L04` 验收标准，全部打勾即可迈向 `M05-L05`：

- [ ] 能脱口而出解释为何 JWT Payload 不能存敏感隐私、为何密码严禁明文/MD5，以及 `401` 与 `403` 的本质区别。
- [ ] 在本地跑通 `python .\demos\M05\L04\jwt_rbac_demo\jwt_tamper_and_rbac_lab.py`，亲眼验证篡改 `role=admin` 秒拒 `401`、双 Token 轮换防重放与 RBAC 守卫效果。
- [ ] 在 `projects/p3_flash_commerce` 下跑通 `pytest -v`（4 组异步安全测试全绿）、`alembic upgrade head` + `alembic check`（零漂移），并在 Swagger UI 用绿色 `Authorize 🔒` 完成登录、续期与 RBAC 实测。

> **下一单元预告（`M05-L05` · 可维护性基石：统一响应、全局异常治理与结构化日志 + 推进 P3 MS-1）**：  
> 看看我们今天在 `routers/auth.py` 里写的那么多 `try ... except DuplicateUserError ... raise HTTPException(...)`——是不是开始觉得有点重复啰嗦了？下一课我们将给 **P3 旗舰项目** 装上 **全局异常处理器（告别裸 500 Traceback 与重复 try/except）**、**中间件全链路 `Request-ID` 追踪** 与 **`structlog` 生产级 JSON 结构化日志**！

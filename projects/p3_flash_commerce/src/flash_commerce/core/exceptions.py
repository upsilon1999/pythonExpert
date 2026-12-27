"""P3 纯领域业务异常体系（与 HTTP 协议彻底解耦）。"""

from __future__ import annotations


class DomainError(Exception):
    """P3 领域异常基类。"""


class DuplicateUserError(DomainError):
    """用户名或邮箱已被注册。"""


class InvalidCredentialsError(DomainError):
    """账号或密码错误（统一模糊提示，防账号枚举攻击！）。"""


class InvalidTokenError(DomainError):
    """Token 签名非法、格式损坏、过期或类型不匹配。"""


class TokenRevokedError(DomainError):
    """Refresh Token 已被吊销或已轮换失效。"""


class UserNotFoundError(DomainError):
    """用户不存在或已被停用。"""

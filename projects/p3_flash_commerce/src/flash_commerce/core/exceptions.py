"""P3 纯领域业务异常体系（与 FastAPI/HTTP 框架零耦合，但携带标准语义错误码）。"""

from __future__ import annotations


class DomainError(Exception):
    """P3 领域异常基类：由全局异常处理器自动翻译为 RFC 7807 标准错误响应。"""

    status_code: int = 400
    error_code: str = "DOMAIN_ERROR"
    title: str = "Domain Rule Violation"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class DuplicateUserError(DomainError):
    status_code = 409
    error_code = "AUTH_DUPLICATE_USER"
    title = "Duplicate User"


class InvalidCredentialsError(DomainError):
    status_code = 401
    error_code = "AUTH_INVALID_CREDENTIALS"
    title = "Invalid Credentials"


class InvalidTokenError(DomainError):
    status_code = 401
    error_code = "AUTH_INVALID_TOKEN"
    title = "Invalid Token"


class TokenRevokedError(DomainError):
    status_code = 401
    error_code = "AUTH_TOKEN_REVOKED"
    title = "Token Revoked"


class UserNotFoundError(DomainError):
    status_code = 404
    error_code = "AUTH_USER_NOT_FOUND"
    title = "User Not Found"

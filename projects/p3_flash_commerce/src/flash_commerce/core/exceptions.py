"""P3 纯领域业务异常体系（与 FastAPI/HTTP 框架零耦合，但携带标准语义错误码）。"""

from __future__ import annotations


class DomainError(Exception):
    """P3 领域异常基类：由全局异常处理器自动翻译为 RFC 7807 标准错误响应。"""

    status_code: int = 400
    error_code: str = "DOMAIN_ERROR"
    title: str = "Domain Rule Violation"

    def __init__(self, detail: str, *, headers: dict[str, str] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.headers = headers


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


class InvalidCursorError(DomainError):
    status_code = 400
    error_code = "PAGINATION_INVALID_CURSOR"
    title = "Invalid Pagination Cursor"


class DuplicateSkuError(DomainError):
    status_code = 409
    error_code = "PRODUCT_DUPLICATE_SKU"
    title = "Duplicate Product SKU"


class ProductNotFoundError(DomainError):
    status_code = 404
    error_code = "PRODUCT_NOT_FOUND"
    title = "Product Not Found"


class InsufficientStockError(DomainError):
    status_code = 409
    error_code = "STOCK_INSUFFICIENT"
    title = "Insufficient Stock"


class OrderNotFoundError(DomainError):
    status_code = 404
    error_code = "ORDER_NOT_FOUND"
    title = "Order Not Found"


class OrderAccessDeniedError(DomainError):
    status_code = 403
    error_code = "ORDER_ACCESS_DENIED"
    title = "Order Access Denied"


class InvalidOrderStateError(DomainError):
    status_code = 409
    error_code = "ORDER_INVALID_STATE_TRANSITION"
    title = "Invalid Order State Transition"


class FlashSaleNotActiveError(DomainError):
    status_code = 409
    error_code = "FLASH_SALE_NOT_ACTIVE"
    title = "Flash Sale Not Active"


class DuplicateFlashPurchaseError(DomainError):
    status_code = 409
    error_code = "FLASH_SALE_DUPLICATE_PURCHASE"
    title = "Duplicate Flash Sale Purchase"


class IdempotencyConflictError(DomainError):
    status_code = 409
    error_code = "IDEMPOTENCY_CONFLICT"
    title = "Idempotency Key Conflict"


class IdempotencyInProgressError(DomainError):
    status_code = 409
    error_code = "IDEMPOTENCY_IN_PROGRESS"
    title = "Idempotent Request In Progress"


class RateLimitExceededError(DomainError):
    status_code = 429
    error_code = "RATE_LIMIT_EXCEEDED"
    title = "Too Many Requests"

    def __init__(
        self,
        detail: str,
        *,
        limit: int,
        remaining: int,
        retry_after_sec: int,
    ) -> None:
        super().__init__(
            detail,
            headers={
                "Retry-After": str(max(1, retry_after_sec)),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": str(max(0, remaining)),
            },
        )

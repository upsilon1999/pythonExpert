"""纯领域业务异常定义（严禁依赖 FastAPI / HTTPException！）。

设计原则：
    Service 层只抛出与业务语义绑定的纯 Python 异常；
    由最外层的 Router 负责把业务异常翻译成对应的 HTTP 状态码（404 / 409 / 400）。
    这样同一套 Service 可以零修改复用到 CLI 工具、Celery 异步任务或单元测试中。
"""

from __future__ import annotations


class DomainError(Exception):
    """所有业务异常的基类。"""


class DuplicateUserError(DomainError):
    """用户名或邮箱已被占用时抛出。"""


class UserNotFoundError(DomainError):
    """目标用户不存在时抛出。"""


class ReservedUsernameError(DomainError):
    """尝试注册系统保留用户名（如 admin/root）时抛出。"""

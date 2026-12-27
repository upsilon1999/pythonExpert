"""
Base62 短码编解码与前置合法性校验模块。

为什么用“自增 ID + Base62 编码”？
  - 62 个 URL 安全字符（0-9, a-z, A-Z）：
    - 6 位 Base62 可容纳 62^6 ≈ 568 亿个唯一短码！
    - 7 位 Base62 可容纳 62^7 ≈ 3.5 万亿个唯一短码！
  - 基于数据库全局唯一自增主键编码，**数学上 100% 零哈希冲突**；
  - 叠加一个固定起始偏移量（OFFSET = 10_000_000），避免第 1 条短码直接暴露为 `1`，既美观又不轻易泄露真实业务单量。
"""

from __future__ import annotations

import re

ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BASE = len(ALPHABET)
CHAR_TO_INDEX: dict[str, int] = {ch: idx for idx, ch in enumerate(ALPHABET)}

# 偏移量：让 ID=1 编码后生成字母数字混合的 5 位短码，既简短又不暴露真实自增序号
DEFAULT_ID_OFFSET = 15_623_456
_SHORT_CODE_RE = re.compile(r"^[0-9a-zA-Z]{4,12}$")


def encode_base62(num: int, *, offset: int = DEFAULT_ID_OFFSET) -> str:
    """将正整数自增 ID 编码为无冲突 Base62 短码。"""
    if num <= 0:
        raise ValueError("自增 ID 必须为正整数")
    value = num + offset
    chars: list[str] = []
    while value > 0:
        value, rem = divmod(value, BASE)
        chars.append(ALPHABET[rem])
    return "".join(reversed(chars))


def decode_base62(code: str, *, offset: int = DEFAULT_ID_OFFSET) -> int:
    """将 Base62 短码解码还原为原始自增 ID。"""
    if not is_valid_short_code(code):
        raise ValueError(f"非法短码格式：{code!r}")
    value = 0
    for ch in code:
        value = value * BASE + CHAR_TO_INDEX[ch]
    original_id = value - offset
    if original_id <= 0:
        raise ValueError(f"短码超出有效 ID 范围：{code!r}")
    return original_id


def is_valid_short_code(code: str) -> bool:
    """
    前置合法性校验（防缓存穿透第一道防线！）：
    在访问 Redis 和 PostgreSQL 之前，用 O(1) 正则拦截明显非法的短码（如含特殊符号、过短或过长）。
    """
    return bool(_SHORT_CODE_RE.fullmatch(code))

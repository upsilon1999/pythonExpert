"""P2-mini-url-shortener v0.1.0 核心单元测试（兼容 pytest 与标准库 unittest）。"""

from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

# 保证在未 pip install -e . 时用 python -m unittest 也能直接定位 src/
_SRC_DIR = str(Path(__file__).resolve().parents[1] / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from url_shortener.backends import InMemoryCache, InMemoryStorage  # noqa: E402
from url_shortener.base62 import decode_base62, encode_base62, is_valid_short_code  # noqa: E402
from url_shortener.service import ShortLinkService  # noqa: E402


class TestBase62(unittest.TestCase):
    def test_encode_decode_roundtrip(self) -> None:
        for num in (1, 42, 999_999, 123_456_789):
            code = encode_base62(num)
            self.assertTrue(is_valid_short_code(code))
            self.assertEqual(decode_base62(code), num)

    def test_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(ValueError):
            encode_base62(0)
        self.assertFalse(is_valid_short_code("abc"))  # 太短
        self.assertFalse(is_valid_short_code("bad$code"))  # 非法字符
        self.assertFalse(is_valid_short_code("a" * 20))  # 太长


class TestShortLinkService(unittest.TestCase):
    def setUp(self) -> None:
        self.storage = InMemoryStorage()
        self.cache = InMemoryCache()
        self.svc = ShortLinkService(self.storage, self.cache)

    def test_deduplicate_and_invalid_url(self) -> None:
        r1 = self.svc.create_short_link("https://example.com/a")
        r2 = self.svc.create_short_link("https://example.com/a")
        self.assertEqual(r1.short_code, r2.short_code)
        with self.assertRaises(ValueError):
            self.svc.create_short_link("javascript:alert(1)")

    def test_cache_aside_reduces_db_reads(self) -> None:
        rec = self.svc.create_short_link("https://docs.python.org/3.12/")
        self.cache.delete(f"p2:short:{rec.short_code}")
        self.storage.db_read_count = 0

        for _ in range(100):
            self.assertEqual(self.svc.resolve_short_code(rec.short_code), "https://docs.python.org/3.12/")

        self.assertEqual(self.storage.db_read_count, 1)
        self.assertEqual(self.svc.stats.cache_hits, 99)

    def test_penetration_protection(self) -> None:
        self.storage.db_read_count = 0
        # 50 次非法格式：0 次打到 DB
        for _ in range(50):
            self.assertIsNone(self.svc.resolve_short_code("inv@lid!"))
        self.assertEqual(self.storage.db_read_count, 0)

        # 50 次不存在但格式合法的短码：仅首次查 DB，后续 49 次命中空值哨兵
        for _ in range(50):
            self.assertIsNone(self.svc.resolve_short_code("zzzzzz"))
        self.assertEqual(self.storage.db_read_count, 1)
        self.assertEqual(self.svc.stats.null_cache_hits, 49)

    def test_disable_evicts_cache(self) -> None:
        rec = self.svc.create_short_link("https://example.com/temp")
        self.assertEqual(self.svc.resolve_short_code(rec.short_code), "https://example.com/temp")
        self.assertTrue(self.svc.disable_short_link(rec.short_code))
        self.assertIsNone(self.svc.resolve_short_code(rec.short_code))

    def test_expired_link_and_top_ranking(self) -> None:
        past = datetime.now(UTC) - timedelta(seconds=5)
        expired = self.svc.create_short_link("https://example.com/old", expires_at=past)
        self.cache.delete(f"p2:short:{expired.short_code}")
        self.assertIsNone(self.svc.resolve_short_code(expired.short_code))

        hot = self.svc.create_short_link("https://example.com/hot")
        cold = self.svc.create_short_link("https://example.com/cold")
        for _ in range(5):
            self.svc.resolve_short_code(hot.short_code)
        self.svc.resolve_short_code(cold.short_code)
        top = self.svc.get_top_links(2)
        self.assertEqual(top[0], (hot.short_code, 5))
        self.assertEqual(top[1], (cold.short_code, 1))


if __name__ == "__main__":
    unittest.main()

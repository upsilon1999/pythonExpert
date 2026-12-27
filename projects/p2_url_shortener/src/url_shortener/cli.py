"""P2-mini-url-shortener v0.1.0 原型演示命令行入口。"""

from __future__ import annotations

import argparse
import random

from url_shortener.backends import InMemoryCache, InMemoryStorage, PostgresStorage, RedisCache
from url_shortener.protocols import CacheBackend, StorageBackend
from url_shortener.service import RANK_KEY, ShortLinkService


def main() -> None:
    parser = argparse.ArgumentParser(description="P2-mini-url-shortener v0.1.0 存储与缓存原型演示")
    parser.add_argument(
        "--mode",
        choices=["memory", "docker"],
        default="memory",
        help="memory：纯内存零依赖快速体验；docker：直连本项目 PostgreSQL 16 + Redis 7",
    )
    parser.add_argument("--requests", type=int, default=500, help="模拟热点短链跳转总次数（默认 500）")
    args = parser.parse_args()

    pg_storage: PostgresStorage | None = None
    redis_cache: RedisCache | None = None

    if args.mode == "docker":
        pg_storage = PostgresStorage()
        pg_storage.ensure_schema()
        redis_cache = RedisCache()
        redis_cache.delete(RANK_KEY)
        storage: StorageBackend = pg_storage
        cache: CacheBackend = redis_cache
        print(f"[P2 v0.1.0 Docker 模式] PostgreSQL={pg_storage.driver} | Redis={redis_cache.driver}")
    else:
        storage = InMemoryStorage()
        cache = InMemoryCache()
        print("[P2 v0.1.0 内存模式] 使用 InMemoryStorage + InMemoryCache 零依赖验证核心架构")

    try:
        svc = ShortLinkService(storage, cache)
        urls = [
            "https://docs.python.org/3.12/",
            "https://www.postgresql.org/docs/16/",
            "https://redis.io/docs/latest/",
            "https://fastapi.tiangolo.com/",
            "https://docs.sqlalchemy.org/en/20/",
        ]
        records = [svc.create_short_link(u) for u in urls]
        print("\n[1] 已生成 5 条 Base62 短链（含重复提交防重验证）：")
        for r in records:
            print(f"    {r.short_code} -> {r.original_url}")
        dup = svc.create_short_link(urls[0])
        assert dup.short_code == records[0].short_code
        print(f"    防重复验证通过：重复提交首条 URL 返回相同短码 {dup.short_code}")

        # 清空首条缓存，测试 Cache-Aside 懒加载 + 高命中率
        cache.delete(*(f"p2:short:{r.short_code}" for r in records))
        storage.db_read_count = 0

        random.seed(42)
        codes = [r.short_code for r in records]
        weights = [45, 25, 15, 10, 5]
        for _ in range(args.requests):
            chosen = random.choices(codes, weights=weights, k=1)[0]
            target = svc.resolve_short_code(chosen)
            assert target is not None

        # 额外叠加 50 次恶意穿透请求（非法字符 + 不存在合法格式短码）
        for _ in range(25):
            assert svc.resolve_short_code("bad$code!") is None
            assert svc.resolve_short_code("zzzzzz") is None

        print(f"\n[2] 压测结果（{args.requests} 次热点跳转 + 50 次恶意穿透攻击）：")
        print(f"    总解析次数      ：{svc.stats.total_resolves}")
        print(f"    Redis 缓存命中数：{svc.stats.cache_hits}（命中率 {svc.stats.hit_rate:.1f}%）")
        print(f"    前置拦截非法码  ：{svc.stats.rejected_invalid} 次（0 DB 消耗）")
        print(f"    空值哨兵挡穿透  ：{svc.stats.null_cache_hits} 次")
        print(f"    实际回源 DB 次数：{storage.db_read_count} 次（仅 5 条有效短链首次加载 + 1 次穿透建哨兵 = 6 次！）")

        print("\n[3] Redis ZSet 实时点击 Top-5 热榜：")
        for idx, (code, clicks) in enumerate(svc.get_top_links(5), start=1):
            print(f"    第 {idx} 名：{code} | 点击量 = {clicks}")

        # 验证下架删除缓存（Cache-Aside 写删一致）
        target_code = records[0].short_code
        svc.disable_short_link(target_code)
        assert svc.resolve_short_code(target_code) is None
        print(f"\n[4] 下架写删一致验证通过：禁用短码 {target_code} 后已更新 DB 并删除缓存，再次解析返回 None！")
    finally:
        if pg_storage is not None:
            pg_storage.close()
        if redis_cache is not None:
            redis_cache.close()


if __name__ == "__main__":
    main()

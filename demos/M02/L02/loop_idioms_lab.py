r"""M02-L02 Demo 2：真值测试陷阱、短路求值、for...else 与 enumerate/zip 惯用法。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L02\loop_idioms_lab.py
"""


def demo_truthiness_trap() -> None:
    """实验 1：Truthy/Falsy 真值测试，以及把 0 当成 None 的经典线上 Bug。"""
    print("=" * 68)
    print("实验 1：Truthy / Falsy 真值测试与 0 vs None 致命陷阱")
    print("=" * 68)

    samples = [0, 0.0, "", [], {}, None, False, "0", [0], -1, "hello"]
    falsy_items = [repr(x) for x in samples if not x]
    truthy_items = [repr(x) for x in samples if x]
    print(f"  被判定为 Falsy（假）的值 : {', '.join(falsy_items)}")
    print(f"  被判定为 Truthy（真）的值: {', '.join(truthy_items)}")
    print()

    # 真实后端场景：前端传来商品库存字段，0 表示售罄，None 表示未填写
    for stock in (15, 0, None):
        # 错误写法：if not stock 把合法的 0 也当成“未传参”
        buggy_msg = "报错：缺少 stock 字段" if not stock else f"更新库存为 {stock}"
        # 正确写法：判空只认 is None
        safe_msg = "报错：缺少 stock 字段" if stock is None else f"更新库存为 {stock}"
        print(f"  stock={stock!r:<4} | 错误写法(if not): {buggy_msg:<16} | 正确写法(is None): {safe_msg}")
    print()


def demo_short_circuit() -> None:
    """实验 2：逻辑短路求值（and / or）如何保护代码不崩溃，以及 or 的默认值陷阱。"""
    print("=" * 68)
    print("实验 2：短路求值（Short-Circuit）护航与 or 默认值陷阱")
    print("=" * 68)

    for total_requests, error_count in ((100, 3), (0, 0)):
        # 当 total_requests == 0 时，左侧为 False，右侧除法根本不会执行，避免 ZeroDivisionError
        is_high_error = total_requests > 0 and (error_count / total_requests > 0.05)
        print(f"  请求={total_requests:<3}, 错误={error_count:<2} -> 是否触发告警: {is_high_error}（未触发除零崩溃）")

    print()
    # or 设默认值的隐蔽坑：用户设置了 0 秒超时（表示不限制），用 or 会被错改成默认值 30
    user_timeout: int | None = 0
    buggy_timeout = user_timeout or 30
    safe_timeout = 30 if user_timeout is None else user_timeout
    print(f"  用户显式传 timeout=0 | 错误写法(x or 30): {buggy_timeout} | 正确写法(is None): {safe_timeout}")
    print()


def demo_for_else() -> None:
    """实验 3：for...else 的真相——循环“没有被 break 打断”才执行 else。"""
    print("=" * 68)
    print("实验 3：for...else 语义实测（没有触发 break 才执行 else）")
    print("=" * 68)

    dangerous_ports = {22, 23, 3389}
    scan_batches = [
        ("测试机 A（开放 80/443/8080）", [80, 443, 8080]),
        ("测试机 B（开放 80/22/443）", [80, 22, 443]),
    ]

    for host_name, open_ports in scan_batches:
        print(f"  正在巡检 {host_name}:")
        for port in open_ports:
            if port in dangerous_ports:
                print(f"    [告警] 发现高危端口 {port}，立即中断巡检（break）！")
                break
        else:
            # 只有整个 for 循环自然跑完、从未执行 break 时，才会进入这里
            print("    [安全] 全部端口扫描完毕，未发现高危端口（触发 else）。")
    print()


def demo_enumerate_and_zip() -> None:
    """实验 4：用 enumerate 和 zip(..., strict=True) 写出地道 Pythonic 循环。"""
    print("=" * 68)
    print("实验 4：enumerate 编号遍历与 zip(..., strict=True) 防静默丢数据")
    print("=" * 68)

    endpoints = ["/api/v1/login", "/api/v1/orders", "/api/v1/pay"]
    print("  [enumerate] 带序号打印接口列表（start=1 符合人类阅读习惯）:")
    for idx, path in enumerate(endpoints, start=1):
        print(f"    {idx}. {path}")

    print()
    skus = ["机械键盘", "人体工学椅", "4K 显示器"]
    prices = [399, 1299, 1899]
    print("  [zip] 并行配对商品名与价格:")
    for sku, price in zip(skus, prices, strict=True):
        print(f"    商品: {sku:<8} | 价格: {price} 元")

    print()
    # 演示长度不一致时：默认 zip 会静默截断，strict=True（Python 3.10+）会立刻报错止损
    short_prices = [399, 1299]
    silent_pairs = list(zip(skus, short_prices))
    print(f"  [危险] 默认 zip 遇到长度不一致会悄悄丢掉末尾元素: {silent_pairs}")
    try:
        list(zip(skus, short_prices, strict=True))
    except ValueError as err:
        print(f"  [安全] zip(..., strict=True) 立刻捕获数据错位 -> ValueError: {err}")


def main() -> None:
    demo_truthiness_trap()
    demo_short_circuit()
    demo_for_else()
    demo_enumerate_and_zip()


if __name__ == "__main__":
    main()

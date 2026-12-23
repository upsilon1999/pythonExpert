r"""M02-L01 Demo 3：浮点精度陷阱（0.1 + 0.2 != 0.3）与金融级金额计算方案。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L01\float_trap_decimal.py
"""

from decimal import ROUND_HALF_UP, Decimal


def demo_ieee754_truth() -> None:
    """实验 1：揭开 0.1 + 0.2 != 0.3 的二进制底层真相。"""
    print("=" * 64)
    print("实验 1：为什么 0.1 + 0.2 不等于 0.3？")
    print("=" * 64)

    result = 0.1 + 0.2
    print(f"0.1 + 0.2           = {result!r}")
    print(f"0.1 + 0.2 == 0.3    -> {result == 0.3}")
    print("\n把它们在内存里的真实近似值展开到小数点后 20 位：")
    print(f"  0.1 实际存的是: {0.1:.20f}")
    print(f"  0.2 实际存的是: {0.2:.20f}")
    print(f"  0.3 实际存的是: {0.3:.20f}")
    print(f"  和  实际算出来: {result:.20f}")
    print()


def demo_ecommerce_float_disaster() -> None:
    """实验 2：用 float 算电商订单总额引发的真实金额漂移事故。"""
    print("=" * 64)
    print("实验 2：电商对账惨案——10,000 笔 0.1 元订单累加")
    print("=" * 64)

    # 场景 A：满减门槛判断失败（用户买了 0.1 + 0.2 元，判断能否抵扣 0.3 元券）
    paid = 0.1 + 0.2
    expected = 0.3
    print(f"[场景 A] 精确核销校验 (0.1 + 0.2 == 0.3): {paid == expected}  <-- 对账失败！")

    # 场景 B：10,000 笔 0.1 元订单用 float 累加
    float_total = 0.0
    for _ in range(10_000):
        float_total += 0.1
    print(f"[场景 B] 10,000 笔 0.1 元累加 (float):   {float_total!r} (应为 1000.0)")
    print(f"         与 1000.0 的误差:               {float_total - 1000.0:+.16f}")
    print()


def demo_industrial_solutions() -> None:
    """实验 3：工业界金融金额计算的两种标准解法（Decimal 与 整数分）。"""
    print("=" * 64)
    print("实验 3：工业界两大标准解法——Decimal（字符串构造）与 整数分（int）")
    print("=" * 64)

    # 解法 1：Decimal（铁律：必须传字符串，严禁传 float！）
    d1 = Decimal("0.1")
    d2 = Decimal("0.2")
    d3 = Decimal("0.3")
    print("[解法 1] Decimal 字符串构造：")
    print(f"  Decimal('0.1') + Decimal('0.2') == Decimal('0.3') -> {d1 + d2 == d3}")

    decimal_total = Decimal("0")
    for _ in range(10_000):
        decimal_total += Decimal("0.1")
    print(f"  10,000 笔 0.1 元累加 (Decimal): {decimal_total}")

    # 反面教材：千万不要把 float 直接塞给 Decimal！
    bad_decimal = Decimal(0.1)
    print(f"\n[新手必踩坑] Decimal(0.1) 直接传 float 的后果：")
    print(f"  Decimal(0.1) = {bad_decimal}")

    # 金融四舍五入：显式指定 ROUND_HALF_UP（普通四舍五入），避开 Python 默认的银行家舍入
    print("\n[金融舍入规范] 内置 round() 默认用银行家舍入（四舍六入五成双）：")
    print(f"  round(2.5) = {round(2.5)}  |  round(3.5) = {round(3.5)}  (2.5 竟然舍成了 2！)")
    price_2_5 = Decimal("2.505").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    print(f"  Decimal('2.505').quantize('0.01', ROUND_HALF_UP) = {price_2_5}")

    # 解法 2：统一用整数“分（cents）”存储和计算（微信支付 / Stripe API 常用方案）
    print("\n[解法 2] 整数“分”方案（无任何小数，天然 100% 精确且运算极快）：")
    unit_price_cents = 10  # 0.10 元 = 10 分
    total_cents = sum(unit_price_cents for _ in range(10_000))
    print(f"  10,000 笔 10 分累加 = {total_cents} 分（展示给前端：{total_cents / 100:.2f} 元）")


if __name__ == "__main__":
    demo_ieee754_truth()
    demo_ecommerce_float_disaster()
    demo_industrial_solutions()

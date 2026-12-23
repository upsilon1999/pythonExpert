"""M01-L02 L2 Demo 2: VS Code 断点单步调试实战场（含 2 处预设隐蔽逻辑 Bug）.

运行方式（在 pyexpert 环境中执行）：
    python .\demos\M01\L02\debug_playground.py

挑战规则：
1. 本脚本语法完全正确，运行不会报错崩溃，但算出的“实付金额”是错的！
2. 禁止使用 print() 瞎猜，请严格使用 VS Code 断点（Breakpoint）、
   单步跳过（F10）、单步进入（F11）、变量面板（Variables）、
   监视面板（Watch）与调用栈（Call Stack）定位并修复全部 2 处逻辑 Bug。

业务规则说明（金额统一以“分”为单位避免小数精度干扰，100 分 = 1.00 元）：
- 规则 1：计算所有商品原价总和（单价 * 数量）。
- 规则 2：阶梯满折——原价总和“满 200.00 元（>= 20000 分）”享受 9 折（优惠 10%）。
- 规则 3：满减优惠券——在整单折后价的基础上，一次性扣除一张 15.00 元（1500 分）优惠券，
          实付金额最低为 0 分。
"""

from __future__ import annotations


def calculate_item_subtotal(unit_price_cents: int, quantity: int) -> int:
    """计算单种商品的小计金额（单位：分）。"""
    return unit_price_cents * quantity


def apply_tier_discount(raw_total_cents: int) -> int:
    """规则 2：原价满 200.00 元（20000 分）打 9 折。"""
    threshold_cents = 20000
    # 提示：在此处用 F11（单步进入）观察 raw_total_cents 与判断条件
    if raw_total_cents > threshold_cents:
        discount_cents = raw_total_cents * 10 // 100
        return raw_total_cents - discount_cents
    return raw_total_cents


def checkout_cart(items: list[dict[str, int | str]], coupon_cents: int) -> int:
    """结算整张购物车，返回最终实付金额（单位：分）。"""
    running_total_cents = 0

    for item in items:
        price = int(item["unit_price_cents"])
        qty = int(item["quantity"])
        subtotal = calculate_item_subtotal(price, qty)
        running_total_cents += subtotal
        # 提示：在 Watch 面板监视 running_total_cents，按 F10 观察每轮循环的变化
        running_total_cents -= coupon_cents

    discounted_total_cents = apply_tier_discount(running_total_cents)
    final_cents = max(discounted_total_cents, 0)
    return final_cents


def format_yuan(cents: int) -> str:
    """将“分”格式化为“元”字符串（例如 16500 -> '165.00 元'）。"""
    return f"{cents / 100:.2f} 元"


def main() -> None:
    # 测试订单：
    # - Python 工程实战书：80.00 元 x 1 = 80.00 元
    # - 机械键盘键帽套装：60.00 元 x 2 = 120.00 元
    # 原价总和 = 80.00 + 120.00 = 200.00 元（恰好达到满 200 打 9 折门槛！）
    # 9 折后   = 200.00 * 0.9 = 180.00 元
    # 减优惠券 = 180.00 - 15.00 = 165.00 元（预期正确实付金额）
    cart_items: list[dict[str, int | str]] = [
        {"name": "Python 工程实战书", "unit_price_cents": 8000, "quantity": 1},
        {"name": "机械键盘键帽套装", "unit_price_cents": 6000, "quantity": 2},
    ]
    coupon_cents = 1500
    expected_cents = 16500

    actual_cents = checkout_cart(cart_items, coupon_cents)

    print("=" * 56)
    print("  购物车结算结果核对")
    print("=" * 56)
    print(f"预期实付金额 : {format_yuan(expected_cents)} ({expected_cents} 分)")
    print(f"实际算出金额 : {format_yuan(actual_cents)} ({actual_cents} 分)")

    if actual_cents == expected_cents:
        print("[PASS] 恭喜！金额完全正确，你已通过断点排错挑战！")
    else:
        diff = actual_cents - expected_cents
        print(
            f"[FAIL] 金额异常！偏差 {format_yuan(diff)}。"
            "请在 VS Code 中打断点单步排查！"
        )


if __name__ == "__main__":
    main()

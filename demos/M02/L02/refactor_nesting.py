r"""M02-L02 Demo 1：嵌套地狱重构——用卫语句（Guard Clause）+ 查表法消除 5 层嵌套。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L02\refactor_nesting.py
"""

from decimal import Decimal, ROUND_HALF_UP

# 会员等级折扣查表（单一真相源：把折扣率与展示文案统一沉淀为一张数据映射表）
TIER_DISCOUNT_RULES: dict[str, tuple[Decimal, str]] = {
    "vip": (Decimal("0.15"), "VIP 会员"),
    "gold": (Decimal("0.10"), "黄金会员"),
    "silver": (Decimal("0.05"), "白银会员"),
    "normal": (Decimal("0.00"), "普通会员"),
}

MIN_DISCOUNT_AMOUNT = Decimal("100.00")


def _quantize_money(amount: Decimal) -> Decimal:
    """将金额按商业四舍五入规则精确修约到分（两位小数）。"""
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_discount_nested(
    *,
    user_active: bool,
    order_status: str,
    order_amount: Decimal,
    member_tier: str,
) -> tuple[bool, Decimal, str]:
    """【反面教材】5 层深层嵌套的“箭头代码（Arrow Code）”。

    返回: (是否允许享受折扣, 折扣金额, 说明原因)
    """
    if user_active:
        if order_status != "cancelled":
            if order_amount > Decimal("0"):
                if order_amount >= MIN_DISCOUNT_AMOUNT:
                    if member_tier == "vip":
                        discount = _quantize_money(order_amount * Decimal("0.15"))
                        return True, discount, "VIP 会员立减 15%"
                    elif member_tier == "gold":
                        discount = _quantize_money(order_amount * Decimal("0.10"))
                        return True, discount, "黄金会员立减 10%"
                    elif member_tier == "silver":
                        discount = _quantize_money(order_amount * Decimal("0.05"))
                        return True, discount, "白银会员立减 5%"
                    elif member_tier == "normal":
                        return False, Decimal("0.00"), "普通会员暂无专属折扣"
                    else:
                        return False, Decimal("0.00"), f"未知会员等级: {member_tier}"
                else:
                    return False, Decimal("0.00"), "订单金额未满 100.00 元门槛"
            else:
                return False, Decimal("0.00"), "订单金额必须大于 0"
        else:
            return False, Decimal("0.00"), "已取消的订单不可参与折扣"
    else:
        return False, Decimal("0.00"), "账号未激活或已冻结"


def calculate_discount_clean(
    *,
    user_active: bool,
    order_status: str,
    order_amount: Decimal,
    member_tier: str,
) -> tuple[bool, Decimal, str]:
    """【工业级重构】卫语句（Guard Clause）提前拦截 + 查表法（Lookup Table）。

    核心优势：
    1. 所有异常/边界条件在顶部“安检口”直接 return 拦截，最大嵌套深度从 5 层降为 1 层；
    2. 新增会员等级（如 diamond）只需往 TIER_DISCOUNT_RULES 字典加一行，无需改核心逻辑。
    """
    # --- 卫语句区：一关不过，立刻拦下（Fail Fast） ---
    if not user_active:
        return False, Decimal("0.00"), "账号未激活或已冻结"

    if order_status == "cancelled":
        return False, Decimal("0.00"), "已取消的订单不可参与折扣"

    if order_amount <= Decimal("0"):
        return False, Decimal("0.00"), "订单金额必须大于 0"

    if order_amount < MIN_DISCOUNT_AMOUNT:
        return False, Decimal("0.00"), "订单金额未满 100.00 元门槛"

    # --- 查表法区：数据驱动代替冗长 elif 链 ---
    rule = TIER_DISCOUNT_RULES.get(member_tier)
    if rule is None:
        return False, Decimal("0.00"), f"未知会员等级: {member_tier}"

    rate, tier_label = rule
    if rate == Decimal("0"):
        return False, Decimal("0.00"), f"{tier_label}暂无专属折扣"

    # --- 主干业务区：走到这里的数据 100% 合法，逻辑一眼看穿 ---
    discount = _quantize_money(order_amount * rate)
    percent = int(rate * 100)
    return True, discount, f"{tier_label}立减 {percent}%"


def main() -> None:
    print("=" * 72)
    print("M02-L02 Demo 1：5 层嵌套箭头代码 vs 卫语句 + 查表法 等价性实测")
    print("=" * 72)

    test_cases = [
        ("正常 VIP 订单", True, "pending", Decimal("299.90"), "vip"),
        ("正常黄金会员订单", True, "pending", Decimal("150.00"), "gold"),
        ("正常白银会员订单", True, "pending", Decimal("100.00"), "silver"),
        ("普通会员无折扣", True, "pending", Decimal("500.00"), "normal"),
        ("未满 100 元门槛", True, "pending", Decimal("99.99"), "vip"),
        ("非法 0 元订单", True, "pending", Decimal("0.00"), "vip"),
        ("已取消订单", True, "cancelled", Decimal("200.00"), "gold"),
        ("已冻结账号", False, "pending", Decimal("200.00"), "vip"),
        ("未知会员等级", True, "pending", Decimal("200.00"), "diamond"),
    ]

    for case_name, active, status, amount, tier in test_cases:
        old_res = calculate_discount_nested(
            user_active=active,
            order_status=status,
            order_amount=amount,
            member_tier=tier,
        )
        new_res = calculate_discount_clean(
            user_active=active,
            order_status=status,
            order_amount=amount,
            member_tier=tier,
        )
        assert old_res == new_res, f"重构行为不一致！{old_res} != {new_res}"

        eligible, discount, reason = new_res
        tag = "通过" if eligible else "拦截"
        print(f"[{tag}] {case_name:<12} | 折扣={discount:>6} 元 | 说明={reason}")

    print("-" * 72)
    print("全部 9 组用例断言通过：重构前后结果 100% 一致！")
    print("结构对比：最大条件嵌套深度 5 层 -> 1 层；新增会员等级仅需修改 1 张字典表。")


if __name__ == "__main__":
    main()

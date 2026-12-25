"""
M02-L05 Demo 3（核心 L2）：继承爆炸 vs 组合优于继承（Composition + Protocol）

业务场景：电商支付系统需要支持两个独立变化维度：
  1) 支付通道（微信支付 / 支付宝 / 未来新增 Apple Pay）
  2) 认证扣款方式（扫码确认 / 免密代扣 / 未来新增刷脸支付）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L05\\composition_over_inheritance.py
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ===========================================================================
# 反面教材：用多层继承硬凑组合 -> 类爆炸（M 个通道 × N 种认证 = M*N 个子类！）
# ===========================================================================
class BasePayment:
    def pay(self, amount: Decimal) -> str:
        raise NotImplementedError


class WeChatQRCodePayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 微信支付 + 扫码确认 -> 扣款 {amount:.2f} 元"


class WeChatPasswordlessPayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 微信支付 + 免密代扣 -> 扣款 {amount:.2f} 元"


class AlipayQRCodePayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 支付宝   + 扫码确认 -> 扣款 {amount:.2f} 元"


class AlipayPasswordlessPayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 支付宝   + 免密代扣 -> 扣款 {amount:.2f} 元"


# 如果明天产品经理要加“银联、ApplePay”和“刷脸、指纹”：
# 4 个通道 × 4 种认证 = 16 个子类！改一行微信日志逻辑要改 4 个类！


# ===========================================================================
# 工业正解：组合优于继承（Composition）+ Protocol 鸭子类型接口
# ===========================================================================
class PaymentChannel(Protocol):
    """支付通道协议：只要实现了 channel_name 和 charge 方法，就自动满足该协议！"""

    channel_name: str

    def charge(self, amount: Decimal) -> str: ...


class AuthStrategy(Protocol):
    """认证方式协议：无需显式继承，只需提供同名同签名的方法即可（结构化子类型）。"""

    def verify(self, user_id: str, amount: Decimal) -> str: ...


# --- 维度 1：独立的支付通道积木（新增通道只需加 1 个类） ---
class WeChatChannel:
    channel_name = "微信支付"

    def charge(self, amount: Decimal) -> str:
        return f"调用微信网关扣款 {amount:.2f} 元"


class AlipayChannel:
    channel_name = "支付宝"

    def charge(self, amount: Decimal) -> str:
        return f"调用支付宝网关扣款 {amount:.2f} 元"


# --- 维度 2：独立的认证方式积木（新增认证只需加 1 个类） ---
class QRCodeAuth:
    def verify(self, user_id: str, amount: Decimal) -> str:
        return f"用户 {user_id} 扫码验证通过"


class PasswordlessAuth:
    def __init__(self, max_limit: Decimal = Decimal("200.00")) -> None:
        self.max_limit = max_limit

    def verify(self, user_id: str, amount: Decimal) -> str:
        if amount > self.max_limit:
            raise ValueError(f"金额 {amount} 超过免密上限 {self.max_limit}")
        return f"用户 {user_id} 小额免密放行"


# --- 核心服务：通过“组合（has-a）”自由装配两块积木 ---
@dataclass
class PaymentService:
    """
    组合（Composition）：PaymentService 既不是微信也不是扫码，
    它“拥有（has-a）”一个通道对象和一个认证对象，像插拔乐高一样自由组合！
    """

    channel: PaymentChannel
    auth: AuthStrategy

    def checkout(self, user_id: str, amount: Decimal) -> str:
        auth_log = self.auth.verify(user_id, amount)
        charge_log = self.channel.charge(amount)
        return f"[组合版] [{self.channel.channel_name}] {auth_log} -> {charge_log}"


def demo_inheritance_vs_composition() -> None:
    section("对比 1：继承版（2×2 就要写 4 个死板子类，扩展即爆炸）")
    for payment in (
        WeChatQRCodePayment(),
        WeChatPasswordlessPayment(),
        AlipayQRCodePayment(),
        AlipayPasswordlessPayment(),
    ):
        print(" ", payment.pay(Decimal("88.00")))

    section("对比 2：组合 + Protocol 版（2+2 块积木自由装配出 4 种能力）")
    wechat_qr = PaymentService(channel=WeChatChannel(), auth=QRCodeAuth())
    alipay_fast = PaymentService(
        channel=AlipayChannel(),
        auth=PasswordlessAuth(max_limit=Decimal("200.00")),
    )

    r1 = wechat_qr.checkout("u_1001", Decimal("599.00"))
    r2 = alipay_fast.checkout("u_1002", Decimal("88.00"))
    print(" ", r1)
    print(" ", r2)
    assert "微信支付" in r1 and "扫码验证通过" in r1
    assert "支付宝" in r2 and "小额免密放行" in r2

    # 验证免密超额拦截
    try:
        alipay_fast.checkout("u_1002", Decimal("500.00"))
    except ValueError as err:
        print("  超额免密拦截:", repr(err))

    section("对比 3：零侵入热插拔——单元测试用 FakeChannel 替换真实支付网关")

    class FakeChannel:
        """无需继承任何父类！只要长着 channel_name 和 charge，就是合格的 PaymentChannel。"""

        channel_name = "测试模拟网关"

        def charge(self, amount: Decimal) -> str:
            return f"模拟扣款 {amount:.2f} 元（不发真实网络请求）"

    test_svc = PaymentService(channel=FakeChannel(), auth=QRCodeAuth())
    r3 = test_svc.checkout("test_user", Decimal("1.00"))
    print(" ", r3)
    assert "测试模拟网关" in r3


if __name__ == "__main__":
    demo_inheritance_vs_composition()
    print("\n[OK] Demo 3 全部实验与断言通过！")

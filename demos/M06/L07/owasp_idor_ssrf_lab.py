r"""M06-L07 L2/L3 OWASP API Top 10 攻防实验室：IDOR 水平越权复现修复 + SSRF 内网探测防御。

路径：demos/M06/L07/owasp_idor_ssrf_lab.py
运行命令（Windows 11 PowerShell，纯标准库零依赖，开箱即跑！）：
    cd E:\workspace\pythonExpert\demos\M06\L07
    python .\owasp_idor_ssrf_lab.py
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

# ==============================================================================
# 攻防 1：API1:2023 Broken Object Level Authorization（IDOR 水平越权）
# ==============================================================================


@dataclass(frozen=True)
class OrderRecord:
    order_id: int
    owner_user_id: int
    buyer_phone: str
    shipping_address: str
    amount_yuan: str


MOCK_ORDERS_DB: dict[int, OrderRecord] = {
    1001: OrderRecord(1001, owner_user_id=10, buyer_phone="13800001010", shipping_address="北京市朝阳区A座", amount_yuan="12999.00"),
    1002: OrderRecord(1002, owner_user_id=20, buyer_phone="13900002020", shipping_address="上海市浦东新区B座", amount_yuan="8999.00"),
}


def vulnerable_get_order(order_id: int, current_user_id: int) -> tuple[int, dict[str, object]]:
    """【反面教材】只校验了“已登录”，却忘了校验“这张订单是不是当前登录用户的”！"""
    _ = current_user_id  # 致命疏忽：压根没用 current_user_id 做权属比对！
    order = MOCK_ORDERS_DB.get(order_id)
    if order is None:
        return 404, {"error": "Order not found"}
    return 200, {
        "order_id": order.order_id,
        "owner_user_id": order.owner_user_id,
        "buyer_phone": order.buyer_phone,
        "shipping_address": order.shipping_address,
    }


def hardened_get_order(
    order_id: int,
    current_user_id: int,
    current_role: str = "buyer",
) -> tuple[int, dict[str, object]]:
    """【工业级正例】强制执行对象级权属校验（仅订单本人或 admin 管理员可访问）。"""
    order = MOCK_ORDERS_DB.get(order_id)
    if order is None:
        return 404, {"error": "Order not found"}
    if order.owner_user_id != current_user_id and current_role != "admin":
        return 403, {"error": "FORBIDDEN: 无权访问他人订单（IDOR 水平越权已被拦截）"}
    return 200, {
        "order_id": order.order_id,
        "owner_user_id": order.owner_user_id,
        "buyer_phone": order.buyer_phone,
        "shipping_address": order.shipping_address,
    }


# ==============================================================================
# 攻防 2：API7:2023 Server-Side Request Forgery（SSRF 服务端请求伪造）
# ==============================================================================


class UnsafeOutboundUrlError(ValueError):
    """服务端外链地址未通过 SSRF 安全校验。"""


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_safe_outbound_url(raw_url: str, *, resolve_dns: bool = False) -> str:
    """生产级 SSRF 防御校验器：仅允许公网 http/https，严格拦截回环/私网/云元数据地址。"""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeOutboundUrlError(f"禁止的协议类型：{parsed.scheme!r}（仅允许 http/https）")
    if parsed.username or parsed.password:
        raise UnsafeOutboundUrlError("URL 严禁内嵌用户名或密码凭证")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise UnsafeOutboundUrlError("URL 缺少合法主机名")
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
        raise UnsafeOutboundUrlError(f"禁止访问本机或局域网域名：{hostname}")

    # 1. 若主机名本身就是字面 IP（如 127.0.0.1 / 169.254.169.254 / ::1），直接判定网段
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_forbidden_ip(literal_ip):
            raise UnsafeOutboundUrlError(f"命中 SSRF 黑名单网段（内网/回环/云元数据）：{literal_ip}")
        return raw_url.strip()

    # 2. 若是域名且开启 DNS 解析，将全部 A/AAAA 解析记录逐一核查，防 DNS 指向内网
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise UnsafeOutboundUrlError(f"域名解析失败：{hostname}") from exc
        for _family, _type, _proto, _canon, sockaddr in infos:
            resolved_ip = ipaddress.ip_address(sockaddr[0])
            if _is_forbidden_ip(resolved_ip):
                raise UnsafeOutboundUrlError(f"域名 {hostname} 解析到禁止的内网 IP：{resolved_ip}")

    return raw_url.strip()


def main() -> int:
    print("=" * 76)
    print("[攻防 1] IDOR 水平越权复现与权属校验修复（攻击者=用户 10，目标=用户 20 的订单 1002）")
    print("=" * 76)

    vuln_code, vuln_body = vulnerable_get_order(order_id=1002, current_user_id=10)
    print(f"  ❌ 漏洞接口（未校验权属）：HTTP {vuln_code} -> 竟然泄露了他人手机号与地址：{vuln_body}")
    assert vuln_code == 200 and vuln_body["owner_user_id"] == 20

    safe_code, safe_body = hardened_get_order(order_id=1002, current_user_id=10, current_role="buyer")
    print(f"  ✅ 加固接口（本人校验）  ：HTTP {safe_code} -> {safe_body}")
    assert safe_code == 403

    own_code, own_body = hardened_get_order(order_id=1001, current_user_id=10, current_role="buyer")
    print(f"  ✅ 访问自己订单 1001     ：HTTP {own_code} -> owner={own_body['owner_user_id']}")
    assert own_code == 200

    admin_code, _ = hardened_get_order(order_id=1002, current_user_id=99, current_role="admin")
    print(f"  ✅ 管理员客服排查 1002   ：HTTP {admin_code} -> 合法放行")
    assert admin_code == 200

    print("\n" + "=" * 76)
    print("[攻防 2] SSRF 服务端请求伪造攻防验证（拦截回环 / 内网 Redis / 云元数据 / file 协议）")
    print("=" * 76)

    malicious_urls = [
        ("本机内网服务探测", "http://127.0.0.1:16393/"),
        ("AWS/阿里云元数据窃取", "http://169.254.169.254/latest/meta-data/iam/security-credentials/"),
        ("私有内网网段扫描", "http://10.0.0.5:5432/"),
        ("IPv6 回环绕过尝试", "http://[::1]:8000/metrics"),
        ("本地文件读取协议", "file:///etc/passwd"),
        ("本地域名绕过尝试", "http://localhost:19090/api/v1/targets"),
    ]
    for label, bad_url in malicious_urls:
        try:
            validate_safe_outbound_url(bad_url)
            raise AssertionError(f"危险地址未被拦截：{bad_url}")
        except UnsafeOutboundUrlError as exc:
            print(f"  🛡️ 已拦截 [{label:<14}] {bad_url}\n     -> 原因：{exc}")

    good_url = "https://cdn.example.com/images/rtx5090.png"
    assert validate_safe_outbound_url(good_url) == good_url
    print(f"  ✅ 合法公网资源放行：{good_url}")
    print("\n✅ [全部通过] IDOR 水平越权与 SSRF 内网探测防线验证完成！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

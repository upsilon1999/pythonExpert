"""P3-flash-commerce 生产级 SSRF（服务端请求伪造）防御与安全外链校验工具（MS-4 v4.0.0）。

路径：projects/p3_flash_commerce/src/flash_commerce/core/security_utils.py
适用场景：商品封面图抓取、商户 Webhook 回调地址配置等所有服务端对外发起 HTTP 请求的入口。
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeOutboundUrlError(ValueError):
    """外链 URL 未通过 OWASP SSRF 安全校验。"""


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
    """校验服务端外链 URL：仅允许公网 http/https，严防探测内网/回环/云元数据服务。"""
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme not in {"http", "https"}:
        raise UnsafeOutboundUrlError(f"禁止的 URL 协议：{parsed.scheme!r}（仅允许 http/https）")
    if parsed.username or parsed.password:
        raise UnsafeOutboundUrlError("外链 URL 严禁内嵌用户名或密码凭证")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise UnsafeOutboundUrlError("外链 URL 缺少合法主机名")
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
        raise UnsafeOutboundUrlError(f"禁止访问本机或内网域名：{hostname}")

    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_forbidden_ip(literal_ip):
            raise UnsafeOutboundUrlError(f"命中 SSRF 禁止网段（私网/回环/云元数据）：{literal_ip}")
        return cleaned

    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(hostname, port)
        except socket.gaierror as exc:
            raise UnsafeOutboundUrlError(f"外链域名 DNS 解析失败：{hostname}") from exc
        for _family, _type, _proto, _canon, sockaddr in infos:
            resolved_ip = ipaddress.ip_address(sockaddr[0])
            if _is_forbidden_ip(resolved_ip):
                raise UnsafeOutboundUrlError(f"外链域名 {hostname} 解析到禁止的内网 IP：{resolved_ip}")

    return cleaned

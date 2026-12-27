# 文件路径：demos/M04/L01/http_client_probe.py
"""
M04-L01 核心 L2 Demo 2：网络协议全景探测器（DNS 解析 + 原始 HTTP 报文 + Keep-Alive 实测 + HTTPS/TLS 透视）

实验设计（4 个层层递进的实证实验）：
  1. 实验 1（DNS 解析直觉）：用 socket.getaddrinfo() 观测域名如何被翻译成 IP 地址与端口。
  2. 实验 2（剥开 HTTP 原始报文）：用原生 TCP socket 手拼 GET / POST(中文 UTF-8) / 302 / 404，
     直观呈现请求行、请求头、空行(\\r\\n\\r\\n)、Content-Length 字节数陷阱与状态码。
  3. 实验 3（短连接 vs Keep-Alive 连接复用实测对比）：
     连续发 200 次 HTTP 请求，对比“每次新建 TCP 连接(Connection: close)”与“1 条 TCP 连接复用(Keep-Alive)”
     在 TCP 握手次数与总耗时上的显著差距，并推算真实公网 30ms RTT 下的延迟鸿沟！
  4. 实验 4（HTTPS / TLS 加密本质与证书检查）：
     - 离线部分：检查本机 OpenSSL 版本与系统受信任根 CA 证书库规模，并演示“明文窃听 vs 会话密钥加密”；
     - 可选在线探针（加 `--tls-host www.baidu.com`）：真实完成一次公网 TLS 握手，打印协议版本、加密套件与证书详情！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  默认（全离线自包含运行，自动起临时本地服务完成全部 4 个实验）：
      python .\\demos\\M04\\L01\\http_client_probe.py
  进阶（同时对真实公网 HTTPS 站点执行 TLS 证书与加密套件探测）：
      python .\\demos\\M04\\L01\\http_client_probe.py --tls-host www.baidu.com
  连接你自己在另一个终端手动启动的 raw_socket_http.py（127.0.0.1:8080）：
      python .\\demos\\M04\\L01\\http_client_probe.py --external-port 8080
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import socket
import ssl
import threading
import time
from dataclasses import dataclass

HEADER_END = b"\r\n\r\n"


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


@dataclass(slots=True)
class RawHttpResponse:
    """客户端解析出的原始 HTTP 响应。"""

    status_line: str
    status_code: int
    headers: dict[str, str]
    body: bytes
    raw_head: bytes


def recv_http_response(sock: socket.socket, buffer: bytearray) -> RawHttpResponse:
    """严格按 HTTP/1.1 协议从 TCP 字节流中读取一条完整响应（支持 Keep-Alive 复用）。"""
    while HEADER_END not in buffer:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("服务端提前关闭了连接")
        buffer.extend(chunk)

    end_idx = buffer.index(HEADER_END)
    raw_head = bytes(buffer[:end_idx])
    del buffer[: end_idx + len(HEADER_END)]

    lines = raw_head.decode("iso-8859-1").split("\r\n")
    status_line = lines[0]
    status_code = int(status_line.split(" ", 2)[1])

    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    content_length = int(headers.get("content-length", "0"))
    while len(buffer) < content_length:
        chunk = sock.recv(min(4096, content_length - len(buffer)))
        if not chunk:
            break
        buffer.extend(chunk)

    body = bytes(buffer[:content_length])
    del buffer[:content_length]
    return RawHttpResponse(
        status_line=status_line,
        status_code=status_code,
        headers=headers,
        body=body,
        raw_head=raw_head,
    )


class EmbeddedMiniHttpServer:
    """
    自包含的轻量级本地 HTTP/1.1 演示服务端（仅在未指定 --external-port 时后台启动）。
    精确统计建立过的 TCP 连接总数与处理过的 HTTP 请求总数，供实验 2 和实验 3 实证使用。
    """

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(128)
        self._sock.settimeout(0.2)
        self.host, self.port = self._sock.getsockname()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.tcp_connections_accepted = 0
        self.http_requests_handled = 0
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)
        self._sock.close()

    def reset_counters(self) -> None:
        with self._lock:
            self.tcp_connections_accepted = 0
            self.http_requests_handled = 0

    def _serve_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with self._lock:
                self.tcp_connections_accepted += 1
                conn_id = self.tcp_connections_accepted
            threading.Thread(target=self._handle_conn, args=(conn, conn_id), daemon=True).start()

    def _handle_conn(self, conn: socket.socket, conn_id: int) -> None:
        conn.settimeout(3.0)
        buf = bytearray()
        seq = 0
        try:
            while not self._stop.is_set():
                while HEADER_END not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        return
                    buf.extend(chunk)
                end_idx = buf.index(HEADER_END)
                head_text = bytes(buf[:end_idx]).decode("iso-8859-1")
                del buf[: end_idx + len(HEADER_END)]

                lines = head_text.split("\r\n")
                method, target, _ = lines[0].split(" ", 2)
                headers: dict[str, str] = {}
                for line in lines[1:]:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        headers[k.strip().lower()] = v.strip()

                cl = int(headers.get("content-length", "0"))
                while len(buf) < cl:
                    chunk = conn.recv(min(4096, cl - len(buf)))
                    if not chunk:
                        return
                    buf.extend(chunk)
                body = bytes(buf[:cl])
                del buf[:cl]

                seq += 1
                with self._lock:
                    self.http_requests_handled += 1

                keep_alive = headers.get("connection", "").lower() != "close"
                conn_val = "keep-alive" if keep_alive else "close"

                if method == "GET" and target.startswith("/api/ping"):
                    status = "200 OK"
                    resp_body = json.dumps(
                        {"ok": True, "conn_id": conn_id, "seq": seq},
                        ensure_ascii=False,
                    ).encode("utf-8")
                    extra = "Content-Type: application/json; charset=utf-8\r\n"
                elif method == "POST" and target == "/api/echo":
                    status = "201 Created"
                    text = body.decode("utf-8", errors="replace")
                    resp_body = json.dumps(
                        {"received_bytes": len(body), "received_chars": len(text), "echo": text},
                        ensure_ascii=False,
                    ).encode("utf-8")
                    extra = "Content-Type: application/json; charset=utf-8\r\n"
                elif method == "GET" and target == "/old-path":
                    status = "302 Found"
                    resp_body = b"Moved temporarily"
                    extra = "Content-Type: text/plain; charset=utf-8\r\nLocation: /api/ping\r\n"
                else:
                    status = "404 Not Found"
                    resp_body = json.dumps({"error": "Not Found", "path": target}).encode("utf-8")
                    extra = "Content-Type: application/json; charset=utf-8\r\n"

                raw_resp = (
                    f"HTTP/1.1 {status}\r\n"
                    f"{extra}"
                    f"Content-Length: {len(resp_body)}\r\n"
                    f"Connection: {conn_val}\r\n"
                    f"X-TCP-Conn-Id: {conn_id}\r\n"
                    f"X-Conn-Request-Seq: {seq}\r\n"
                    f"\r\n"
                ).encode("iso-8859-1") + resp_body
                conn.sendall(raw_resp)
                if not keep_alive:
                    return
        except (TimeoutError, OSError):
            return
        finally:
            conn.close()


def demo_1_dns_resolution(host_to_resolve: str) -> None:
    section("实验 1：DNS 解析透视 —— 域名是怎么变成 IP 地址和端口的？")
    print(f"  本机主机名（Hostname）: {socket.gethostname()}")

    infos = socket.getaddrinfo("localhost", 8080, type=socket.SOCK_STREAM)
    print("  解析 'localhost:8080' 的操作系统返回结果：")
    for family, _, _, _, sockaddr in infos:
        ver = "IPv6" if family == socket.AF_INET6 else "IPv4"
        print(f"    - [{ver}] 目标地址 = {sockaddr[0]} , 端口 = {sockaddr[1]}")

    if host_to_resolve:
        print(f"\n  尝试向 DNS 解析公网域名 '{host_to_resolve}:443' ...")
        try:
            t0 = time.perf_counter()
            ext_infos = socket.getaddrinfo(host_to_resolve, 443, type=socket.SOCK_STREAM)
            cost_ms = (time.perf_counter() - t0) * 1000
            seen: set[str] = set()
            for family, _, _, _, sockaddr in ext_infos:
                ip = str(sockaddr[0])
                if ip not in seen:
                    seen.add(ip)
                    ver = "IPv6" if family == socket.AF_INET6 else "IPv4"
                    print(f"    - [{ver}] {host_to_resolve} -> {ip}:443（耗时 {cost_ms:.1f} ms）")
        except OSError as exc:
            print(f"    [离线/网络受限提示] 无法解析公网域名 {host_to_resolve}（{exc}），不影响后续离线实验。")


def demo_2_raw_http_messages(host: str, port: int) -> None:
    section("实验 2：剥开 HTTP 外壳 —— 用原生 TCP Socket 手拼 4 种典型 HTTP 报文")

    def visualize_crlf(raw: bytes) -> str:
        return raw.decode("utf-8", errors="replace").replace("\r\n", "\\r\\n\n      ")

    with socket.create_connection((host, port), timeout=3.0) as sock:
        buf = bytearray()

        # 1) GET 200 OK
        req_get = (
            f"GET /api/ping?lang=python HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"User-Agent: ProbeClient/1.0\r\n"
            f"\r\n"
        ).encode("ascii")
        sock.sendall(req_get)
        resp_get = recv_http_response(sock, buf)
        print("  [用例 A：GET /api/ping -> 200 OK]")
        print(f"    发出的原始请求：\n      {visualize_crlf(req_get).strip()}")
        print(f"    收到的状态行  ：{resp_get.status_line}")
        print(f"    收到的响应体  ：{resp_get.body.decode('utf-8')}")

        # 2) POST 201 Created（重点演示 UTF-8 字节数 vs 字符数！）
        cn_text = '{"msg": "你好，HTTP！"}'
        body_bytes = cn_text.encode("utf-8")
        req_post = (
            f"POST /api/echo HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body_bytes)}\r\n"
            f"\r\n"
        ).encode("ascii") + body_bytes
        sock.sendall(req_post)
        resp_post = recv_http_response(sock, buf)
        print("\n  [用例 B：POST /api/echo（含中文 UTF-8）-> 201 Created]")
        print(
            f"    铁律验证：字符串 len(cn_text) = {len(cn_text)} 字符，"
            f"但 UTF-8 编码后 len(body_bytes) = {len(body_bytes)} 字节（Content-Length 必须填字节数！）"
        )
        print(f"    收到的状态行  ：{resp_post.status_line}")
        print(f"    收到的响应体  ：{resp_post.body.decode('utf-8')}")

        # 3) GET 302 Found（重定向）
        req_302 = f"GET /old-path HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode("ascii")
        sock.sendall(req_302)
        resp_302 = recv_http_response(sock, buf)
        print("\n  [用例 C：GET /old-path -> 302 Found（临时重定向）]")
        print(f"    收到的状态行  ：{resp_302.status_line}")
        print(f"    Location 响应头：{resp_302.headers.get('location')}（浏览器看到 302 会自动再发一次请求去新地址）")

        # 4) GET 404 Not Found（并在最后一次请求显式声明 Connection: close）
        req_404 = (
            f"GET /no-such-page HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        ).encode("ascii")
        sock.sendall(req_404)
        resp_404 = recv_http_response(sock, buf)
        print("\n  [用例 D：GET /no-such-page -> 404 Not Found]")
        print(f"    收到的状态行  ：{resp_404.status_line}")
        print(f"    收到的响应体  ：{resp_404.body.decode('utf-8')}")
        print(
            f"    复用证实      ：上述 4 次不同请求全部走了同一条 TCP 连接（X-TCP-Conn-Id="
            f"{resp_404.headers.get('x-tcp-conn-id')}，请求序号从 1 递增到 {resp_404.headers.get('x-conn-request-seq')}）！"
        )


def demo_3_short_vs_keepalive(
    host: str,
    port: int,
    server: EmbeddedMiniHttpServer | None,
    count: int = 200,
) -> None:
    section(f"实验 3（L2 核心实证）：短连接（Connection: close）vs 长连接（Keep-Alive）发送 {count} 次请求")

    # 模式 A：短连接 —— 每次请求都新建 TCP 连接（重复经历三次握手 + 四次挥手！）
    if server is not None:
        server.reset_counters()
    req_close = (
        f"GET /api/ping HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Connection: close\r\n"
        f"\r\n"
    ).encode("ascii")

    t0 = time.perf_counter()
    for _ in range(count):
        with socket.create_connection((host, port), timeout=3.0) as sock:
            sock.sendall(req_close)
            resp = recv_http_response(sock, bytearray())
            assert resp.status_code == 200
    short_ms = (time.perf_counter() - t0) * 1000
    short_tcp_conns = server.tcp_connections_accepted if server is not None else count

    # 模式 B：HTTP/1.1 Keep-Alive —— 只建立 1 次 TCP 连接，在同一根管道里发完所有请求！
    if server is not None:
        server.reset_counters()
    req_keep = (
        f"GET /api/ping HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Connection: keep-alive\r\n"
        f"\r\n"
    ).encode("ascii")

    t0 = time.perf_counter()
    with socket.create_connection((host, port), timeout=3.0) as sock:
        buf = bytearray()
        for _ in range(count):
            sock.sendall(req_keep)
            resp = recv_http_response(sock, buf)
            assert resp.status_code == 200
    keep_ms = (time.perf_counter() - t0) * 1000
    keep_tcp_conns = server.tcp_connections_accepted if server is not None else 1

    speedup = short_ms / keep_ms if keep_ms > 0 else 0.0
    print(f"  [模式 A：短连接 close]      新建 TCP 连接 = {short_tcp_conns:>3d} 次 | 总耗时 = {short_ms:>7.2f} ms")
    print(f"  [模式 B：长连接 Keep-Alive] 新建 TCP 连接 = {keep_tcp_conns:>3d} 次 | 总耗时 = {keep_ms:>7.2f} ms")
    print(f"  >>> 实测结论：即使在本机回环零网络延迟下，Keep-Alive 也提速了约 {speedup:.1f}x，且省掉了 {short_tcp_conns - keep_tcp_conns} 次握手/挥手！")

    # 公网推演（假设跨省往返延迟 RTT = 30 ms，且每次新建连接需多耗至少 1 个 RTT 做 TCP 握手，HTTPS 还要加 1~2 个 RTT 做 TLS！）
    wan_rtt_ms = 30.0
    wasted_tcp_sec = (count - 1) * wan_rtt_ms / 1000.0
    wasted_https_sec = (count - 1) * (wan_rtt_ms * 2) / 1000.0
    print(
        f"  >>> 真实公网推演（假设 RTT = {wan_rtt_ms:.0f} ms）："
        f"200 次 HTTP 短连接光 TCP 握手就会白白多浪费 {wasted_tcp_sec:.2f} 秒；"
        f"若是 HTTPS 短连接，还会再多浪费 {wasted_https_sec:.2f} 秒（含 TLS 握手）！"
    )


def _toy_xor_stream(data: bytes, session_key: bytes) -> bytes:
    """
    仅供教学演示的极简流密码模拟（绝不可用于真实生产！生产 TLS 1.3 使用 AES-256-GCM 或 ChaCha20-Poly1305）。
    用来直观展示“有相同会话密钥就能加密/解密，窃听者没有密钥看到的只是乱码”。
    """
    keystream = hashlib.sha256(session_key).digest()
    return bytes(b ^ keystream[i % len(keystream)] for i, b in enumerate(data))


def demo_4_https_tls_insight(tls_host: str) -> None:
    section("实验 4（L2 核心原理）：HTTPS / TLS 加密握手本质与真实证书探针")

    # Part A：本机 OpenSSL 与系统根 CA 证书库（100% 离线可观测）
    ctx = ssl.create_default_context()
    stats = ctx.cert_store_stats()
    print(f"  1) 本机 Python 底层加密引擎：{ssl.OPENSSL_VERSION}")
    print(
        f"  2) 本机操作系统内置受信任根 CA 证书库统计：{stats} "
        "（浏览器和 Python 就是靠这份内置“官方公证处名单”验证网站真伪的！）"
    )

    # Part B：直观对比明文 HTTP vs 加密 HTTPS（教学概念模型）
    secret_payload = b"POST /api/login | user=alice&password=SuperSecretPassword123"
    session_key = secrets.token_bytes(32)
    ciphertext = _toy_xor_stream(secret_payload, session_key)
    auth_tag = hmac.new(session_key, ciphertext, hashlib.sha256).hexdigest()[:16]
    decrypted = _toy_xor_stream(ciphertext, session_key)

    print("\n  3) 窃听者视角对比（为什么登录/支付必须用 HTTPS）：")
    print(f"     [明文 HTTP 抓包] 路由器和咖啡馆 Wi-Fi 一眼看穿 -> {secret_payload.decode('utf-8')}")
    print(f"     [HTTPS 密文抓包] 窃听者只能看到乱码与完整性标签 -> {ciphertext.hex()[:48]}... (MAC={auth_tag})")
    print(f"     [服务端用会话密钥解密] 还原结果一致 -> {decrypted == secret_payload}")
    print(
        "     （注：真实 TLS 1.3 握手先用非对称加密/ECDHE 交换临时会话密钥 + CA 证书验明正身，"
        "再用 AES-GCM / ChaCha20-Poly1305 高速加密正文并防篡改。）"
    )

    # Part C：可选真实公网 TLS 握手探针
    if not tls_host:
        print(
            "\n  4) [提示] 如需对真实公网网站实测 TLS 握手并查看其数字证书，可运行：\n"
            "     python .\\demos\\M04\\L01\\http_client_probe.py --tls-host www.baidu.com"
        )
        return

    print(f"\n  4) 正在对真实公网站点 https://{tls_host}:443 发起 TLS 握手探测...")
    try:
        t0 = time.perf_counter()
        with socket.create_connection((tls_host, 443), timeout=5.0) as raw_sock:
            # server_hostname 用于 TLS SNI（允许同一台服务器 IP 托管多个不同域名的 HTTPS 证书）
            with ctx.wrap_socket(raw_sock, server_hostname=tls_host) as tls_sock:
                handshake_ms = (time.perf_counter() - t0) * 1000
                cert = tls_sock.getpeercert()
                cipher = tls_sock.cipher()
                print(f"     - TCP + TLS 握手总耗时：{handshake_ms:.1f} ms")
                print(f"     - 协商成功的 TLS 版本  ：{tls_sock.version()}")
                if cipher:
                    print(f"     - 协商成功的加密套件   ：{cipher[0]}（密钥强度 {cipher[2]} bits）")
                if cert:
                    subject = dict(item[0] for item in cert.get("subject", ()))
                    issuer = dict(item[0] for item in cert.get("issuer", ()))
                    san = [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
                    print(f"     - 证书主体（给谁发的）：{subject.get('commonName', 'N/A')}")
                    print(f"     - 颁发机构（哪家 CA） ：{issuer.get('organizationName', issuer.get('commonName', 'N/A'))}")
                    print(f"     - 证书有效期          ：{cert.get('notBefore')} ~ {cert.get('notAfter')}")
                    print(f"     - 覆盖域名（前 5 个） ：{san[:5]}")
    except (OSError, ssl.SSLError) as exc:
        print(f"     [离线或网络受限提示] 无法完成对 {tls_host}:443 的公网 TLS 握手：{exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L01 网络协议全景探测器")
    parser.add_argument(
        "--external-port",
        type=int,
        default=0,
        help="连接你在另一个终端手动启动的 raw_socket_http.py 端口（如 8080）；默认 0 表示自动启内置本地服务",
    )
    parser.add_argument(
        "--requests",
        type=int,
        default=200,
        help="实验 3 短连接 vs Keep-Alive 压测请求次数（默认 200）",
    )
    parser.add_argument(
        "--tls-host",
        default="",
        help="可选：指定一个公网域名（如 www.baidu.com）实时探测 DNS 与 TLS 证书",
    )
    args = parser.parse_args()

    embedded: EmbeddedMiniHttpServer | None = None
    if args.external_port > 0:
        target_host, target_port = "127.0.0.1", args.external_port
        print(f"[模式] 将连接外部本地服务器 http://{target_host}:{target_port}")
    else:
        embedded = EmbeddedMiniHttpServer()
        embedded.start()
        target_host, target_port = embedded.host, embedded.port
        print(f"[模式] 已自动启动内置本地 HTTP/1.1 演示服务 -> http://{target_host}:{target_port}")

    try:
        demo_1_dns_resolution(args.tls_host)
        demo_2_raw_http_messages(target_host, target_port)
        demo_3_short_vs_keepalive(target_host, target_port, embedded, count=args.requests)
        demo_4_https_tls_insight(args.tls_host)
    finally:
        if embedded is not None:
            embedded.stop()

    print("\n[全部 4 组网络协议实证实验完成]")


if __name__ == "__main__":
    main()

# 文件路径：demos/M04/L01/raw_socket_http.py
"""
M04-L01 核心 L2 Demo 1：不用任何 Web 框架，用 Python 原生 socket 手写极简 HTTP/1.1 服务器

实验目的：
  1. 彻底打破 HTTP 的“黑盒魔法”：亲眼看到浏览器、curl 或 Python 客户端发来的请求，
     本质上只是一段严格按 `\\r\\n`（回车+换行）格式拼接的纯文本字节流！
  2. 直观演示 TCP 字节流边界处理：先读到空行 `\\r\\n\\r\\n` 拿到完整请求头，
     再严格按 `Content-Length`（字节数，而非字符数）读取请求体。
  3. 直观演示 HTTP/1.1 Keep-Alive（长连接复用）：同一个 TCP 连接可以连续处理多条 HTTP 请求，
     只有当客户端声明 `Connection: close` 或空闲超时时才断开 TCP 连接。
  4. 亲手构造常见状态码响应：200 OK、201 Created、302 Found、400 Bad Request、404 Not Found。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  方式 A（默认：启动真实服务器，供浏览器 / curl.exe / 另一个终端访问）：
      python .\\demos\\M04\\L01\\raw_socket_http.py
  方式 B（快速自检模式：自动在随机端口启动并自测 GET/POST/Keep-Alive 后退出）：
      python .\\demos\\M04\\L01\\raw_socket_http.py --self-test
"""

from __future__ import annotations

import argparse
import json
import socket
import threading
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

HEADER_END = b"\r\n\r\n"
MAX_HEADER_BYTES = 64 * 1024  # 限制请求头最大 64 KB，防止恶意超大头部撑爆内存
IDLE_TIMEOUT_SEC = 10.0

STATUS_REASONS: dict[int, str] = {
    200: "OK",
    201: "Created",
    302: "Found",
    400: "Bad Request",
    404: "Not Found",
    405: "Method Not Allowed",
}


@dataclass(slots=True)
class HttpRequest:
    """解析后的结构化 HTTP 请求对象。"""

    method: str
    target: str
    version: str
    headers: dict[str, str]
    body: bytes
    raw_head: bytes


def recv_http_request(conn: socket.socket, buffer: bytearray) -> HttpRequest | None:
    """
    从 TCP 字节流中精确切分出“一条完整”的 HTTP 请求。

    为什么不能只写一次 `conn.recv(4096)` 就完事？
    因为 TCP 是“无边界的字节流”（像水管里的水流），一个请求可能被拆成两段到达（拆包），
    或者 Keep-Alive 管道里两条请求紧挨着一起到达（粘包）！
    我们必须：
      1. 不断读取，直到缓冲区出现 `\\r\\n\\r\\n`（请求头与请求体的分界空行）；
      2. 解析请求头中的 `Content-Length`；
      3. 继续读取直到缓冲区攒够 `Content-Length` 个请求体字节，多余字节留在 buffer 留给下一条请求。
    """
    # 1. 读取直到找到请求头结束标记 \r\n\r\n
    while HEADER_END not in buffer:
        chunk = conn.recv(4096)
        if not chunk:
            return None  # 对端已优雅关闭连接（TCP FIN）
        buffer.extend(chunk)
        if len(buffer) > MAX_HEADER_BYTES:
            raise ValueError("HTTP 请求头超过 64KB 安全上限")

    header_end_idx = buffer.index(HEADER_END)
    raw_head = bytes(buffer[:header_end_idx])
    del buffer[: header_end_idx + len(HEADER_END)]

    # 2. 解析请求行与请求头（HTTP 规范规定头部使用 ASCII/ISO-8859-1）
    lines = raw_head.decode("iso-8859-1").split("\r\n")
    if not lines or not lines[0].strip():
        raise ValueError("空的 HTTP 请求行")

    request_line_parts = lines[0].split(" ")
    if len(request_line_parts) != 3:
        raise ValueError(f"非法的 HTTP 请求行: {lines[0]!r}")
    method, target, version = request_line_parts

    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        # HTTP 头部字段名大小写不敏感（如 Content-Length 与 content-length 等价）
        headers[name.strip().lower()] = value.strip()

    # 3. 根据 Content-Length 精确读取请求体字节数
    content_length = int(headers.get("content-length", "0"))
    if content_length < 0:
        raise ValueError("非法的负数 Content-Length")

    while len(buffer) < content_length:
        chunk = conn.recv(min(4096, content_length - len(buffer)))
        if not chunk:
            raise ValueError("请求体未收完整，客户端提前断开了连接")
        buffer.extend(chunk)

    body = bytes(buffer[:content_length])
    del buffer[:content_length]

    return HttpRequest(
        method=method.upper(),
        target=target,
        version=version,
        headers=headers,
        body=body,
        raw_head=raw_head,
    )


def build_http_response(
    status_code: int,
    body: bytes,
    *,
    content_type: str = "text/plain; charset=utf-8",
    extra_headers: dict[str, str] | None = None,
    keep_alive: bool = True,
) -> bytes:
    """
    严格按 HTTP/1.1 协议格式手拼原始响应字节流：
      状态行 + \\r\\n + 若干响应头 + \\r\\n + 空行(\\r\\n) + 响应体字节
    """
    reason = STATUS_REASONS.get(status_code, "Unknown")
    headers: dict[str, str] = {
        "Content-Type": content_type,
        # 铁律：Content-Length 必须是【字节数 len(body)】，绝不能是【字符数 len(str)】！
        # 中文在 UTF-8 中每个汉字占 3 字节，算错会导致浏览器截断正文或死等超时！
        "Content-Length": str(len(body)),
        "Connection": "keep-alive" if keep_alive else "close",
        "X-Powered-By": "RawPythonSocket/1.1",
    }
    if extra_headers:
        headers.update(extra_headers)

    head_lines = [f"HTTP/1.1 {status_code} {reason}"]
    for key, val in headers.items():
        head_lines.append(f"{key}: {val}")

    raw_head = ("\r\n".join(head_lines) + "\r\n\r\n").encode("iso-8859-1")
    return raw_head + body


def route_request(req: HttpRequest, conn_id: int, req_seq: int, keep_alive: bool) -> bytes:
    """极简路由分发器：演示常见 HTTP 方法与状态码。"""
    parsed = urlsplit(req.target)
    path = parsed.path
    query = {k: v[0] if len(v) == 1 else v for k, v in parse_qs(parsed.query).items()}
    trace_headers = {
        "X-TCP-Conn-Id": str(conn_id),
        "X-Conn-Request-Seq": str(req_seq),
    }

    if req.method == "GET" and path == "/":
        headers_rows = "\n".join(
            f"<li><code>{k}</code>: {v}</li>" for k, v in sorted(req.headers.items())
        )
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>Raw Socket HTTP/1.1 Server</title></head>
<body style="font-family: Segoe UI, sans-serif; max-width: 760px; margin: 40px auto; line-height: 1.6;">
  <h1>🎉 你正在访问一个零框架、纯原生 Socket 手写的 HTTP 服务器！</h1>
  <p>当前 TCP 连接编号：<strong>#{conn_id}</strong> ｜ 本连接第 <strong>{req_seq}</strong> 次请求（Keep-Alive={keep_alive}）</p>
  <p>试试点击其他路由：
    <a href="/api/ping?from=browser">/api/ping (200 JSON)</a> ｜
    <a href="/old-path">/old-path (302 重定向)</a> ｜
    <a href="/not-found-demo">/not-found-demo (404)</a>
  </p>
  <h2>服务器亲眼收到的浏览器请求头：</h2>
  <ul>{headers_rows}</ul>
</body>
</html>"""
        return build_http_response(
            200,
            html.encode("utf-8"),
            content_type="text/html; charset=utf-8",
            extra_headers=trace_headers,
            keep_alive=keep_alive,
        )

    if req.method == "GET" and path == "/api/ping":
        payload = {
            "ok": True,
            "message": "pong from raw socket!",
            "tcp_conn_id": conn_id,
            "req_seq_on_conn": req_seq,
            "query": query,
        }
        return build_http_response(
            200,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            content_type="application/json; charset=utf-8",
            extra_headers=trace_headers,
            keep_alive=keep_alive,
        )

    if req.method == "POST" and path == "/api/echo":
        body_text = req.body.decode("utf-8", errors="replace")
        payload = {
            "status": "created",
            "received_bytes": len(req.body),
            "received_chars": len(body_text),
            "echo_text": body_text,
            "tcp_conn_id": conn_id,
            "req_seq_on_conn": req_seq,
        }
        return build_http_response(
            201,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            content_type="application/json; charset=utf-8",
            extra_headers=trace_headers,
            keep_alive=keep_alive,
        )

    if req.method == "GET" and path == "/old-path":
        return build_http_response(
            302,
            b"Redirecting to /api/ping\n",
            content_type="text/plain; charset=utf-8",
            extra_headers={**trace_headers, "Location": "/api/ping"},
            keep_alive=keep_alive,
        )

    error_payload = {
        "error": "Not Found",
        "method": req.method,
        "path": path,
        "hint": "可用路由：GET /, GET /api/ping, POST /api/echo, GET /old-path",
    }
    return build_http_response(
        404,
        json.dumps(error_payload, ensure_ascii=False).encode("utf-8"),
        content_type="application/json; charset=utf-8",
        extra_headers=trace_headers,
        keep_alive=keep_alive,
    )


def should_keep_alive(req: HttpRequest) -> bool:
    """判断本条请求处理完后是否复用当前 TCP 连接。"""
    conn_header = req.headers.get("connection", "").lower()
    if req.version == "HTTP/1.1":
        # HTTP/1.1 默认开启 Keep-Alive，除非显式声明 Connection: close
        return conn_header != "close"
    # HTTP/1.0 默认短连接，除非显式声明 Connection: keep-alive
    return conn_header == "keep-alive"


def handle_client(
    conn: socket.socket,
    addr: tuple[str, int],
    conn_id: int,
    *,
    verbose: bool = True,
) -> None:
    """处理单条 TCP 连接（支持 Keep-Alive 循环复用）。"""
    conn.settimeout(IDLE_TIMEOUT_SEC)
    buffer = bytearray()
    req_seq = 0

    if verbose:
        print(f"\n[+] TCP 连接 #{conn_id} 已建立（已完成三次握手）<- 客户端 {addr[0]}:{addr[1]}")

    try:
        while True:
            try:
                req = recv_http_request(conn, buffer)
            except TimeoutError:
                if verbose:
                    print(f"[-] TCP 连接 #{conn_id} 空闲超过 {IDLE_TIMEOUT_SEC:.0f}s，服务端主动关闭。")
                break
            except ValueError as exc:
                err_resp = build_http_response(
                    400,
                    f"400 Bad Request: {exc}\n".encode("utf-8"),
                    keep_alive=False,
                )
                conn.sendall(err_resp)
                break

            if req is None:
                if verbose:
                    print(f"[-] TCP 连接 #{conn_id} 已被客户端优雅关闭（四次挥手完成）。")
                break

            req_seq += 1
            keep_alive = should_keep_alive(req)

            if verbose:
                print(f"\n{'-' * 68}")
                print(
                    f"[TCP 连接 #{conn_id} | 第 {req_seq} 次请求] "
                    f"{req.method} {req.target} {req.version} (Keep-Alive={keep_alive})"
                )
                print("  >>> 原始 HTTP 请求报文头（逐行还原）：")
                for line in req.raw_head.decode("iso-8859-1").split("\r\n"):
                    print(f"      {line}")
                if req.body:
                    print(f"  >>> 请求体（{len(req.body)} 字节）：{req.body.decode('utf-8', errors='replace')}")
                print("-" * 68)

            response_bytes = route_request(req, conn_id, req_seq, keep_alive)
            conn.sendall(response_bytes)

            if not keep_alive:
                if verbose:
                    print(f"[-] TCP 连接 #{conn_id} 收到 Connection: close，响应后关闭连接。")
                break
    except ConnectionResetError:
        if verbose:
            print(f"[!] TCP 连接 #{conn_id} 被客户端强制重置（RST）。")
    finally:
        conn.close()


def run_server(host: str, port: int, *, verbose: bool = True) -> None:
    """启动原生 Socket HTTP/1.1 监听循环。"""
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((host, port))
    server_sock.listen(128)
    # Windows 下设置短超时，保证按下 Ctrl+C 时主循环能立刻响应退出！
    server_sock.settimeout(0.5)

    print("=" * 72)
    print(f" 原生 Socket HTTP/1.1 服务器已启动 -> http://{host}:{port}")
    print("=" * 72)
    print(" 试试在浏览器或另一个 PowerShell 终端里访问：")
    print(f"   1. 浏览器打开：http://{host}:{port}/")
    print(f"   2. GET JSON  ：curl.exe -i http://{host}:{port}/api/ping?user=alice")
    print(f'   3. POST 报文 ：curl.exe -i -X POST http://{host}:{port}/api/echo -d "hello=raw_socket"')
    print(f"   4. 302 跳转  ：curl.exe -i http://{host}:{port}/old-path")
    print(" 按 Ctrl+C 停止服务器。\n")

    conn_counter = 0
    try:
        while True:
            try:
                client_conn, client_addr = server_sock.accept()
            except TimeoutError:
                continue
            conn_counter += 1
            worker = threading.Thread(
                target=handle_client,
                args=(client_conn, client_addr, conn_counter),
                kwargs={"verbose": verbose},
                daemon=True,
            )
            worker.start()
    except KeyboardInterrupt:
        print("\n[停止] 收到 Ctrl+C，原生 Socket HTTP 服务器已安全关闭。")
    finally:
        server_sock.close()


def run_self_test() -> None:
    """一键自检模式：本地起一个随机端口临时服务器，用同一根 TCP 管道连续发两条 HTTP 请求。"""
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind(("127.0.0.1", 0))
    server_sock.listen(8)
    _, actual_port = server_sock.getsockname()

    def accept_once() -> None:
        conn, addr = server_sock.accept()
        handle_client(conn, addr, conn_id=1, verbose=True)

    thread = threading.Thread(target=accept_once, daemon=True)
    thread.start()

    print(f"[自检模式] 临时服务器已监听 127.0.0.1:{actual_port}，正在复用同一条 TCP 连接发送 2 次请求...")
    with socket.create_connection(("127.0.0.1", actual_port), timeout=3.0) as client:
        # 第 1 次请求：GET /api/ping（默认 Keep-Alive，不断开连接）
        req1 = (
            f"GET /api/ping?mode=selftest HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{actual_port}\r\n"
            f"User-Agent: RawSocketSelfTest/1.0\r\n"
            f"\r\n"
        ).encode("ascii")
        client.sendall(req1)
        resp1 = client.recv(4096)
        print("\n[客户端收到响应 1]\n" + resp1.decode("utf-8"))

        # 第 2 次请求：复用同一根 TCP 管道发 POST 中文，并在这次声明 Connection: close
        body_bytes = json.dumps({"greeting": "你好，HTTP/1.1！"}, ensure_ascii=False).encode("utf-8")
        req2 = (
            f"POST /api/echo HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{actual_port}\r\n"
            f"Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body_bytes)}\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        ).encode("ascii") + body_bytes
        client.sendall(req2)
        resp2 = client.recv(4096)
        print("\n[客户端收到响应 2]\n" + resp2.decode("utf-8"))

    thread.join(timeout=2.0)
    server_sock.close()
    time.sleep(0.05)
    print("\n[自检完成] 同一条 TCP 连接成功连续处理了 2 次 HTTP 请求并优雅关闭！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L01 原生 Socket 极简 HTTP/1.1 服务器")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1 仅本机可访问）")
    parser.add_argument("--port", type=int, default=8080, help="监听端口（默认 8080）")
    parser.add_argument("--self-test", action="store_true", help="运行一次自动收发自检后退出")
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
    else:
        run_server(args.host, args.port, verbose=True)


if __name__ == "__main__":
    main()

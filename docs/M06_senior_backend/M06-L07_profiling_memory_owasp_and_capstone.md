# M06-L07｜资深后端终极素养：性能剖析、内存排障与 OWASP 安全加固（+ 交付 P3 MS-4 毕业作品 v4.0.0 🎉）

> **所属阶段**：M06 资深后端进阶——高并发、分布式、容器化与可观测性（第 7 / 7 单元｜**`L3 困难` · 38 单元课程大结局 · 旗舰项目 P3 Milestone 4 毕业正式收官！**）  
> **前置依赖**：`M03-L04`（CPython 内存管理与 GC）、`M06-L06`（可观测性三大支柱）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M06/L07/profiling_flamegraph_lab.py`（L3 性能与内存实验室：用 `cProfile` + 零依赖 SVG 火焰图定位 $O(M \times N)$ CPU 热点实现 **161.4× 提速**，并用 `tracemalloc` 快照对比精准锁定泄漏源码行号 `+2426 KiB`！）
> - `demos/M06/L07/owasp_idor_ssrf_lab.py`（L2/L3 OWASP 攻防实验室：复现并修复 IDOR 水平越权偷单 + 拦截 6 类 SSRF 内网/云元数据攻击！）
> - `demos/M06/L07/security_audit_checklist.md`（P3 全项目 **OWASP API Security Top 10（2023）** 逐项安全审计清单）
> - `projects/p3_flash_commerce/`（**正式交付 P3 Milestone 4 完整毕业作品 v4.0.0**：OWASP 安全响应头、严格白名单 CORS、生产弱 JWT 密钥与危险通配符启动熔断器、SSRF 外链防御工具、Nginx 公网屏蔽 `/metrics` 返 `403` 而内网 Prometheus 照常抓取，全套 **44 条测试全绿**！）

---

## 0. 本节学习导航与知识点难度分析

在 `M06-L06` 中，我们用 Jaeger 链路瀑布图实现了“1 秒看出慢在 FastAPI、Redis 还是 PostgreSQL”。但当你发现**既不是 Redis 慢，也不是数据库慢，而是 FastAPI 自己某个接口 CPU 飙到 100% 耗时 500ms**，或者**容器内存每天悄悄涨 200MB、第 5 天凌晨必然 OOM 重启**时，分布式追踪就帮不上忙了——此时你需要深入 Python 进程内部的两把终极手术刀：**CPU 性能剖析（火焰图）** 与 **内存快照追踪（`tracemalloc`）**！

与此同时，能扛住高并发只是及格线，**扛得住黑客攻击**才是资深后端的底线。本节还将对照全球最权威的 **OWASP API Security Top 10（2023）** 完成 P3 全项目安全基线加固，并带你完整复盘 P3 从 MS-1 到 MS-4 的高并发架构演进逻辑与系统设计面试框架，为整套 38 单元旅程画上圆满句号！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **CPU 性能剖析：`cProfile`、`py-spy` 与火焰图（Flame Graph）** | `L3` | ① **盲目靠猜做性能优化**：没测过就拍脑袋改代码，结果改了一天把只占 1% 耗时的函数优化了 10 倍，总耗时几乎纹丝不动；<br>② 搞不懂 `cProfile` 里的 **`tottime`（函数自己代码耗时）** 与 **`cumtime`（含其调用的子函数总耗时）** 区别，也分不清为什么**线下用 `cProfile`、线上活进程必须用 `py-spy`**；<br>③ 看火焰图误以为“越高的塔越慢”——错！火焰图里**看宽不看高：顶部的宽平顶（Plateau）才是真正吃掉 CPU 的热点真凶！** |
| **内存泄漏排查：`tracemalloc` 对比快照** | `L3` | 以为“Python 有自动垃圾回收（GC），怎么可能发生内存泄漏？”——大错特错！只要对象还被**全局列表/字典、闭包、未设上限的缓存或循环引用**挂着，GC 认为“你以后还要用”就永远不敢回收！ |
| **OWASP API Top 10 安全防护（IDOR / SSRF / CORS / 密钥 / 安全头）** | `L2` | ① 写了 JWT 登录验证就以为安全了，却忘了检查“用户 A 把 URL 里的 `/orders/1001` 改成 `/orders/1002` 就能偷看用户 B 订单”（**IDOR 水平越权**）；<br>② 本地联调前端时图省事写了 `allow_origins=["*"]` + `allow_credentials=True`（高危 CORS 误配）；<br>③ 没听说过 **SSRF（服务端请求伪造）**，允许用户提交任意图片/Webhook URL 让后端去拉取，结果黑客填个 `http://169.254.169.254/latest/meta-data/` 直接把云服务器密钥偷走！ |
| **系统设计面试框架与 P3 MS-1 ~ MS-4 架构演进复盘** | `L2` | 面试被问“请介绍一下你做过的高并发秒杀系统”时，一上来就背八股文堆砌名词（Redis/MQ/K8s），说不清**“为什么一步步从单体演进到这套架构，每一步分别解决了什么量化瓶颈”**！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点实验 | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（Windows 11 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **实验 1（L3）：`cProfile` + 火焰图定位 CPU 热点 & `tracemalloc` 抓内存泄漏** | **给公司做“时间审计”与“仓库盘点”**：<br>• 火焰图就像按工时占比画出的横向柱状图——一眼看清 85% 的工时全浪费在“手工翻厚花名册查 SKU（$O(N)$ 线性扫描）”上，换成索引目录（哈希字典 $O(1)$）立刻提速百倍！<br>• 内存快照对比就像周一和周五各拍一张仓库全景照相减——**只增不减的那堆箱子（具体文件 + 具体行号）就是泄漏元凶！** | `demos/M06/L07/profiling_flamegraph_lab.py` | ① CPU 剖析：`cProfile` + 生成 `flamegraph_cpu_hotspots.svg` 一眼锁定 `_slow_match_sku_discount` 占 84% 耗时；改用哈希映射与预编译正则后从 `170.77 ms` 压至 **`1.06 ms`（提速 `161.4×`！）**；<br>② 内存剖析：`tracemalloc` 两次快照相减直接报出 **`profiling_flamegraph_lab.py:136 (+2426 KiB, +600 个对象)`**！ | 性能优化铁律“先度量、再优化”；区分插桩剖析（精准但有开销）与外部采样剖析（`py-spy` 零侵入）；GC 托管语言下的内存泄漏本质是“无意保留的可达强引用”。 |
| **实验 2（L2/L3）：IDOR 水平越权复现修复 + SSRF 内网探测拦截** | **酒店房卡与门卫核验**：<br>• 只刷电梯卡（JWT 认证）不能证明你能进 802 房间，房门必须校验**这张卡是不是 802 的住客（对象级授权 IDOR 防御）**！<br>• 酒店前台帮客人代收包裹（服务端代发请求），绝不能因为客人写了个“去配电房/保险库拿东西（`127.0.0.1` / `169.254.169.254`）”就照做（**SSRF 网段白名单拦截**）！ | `demos/M06/L07/owasp_idor_ssrf_lab.py` | ① 漏洞接口让用户 10 以 `HTTP 200` 偷看到用户 20 的订单手机号与地址 → 加固后秒拒 **`HTTP 403`**（本人与管理员正常放行）；<br>② SSRF 校验器拦截全部 6 类恶意地址（`127.0.0.1`、`169.254.169.254`、`10.0.0.5`、`[::1]`、`file://`、`localhost`），放行合法公网 `https://cdn.example.com/...`！ | 认证（Authentication）≠ 授权（Authorization）；所有用户可控的资源 ID 必做权属校验，所有用户可控的外链必做协议与 IP 网段双重白名单校验。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **掌握性能与内存排障闭环**：能独立使用 `cProfile`、`py-spy` 生成并解读 CPU 火焰图，能用 `tracemalloc` 快照对比定位隐蔽内存泄漏行号。
2. **完成 P3 MS-4 v4.0.0 全项目安全基线加固**：验通 OWASP API Top 10 安全清单、Nginx 公网屏蔽 `/metrics`（`403`）、精确白名单 CORS、安全响应头、生产弱密钥熔断器与全套 **44 条全绿测试**。
3. **能够独立复述 P3 从 MS-1 到 MS-4 的架构演进逻辑**，并运用系统设计面试框架从容应对资深 Python 后端技术面！

---

## 1. CPU 性能剖析与内存泄漏排障：告别“猜谜式调优”（L3）

先扫清 5 个性能工程核心术语：
- **性能剖析（Profiling）**：用工具精确测量程序运行期间每个函数被调用了多少次、分别消耗了多少 CPU 时间或分配了多少内存，从而找到真正瓶颈的过程。
- **插桩剖析（Deterministic Profiling，如标准库 `cProfile`）**：在每一次函数进入和退出时都插入计时钩子，数据 100% 精确，但会给程序带来 **20%~100% 的额外性能开销**——最适合在**本地开发、压测环境或单元测试**里使用。
- **采样剖析（Sampling Profiling，如 Rust 编写的 `py-spy`）**：像医生每隔 10 毫秒给正在奔跑的病人拍一张 X 光片一样，直接从进程外部读取 Python 调用栈，**无需修改一行代码、无需重启线上进程、性能损耗极低（< 2%）**——是线上生产排障的核武器！
- **火焰图（Flame Graph）**：由性能优化大师 Brendan Gregg 发明的可视化调用栈图表：
  - **纵轴（Y 轴）**：函数调用栈深度（下面是父函数，上面是它调用的子函数）；
  - **横轴（X 轴）**：**不是时间先后顺序！而是该函数占总 CPU 采样的宽度比例**——**口诀：看宽不看高，顶部最宽的那块“平顶山”就是吃掉 CPU 的罪魁祸首！**
- **`tottime`（自身耗时）vs `cumtime`（累计耗时）**：在 `cProfile` 报告里，`tottime` 是函数体自己代码花的时间（不含它调用的子函数），`cumtime` 是它自己加上所有子孙函数总共花的时间。通常先按 `cumtime` 找慢的业务大入口，再看 `tottime` 揪出真正干重活的底层函数！

### 1.1 托管语言为什么依然会内存泄漏？`tracemalloc` 快照排障法

Python 虽然有“引用计数 + 分代垃圾回收（`M03-L04`）”，但在真实后端服务里依然频发**逻辑内存泄漏（Memory Leak，不再需要的对象由于意外残留了强引用而无法被 GC 回收，导致内存随运行时间单调上涨直至 OOM）**，常见三大元凶：
1. **无上限的全局列表/字典缓存**（只 `append`/写 Key 从不淘汰，缺少 `maxlen` 或 `LRU` / `TTL`）；
2. **在函数外长期持有大对象引用**（如异步回调闭包捕获了整份 10MB 请求上下文，或注册了事件监听器却忘了注销）；
3. **带 `__del__` 的复杂循环引用或 C 扩展缓冲区未显式关闭**（如忘了用 `with` 关闭连接/文件句柄）。

**标准库 `tracemalloc` 黄金三步定位法**：
1. 预热服务（消除冷启动加载模块的一次性内存干扰）后，调用 `snap1 = tracemalloc.take_snapshot()`；
2. 持续运行 N 轮业务请求后，拍下第二张快照 `snap2 = tracemalloc.take_snapshot()`；
3. 执行 **`snap2.compare_to(snap1, "lineno")`**——把正常分配又释放的短期内存全部抵消，**排在最前面的正增长项就是泄漏源头的精确“文件名 + 行号”！**

### 1.2 L3 性能剖析与内存排障实验室完整源码

**文件路径**：`demos/M06/L07/profiling_flamegraph_lab.py`（零第三方依赖，直接生成可浏览 SVG 火焰图！）

```python
r"""M06-L07 L3 性能剖析与内存泄漏排障实验室：cProfile + SVG 火焰图 + tracemalloc 快照对比。

路径：demos/M06/L07/profiling_flamegraph_lab.py
运行命令（Windows 11 PowerShell，零第三方依赖，直接运行！）：
    cd E:\workspace\pythonExpert\demos\M06\L07
    python .\profiling_flamegraph_lab.py

可选使用 py-spy 对本脚本实时采样生成外部火焰图（需 pip install py-spy）：
    py-spy record -o flamegraph_pyspy.svg -- python .\profiling_flamegraph_lab.py --pyspy-target
"""

from __future__ import annotations

import argparse
import cProfile
import gc
import html
import io
import pstats
import re
import time
import tracemalloc
from pathlib import Path
from typing import Any

# ==============================================================================
# 实验 1：故意埋雷的 CPU 热点函数 vs 优化后版本（cProfile + SVG 火焰图定位）
# ==============================================================================

# 模拟 1500 条热销商品与 1500 条用户订单数据
CATALOG_SKUS = [f"SKU-GPU-{i:05d}" for i in range(1500)]
VIP_WHITELIST = [f"user_{i:05d}@shop.com" for i in range(1200)]


def _slow_validate_email_regex(email: str) -> bool:
    """【CPU 暗雷 #1】每次循环都现场编译正则 + 线性扫描大列表 O(N)！"""
    # 反模式：把 re.compile 写在高频热循环内部，且在 list 上做 O(N) 线性查找
    pattern = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
    if not pattern.match(email):
        return False
    return email in VIP_WHITELIST


def _slow_match_sku_discount(sku: str) -> float:
    """【CPU 暗雷 #2】O(N) 线性搜索 + 冗余字符串拼接校验。"""
    normalized = "".join(ch.upper() for ch in sku.strip())
    for idx, candidate in enumerate(CATALOG_SKUS):
        if candidate == normalized:
            return 0.85 if idx % 2 == 0 else 0.95
    return 1.0


def run_slow_order_pricing_batch(orders: list[tuple[str, str]]) -> float:
    """故意埋雷的慢速批量算价入口（O(M × N) 嵌套扫描 + 重复正则编译）。"""
    total = 0.0
    for email, sku in orders:
        is_vip = _slow_validate_email_regex(email)
        discount = _slow_match_sku_discount(sku)
        total += 100.0 * discount * (0.9 if is_vip else 1.0)
    return total


# --- 优化后版本：预编译正则 + 哈希集合/字典 O(1) 查表 ---
_EMAIL_PATTERN_COMPILED = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
_VIP_SET = set(VIP_WHITELIST)
_SKU_DISCOUNT_MAP = {sku: (0.85 if idx % 2 == 0 else 0.95) for idx, sku in enumerate(CATALOG_SKUS)}


def run_fast_order_pricing_batch(orders: list[tuple[str, str]]) -> float:
    """火焰图定位优化后的高速版本（O(1) 哈希查找 + 预编译正则）。"""
    total = 0.0
    for email, sku in orders:
        is_vip = bool(_EMAIL_PATTERN_COMPILED.match(email)) and (email in _VIP_SET)
        discount = _SKU_DISCOUNT_MAP.get(sku.strip().upper(), 1.0)
        total += 100.0 * discount * (0.9 if is_vip else 1.0)
    return total


def export_simple_flamegraph_svg(stats: pstats.Stats, output_path: Path) -> None:
    """将 cProfile 函数累计耗时数据渲染为可直接用浏览器打开的水平火焰条形图 SVG。

    注：生产中可直接用 `py-spy record -o flamegraph.svg --pid <PID>` 对线上进程零侵入采样；
    此处内置零依赖 SVG 渲染器，确保纯标准库也能立即生成直观的可视化热点火焰图！
    """
    rows: list[tuple[str, float, float, int]] = []
    for (filename, lineno, func_name), (_cc, nc, tt, ct, _callers) in stats.stats.items():
        if Path(filename).name == Path(__file__).name or "re" in filename:
            label = f"{Path(filename).name}:{lineno} {func_name}()"
            rows.append((label, ct * 1000.0, tt * 1000.0, nc))

    rows.sort(key=lambda r: r[1], reverse=True)
    top_rows = rows[:10]
    max_ms = max((r[1] for r in top_rows), default=1.0)

    width = 960
    bar_h = 30
    gap = 8
    height = 90 + len(top_rows) * (bar_h + gap)
    palette = ["#d9480f", "#e8590c", "#f76707", "#fd7e14", "#ff922b", "#ffa94d", "#ffc078"]

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#111827"/>',
        '<text x="20" y="34" fill="#f9fafb" font-family="Segoe UI, sans-serif" font-size="18" font-weight="bold">'
        "M06-L07 CPU Profiling Flame View (Sorted by Cumulative Time - Wider = Hotter!)</text>",
        '<text x="20" y="56" fill="#9ca3af" font-family="Segoe UI, sans-serif" font-size="12">'
        "Tip: Width represents cumulative CPU ms. Look for the widest plateau bar to spot the real bottleneck!</text>",
    ]

    for idx, (label, cum_ms, self_ms, calls) in enumerate(top_rows):
        y = 75 + idx * (bar_h + gap)
        bar_w = max(8.0, (cum_ms / max_ms) * (width - 40))
        color = palette[min(idx, len(palette) - 1)]
        text = html.escape(f"{label}  | cum={cum_ms:.1f}ms  self={self_ms:.1f}ms  calls={calls}")
        svg_lines.append(
            f'<rect x="20" y="{y}" width="{bar_w:.1f}" height="{bar_h}" rx="4" fill="{color}"/>'
        )
        svg_lines.append(
            f'<text x="28" y="{y + 20}" fill="#ffffff" font-family="Consolas, monospace" font-size="12">{text}</text>'
        )

    svg_lines.append("</svg>")
    output_path.write_text("\n".join(svg_lines), encoding="utf-8")


# ==============================================================================
# 实验 2：隐蔽内存泄漏（无上限全局审计缓存）+ tracemalloc 快照精准定位行号
# ==============================================================================

_LEAKY_AUDIT_CACHE: list[dict[str, Any]] = []  # 暗雷：只进不出、无 TTL、无 LRU 上限！


def process_request_with_memory_leak(batch_id: int) -> None:
    """模拟每次请求都把 4KB 独立请求快照塞进全局列表且永不清理的典型内存泄漏。"""
    # 注意：构造每条不同的动态字符串（避免 CPython 编译期常量折叠复用同一对象）
    payload_copy = f"req-{batch_id:06d}-" + ("X" * 4080)
    _LEAKY_AUDIT_CACHE.append({"batch_id": batch_id, "raw_body": payload_copy})


def run_memory_leak_diagnosis() -> None:
    print("\n" + "=" * 76)
    print("[实验 2] 内存泄漏排障：使用 tracemalloc 对比两次内存快照精准定位泄漏行号")
    print("=" * 76)

    _LEAKY_AUDIT_CACHE.clear()
    gc.collect()
    tracemalloc.start(10)

    # 预热 50 次请求后拍下基准快照 1
    for i in range(50):
        process_request_with_memory_leak(i)
    snap_before = tracemalloc.take_snapshot()

    # 模拟线上持续运行新增 600 次请求后拍下快照 2
    for i in range(50, 650):
        process_request_with_memory_leak(i)
    snap_after = tracemalloc.take_snapshot()

    diffs = snap_after.compare_to(snap_before, "lineno")
    current_kb, peak_kb = (v / 1024.0 for v in tracemalloc.get_traced_memory())
    tracemalloc.stop()

    print(f"  -> 当前追踪内存：{current_kb:.1f} KiB | 峰值：{peak_kb:.1f} KiB")
    print("  -> 快照对比 Top 3 内存增长热点（一眼锁定具体文件与行号！）：")
    for rank, stat in enumerate(diffs[:3], start=1):
        print(f"     #{rank} {stat}")

    top_diff_text = str(diffs[0])
    assert Path(__file__).name in top_diff_text, f"未定位到本文件泄漏点：{top_diff_text}"
    assert diffs[0].size_diff > 2_000_000, f"预期增长 > 2MB，实际 {diffs[0].size_diff} bytes"
    _LEAKY_AUDIT_CACHE.clear()
    print("  ✅ [通过] tracemalloc 快照精准锁定全局缓存只增不减的泄漏源码行！（解法：改用 functools.lru_cache / collections.deque(maxlen=N) 或 Redis TTL）")


def run_cpu_profiling_lab() -> None:
    print("=" * 76)
    print("[实验 1] CPU 性能剖析：cProfile + 火焰图定位 O(M×N) 热点并实测优化提速")
    print("=" * 76)

    orders = [(f"user_{i % 1500:05d}@shop.com", f"sku-gpu-{i % 1500:05d}") for i in range(2500)]

    # 1. 对慢版本开启 cProfile 采样剖析
    profiler = cProfile.Profile()
    t0 = time.perf_counter()
    profiler.enable()
    slow_total = run_slow_order_pricing_batch(orders)
    profiler.disable()
    slow_ms = (time.perf_counter() - t0) * 1000.0

    # 2. 打印 Top 6 累计耗时热点（cumtime）
    buf = io.StringIO()
    stats = pstats.Stats(profiler, stream=buf).sort_stats("cumtime")
    stats.print_stats(6)
    print(f"  -> 优化前（慢版本）耗时：{slow_ms:.2f} ms | 订单总额：{slow_total:.2f}")
    print("  -> cProfile 热点函数排行（前 6 项）：")
    for line in buf.getvalue().splitlines()[4:13]:
        if line.strip():
            print(f"     {line}")

    # 3. 导出 SVG 火焰图（文件名符合 .gitignore 中的 flamegraph*.svg，不污染 Git 仓库！）
    svg_path = Path(__file__).resolve().parent / "flamegraph_cpu_hotspots.svg"
    export_simple_flamegraph_svg(stats, svg_path)
    print(f"  -> 已生成可视化 CPU 火焰图：{svg_path}（可直接拖进 Edge/Chrome 浏览器查看！）")

    # 4. 运行优化后版本对比耗时与结果等价性
    t1 = time.perf_counter()
    fast_total = run_fast_order_pricing_batch(orders)
    fast_ms = (time.perf_counter() - t1) * 1000.0
    speedup = slow_ms / max(fast_ms, 0.001)

    assert abs(slow_total - fast_total) < 1e-6, "优化前后计算结果不一致！"
    print(f"  -> 优化后（快版本）耗时：{fast_ms:.2f} ms | 订单总额：{fast_total:.2f}")
    print(f"  ✅ [通过] 性能提速 {speedup:.1f}x（从 {slow_ms:.1f}ms 压至 {fast_ms:.2f}ms，计算结果 100% 等价）！")
    assert speedup > 10.0, f"提速倍数低于预期：{speedup:.1f}x"


def main() -> int:
    parser = argparse.ArgumentParser(description="M06-L07 CPU 火焰图与 tracemalloc 内存泄漏排障实验室")
    parser.add_argument(
        "--pyspy-target",
        action="store_true",
        help="循环运行慢函数约 3 秒，便于用 py-spy record -o flamegraph_pyspy.svg -- python ... 外部采样",
    )
    args = parser.parse_args()

    if args.pyspy_target:
        orders = [(f"user_{i % 1500:05d}@shop.com", f"sku-gpu-{i % 1500:05d}") for i in range(2500)]
        for _ in range(8):
            run_slow_order_pricing_batch(orders)
        return 0

    run_cpu_profiling_lab()
    run_memory_leak_diagnosis()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

### 1.3 运行与实测现象观察（附 `py-spy` 线上采样命令）

```powershell
cd E:\workspace\pythonExpert\demos\M06\L07
python .\profiling_flamegraph_lab.py

# （可选进阶）若你额外安装了 py-spy（pip install py-spy），可体验真正的零侵入采样火焰图：
# py-spy record -o flamegraph_pyspy.svg -- python .\profiling_flamegraph_lab.py --pyspy-target
# 线上排障附着运行中进程：py-spy top --pid <目标进程PID>
```

**预期终端输出（Windows 11 真实实测）**：

```text
============================================================================
[实验 1] CPU 性能剖析：cProfile + 火焰图定位 O(M×N) 热点并实测优化提速
============================================================================
  -> 优化前（慢版本）耗时：170.77 ms | 订单总额：205200.00
  -> cProfile 热点函数排行（前 6 项）：
        ncalls  tottime  percall  cumtime  percall filename:lineno(function)
             1    0.002    0.002    0.171    0.171 E:\workspace\pythonExpert\demos\M06\L07\profiling_flamegraph_lab.py:53(run_slow_order_pricing_batch)
          2500    0.133    0.000    0.144    0.000 E:\workspace\pythonExpert\demos\M06\L07\profiling_flamegraph_lab.py:44(_slow_match_sku_discount)
          2500    0.021    0.000    0.025    0.000 E:\workspace\pythonExpert\demos\M06\L07\profiling_flamegraph_lab.py:35(_slow_validate_email_regex)
          ...
  -> 已生成可视化 CPU 火焰图：E:\workspace\pythonExpert\demos\M06\L07\flamegraph_cpu_hotspots.svg（可直接拖进 Edge/Chrome 浏览器查看！）
  -> 优化后（快版本）耗时：1.06 ms | 订单总额：205200.00
  ✅ [通过] 性能提速 161.4x（从 170.8ms 压至 1.06ms，计算结果 100% 等价）！

============================================================================
[实验 2] 内存泄漏排障：使用 tracemalloc 对比两次内存快照精准定位泄漏行号
============================================================================
  -> 当前追踪内存：2766.6 KiB | 峰值：2767.2 KiB
  -> 快照对比 Top 3 内存增长热点（一眼锁定具体文件与行号！）：
     #1 E:\workspace\pythonExpert\demos\M06\L07\profiling_flamegraph_lab.py:136: size=2628 KiB (+2426 KiB), count=650 (+600), average=4140 B
     #2 E:\workspace\pythonExpert\demos\M06\L07\profiling_flamegraph_lab.py:137: size=122 KiB (+113 KiB), count=1301 (+1200), average=96 B
     #3 E:\workspace\pythonExpert\demos\M06\L07\profiling_flamegraph_lab.py:155: size=12.3 KiB (+12.3 KiB), count=393 (+393), average=32 B
  ✅ [通过] tracemalloc 快照精准锁定全局缓存只增不减的泄漏源码行！
```

---

## 2. OWASP API Top 10 安全实战：IDOR、SSRF、CORS 与安全响应头（L2）

**OWASP（开放 Web 应用程序安全项目，Open Worldwide Application Security Project）** 发布的 **API Security Top 10（2023）** 是全球后端安全审计的最高黄金标尺。先扫清 6 个高频安全术语：

- **IDOR / BOLA（失效的对象级授权 / 水平越权，Broken Object Level Authorization）**：高居 OWASP API 漏洞榜**第 1 名**！指攻击者用自己合法的账号登录，仅仅把请求 URL 或参数里的 `order_id=1001` 改成 `order_id=1002`，就成功读取或修改了同级其他用户的隐私数据！
- **BFLA（失效的功能级授权 / 垂直越权，Broken Function Level Authorization）**：普通买家账号调用本应只有管理员/运营能用的高危接口（如 `POST /api/v1/products` 上架商品或修改库存）——防御靠 `M05-L04` 写的 RBAC 角色守卫 `require_roles(...)`。
- **SSRF（服务端请求伪造，Server-Side Request Forgery）**：当后端提供“输入一个 URL 让服务器去抓取图片 / 发送 **Webhook 回调（事件发生时由服务端主动向外部地址发 HTTP 通知的机制）**”功能时，黑客传入的不是公网图片，而是内网地址（如 `http://127.0.0.1:16393` 攻击 Redis，或 **`http://169.254.169.254/latest/meta-data/`（云元数据服务，Cloud Metadata Service：AWS/阿里云等云服务器给本机内网提供的特殊 IP，存着机器的临时管理员凭证与密钥！）**），借你的服务器当跳板打穿整个内网！
- **CORS（跨源资源共享，Cross-Origin Resource Sharing）**：浏览器的同源安全隔离机制。后端通过 `Access-Control-Allow-Origin` 响应头告诉浏览器“哪些前端域名可以带 Cookie/Token 调我的接口”。**头号致命误配**：在允许携带凭证（`allow_credentials=True`）时把白名单写成 `allow_origins=["*"]` 或盲目反射请求头里的任意 `Origin`，会导致恶意钓鱼网站直接冒充用户盗刷下单！
- **点击劫持（Clickjacking）与 MIME 嗅探（MIME Sniffing）**：
  - 点击劫持：黑客用透明 `<iframe>` 把你的网站套在抽奖页面上诱骗用户点击“确认支付” → 靠响应头 **`X-Frame-Options: DENY`** 彻底禁止被嵌入 `<iframe>`；
  - MIME 嗅探：浏览器自作聪明把用户上传的 `.txt`/`.jpg` 当成 `<script>` 脚本执行引发 **`XSS`（Cross-Site Scripting，跨站脚本攻击：攻击者在受害者浏览器执行恶意 JS 窃取凭证）** → 靠响应头 **`X-Content-Type-Options: nosniff`** 强制严格按 `Content-Type` 解析！

### 2.1 L2/L3 IDOR 与 SSRF 攻防实验室完整源码

**文件路径**：`demos/M06/L07/owasp_idor_ssrf_lab.py`（纯标准库，完整可运行）

```python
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
```

运行攻防实验：

```powershell
cd E:\workspace\pythonExpert\demos\M06\L07
python .\owasp_idor_ssrf_lab.py
```

**预期终端输出**：

```text
============================================================================
[攻防 1] IDOR 水平越权复现与权属校验修复（攻击者=用户 10，目标=用户 20 的订单 1002）
============================================================================
  ❌ 漏洞接口（未校验权属）：HTTP 200 -> 竟然泄露了他人手机号与地址：{'order_id': 1002, 'owner_user_id': 20, ...}
  ✅ 加固接口（本人校验）  ：HTTP 403 -> {'error': 'FORBIDDEN: 无权访问他人订单（IDOR 水平越权已被拦截）'}
  ✅ 访问自己订单 1001     ：HTTP 200 -> owner=10
  ✅ 管理员客服排查 1002   ：HTTP 200 -> 合法放行

============================================================================
[攻防 2] SSRF 服务端请求伪造攻防验证（拦截回环 / 内网 Redis / 云元数据 / file 协议）
============================================================================
  🛡️ 已拦截 [本机内网服务探测      ] http://127.0.0.1:16393/
  🛡️ 已拦截 [AWS/阿里云元数据窃取  ] http://169.254.169.254/latest/meta-data/iam/security-credentials/
  🛡️ 已拦截 [私有内网网段扫描      ] http://10.0.0.5:5432/
  🛡️ 已拦截 [IPv6 回环绕过尝试   ] http://[::1]:8000/metrics
  🛡️ 已拦截 [本地文件读取协议      ] file:///etc/passwd
  🛡️ 已拦截 [本地域名绕过尝试      ] http://localhost:19090/api/v1/targets
  ✅ 合法公网资源放行：https://cdn.example.com/images/rtx5090.png

✅ [全部通过] IDOR 水平越权与 SSRF 内网探测防线验证完成！
```

---

## 3. 正式交付旗舰项目 P3 Milestone 4 毕业完整版（v4.0.0 🎉）

对照完整审计表 `demos/M06/L07/security_audit_checklist.md`，我们为 **`projects/p3_flash_commerce/`** 补齐了最后 6 项 OWASP 生产级安全基线加固，正式发布 **`v4.0.0`**：

1. **生产弱密钥与通配符 CORS 启动熔断（`core/config.py`）**：在 `APP_ENV=production` 时，若 `JWT_SECRET_KEY` 仍含 `"dev-only"` / `"change-me"` 占位词或 `CORS_ALLOW_ORIGINS` 含 `"*"`，启动阶段直接抛 `ValidationError` 拒绝上线！
2. **精确白名单 CORS 中间件（`main.py`）**：仅放行明确配置的前端域名、方法与安全头，并支持通过 `DOCS_ENABLED=false` 在生产一键关闭 `/docs` & `/openapi.json` 暴露面。
3. **OWASP 安全响应头注入（`core/middleware.py`）**：全站统一注入 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: strict-origin-when-cross-origin`（跨域跳转时只传来源域名、不泄露带敏感参数的完整 URL）、`Permissions-Policy`（显式禁用摄像头/定位/麦克风等无关硬件权限），并对 `/api/v1/auth/*` 强制追加 `Cache-Control: no-store` 防 Token 缓存泄密！
4. **Nginx 公网屏蔽 `/metrics`（`deploy/nginx.conf`）**：公网访问 `http://127.0.0.1:18080/metrics` 立刻返回 **`HTTP 403`**，而内网 Prometheus 仍直接抓取 `app-1:8000/metrics` 与 `app-2:8000/metrics`（双 `health=up`）！
5. **SSRF 生产防御模块（`core/security_utils.py`）**：供外链抓取与 Webhook 复用。
6. **OWASP 安全基线自动化测试套件（`tests/test_security_baseline.py`）**：新增 13 条安全基线测试，使 P3 自动化测试总数达到 **44 条全绿**！

**文件路径**：`projects/p3_flash_commerce/src/flash_commerce/core/security_utils.py`

```python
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
```

**文件路径**：`projects/p3_flash_commerce/tests/test_security_baseline.py`

```python
"""P3-flash-commerce MS-4 v4.0.0 OWASP API Top 10 安全基线自动化验证套件。

覆盖项：
  1. API8 安全响应头（nosniff / DENY / Referrer-Policy / Permissions-Policy + 鉴权 no-store）
  2. API8 精确白名单 CORS（放行合法白名单 Origin，拒绝恶意第三方 Origin）
  3. API2 & API8 生产弱 JWT 密钥与危险 CORS '*' 启动熔断器
  4. API7 SSRF 外链网段防御校验器（拦截 127.0.0.1 / 169.254.169.254 / 10.0.0.1 / [::1] / file://）
  5. API9 生产环境支持一键关闭 OpenAPI /docs 暴露面
"""

from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError

from flash_commerce.api.dependencies import get_token_blacklist, get_user_repo
from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.security_utils import UnsafeOutboundUrlError, validate_safe_outbound_url
from flash_commerce.main import create_app
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist
from flash_commerce.repositories.user_repo import InMemoryUserRepository


async def test_owasp_security_headers_and_auth_no_store() -> None:
    app = create_app()
    app.dependency_overrides[get_user_repo] = lambda: InMemoryUserRepository()
    app.dependency_overrides[get_token_blacklist] = lambda: InMemoryTokenBlacklist()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            r_health = await client.get("/healthz")
            assert r_health.status_code == 200
            assert r_health.headers["x-content-type-options"] == "nosniff"
            assert r_health.headers["x-frame-options"] == "DENY"
            assert r_health.headers["referrer-policy"] == "strict-origin-when-cross-origin"
            assert "geolocation=()" in r_health.headers["permissions-policy"]

            # 鉴权路径强制附带 Cache-Control: no-store 防止代理/浏览器缓存敏感 Token
            r_auth = await client.post("/api/v1/auth/login", json={})
            assert r_auth.status_code == 422
            assert r_auth.headers.get("cache-control") == "no-store"
    finally:
        app.dependency_overrides.clear()


async def test_cors_strict_allowlist_blocks_untrusted_origin() -> None:
    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. 白名单内的本地前端域名允许跨域
        r_ok = await client.get("/healthz", headers={"Origin": "http://localhost:3000"})
        assert r_ok.status_code == 200
        assert r_ok.headers.get("access-control-allow-origin") == "http://localhost:3000"

        # 2. 恶意第三方站点绝不回显 access-control-allow-origin！
        r_evil = await client.get("/healthz", headers={"Origin": "https://evil-phishing.example"})
        assert r_evil.status_code == 200
        assert "access-control-allow-origin" not in r_evil.headers


def test_production_startup_rejects_default_jwt_secret_and_wildcard_cors() -> None:
    # 1. 生产环境使用包含 dev-only / change-me 的默认密钥必须直接拒绝启动
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="dev-only-change-me-in-prod-at-least-32-random-bytes-2026",
        )

    # 2. 生产环境禁止配置 CORS 通配符 '*'
    with pytest.raises(ValidationError, match="CORS_ALLOW_ORIGINS"):
        Settings(
            app_env="production",
            jwt_secret_key="prod-strong-random-key-9f8e7d6c5b4a32109876543210abcdef",
            cors_allow_origins=["*"],
        )

    # 3. 强随机密钥 + 精确白名单域名正常通过
    ok_settings = Settings(
        app_env="production",
        jwt_secret_key="prod-strong-random-key-9f8e7d6c5b4a32109876543210abcdef",
        cors_allow_origins=["https://shop.example.com"],
    )
    assert ok_settings.app_env == "production"


@pytest.mark.parametrize(
    "malicious_url",
    [
        "http://127.0.0.1:16393/",
        "http://localhost:5432/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.8:8000/metrics",
        "http://192.168.1.1/admin",
        "http://[::1]:8000/healthz",
        "file:///etc/passwd",
        "https://user:pass@cdn.example.com/a.png",
    ],
)
def test_ssrf_validator_blocks_internal_and_unsafe_urls(malicious_url: str) -> None:
    with pytest.raises(UnsafeOutboundUrlError):
        validate_safe_outbound_url(malicious_url)


def test_ssrf_validator_allows_public_https_url() -> None:
    url = "https://cdn.example.com/products/rtx5090.png"
    assert validate_safe_outbound_url(url) == url


async def test_docs_can_be_disabled_to_reduce_attack_surface(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCS_ENABLED", "false")
    get_settings.cache_clear()
    try:
        app = create_app()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            assert (await client.get("/docs")).status_code == 404
            assert (await client.get("/openapi.json")).status_code == 404
    finally:
        get_settings.cache_clear()
```

### 3.1 P3 MS-4 毕业终极验收命令（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 一键拉起全套生产 + 可观测性 + MQ 9 容器集群（v4.0.0）
docker compose --profile prod --profile obs --profile mq up -d --build --wait

# 2. 验证 OWASP 安全响应头 & Nginx 公网封锁 /metrics (403) 而内网 Prometheus 正常抓取 (up)
$r = Invoke-WebRequest http://127.0.0.1:18080/healthz -UseBasicParsing
"X-Content-Type-Options=$($r.Headers['X-Content-Type-Options']) | X-Frame-Options=$($r.Headers['X-Frame-Options'])"
try { Invoke-WebRequest http://127.0.0.1:18080/metrics -UseBasicParsing } catch { "Public /metrics -> HTTP $($_.Exception.Response.StatusCode.value__)" }

# 3. 校验 Alembic 零漂移 + 运行全套 44 条自动化测试！
alembic check
pytest -v

# 4. 清理全部容器与数据卷
docker compose --profile prod --profile obs --profile mq down -v
```

**预期终端输出（真实本地全链路实测）**：

```text
X-Content-Type-Options=nosniff | X-Frame-Options=DENY
Public /metrics -> HTTP 403
Internal Prometheus Target http://app-1:8000/metrics -> health=up
Internal Prometheus Target http://app-2:8000/metrics -> health=up
No new upgrade operations detected.
...
tests/test_security_baseline.py::test_owasp_security_headers_and_auth_no_store PASSED
tests/test_security_baseline.py::test_cors_strict_allowlist_blocks_untrusted_origin PASSED
tests/test_security_baseline.py::test_production_startup_rejects_default_jwt_secret_and_wildcard_cors PASSED
tests/test_security_baseline.py::test_ssrf_validator_blocks_internal_and_unsafe_urls[...] PASSED
tests/test_security_baseline.py::test_docs_can_be_disabled_to_reduce_attack_surface PASSED
============================= 44 passed in 11.04s =============================
```

---

## 4. 资深后端系统设计面试框架与 P3（MS-1 → MS-4）架构演进复盘（L2）

学完 38 单元，你手上已经握着一个**经得起任何大厂后端架构面试深挖的旗舰作品 `P3-flash-commerce`**。面试中被问“设计一个高并发秒杀系统”或“复盘你做过的核心后端架构”时，切忌一上来就堆砌组件名词，请严格按资深工程师的 **系统设计四步框架（4S Framework）** 展开：

1. **Scope & SLA（明确边界与量化指标）**：
   - 功能范围（商品查询、秒杀抢购、订单状态机、15 分钟超时关单）；
   - 非功能约束（**零超卖强一致性**、一人一单、重复点击幂等、峰值 5k QPS、P99 < 250ms）。
2. **Simple Baseline（先给出最简单体基线 MS-1 并指出瓶颈）**：
   - 展示清晰的分层单体（FastAPI + PG 16 + Alembic + JWT/RBAC + 游标分页 + FSM 状态机），然后**主动指出它在秒杀高并发下的 3 大死穴**：热点读打穿 DB、行锁并发写拖垮连接池、恶意重试与超时僵尸订单锁死库存！
3. **Scale & Evolve（按瓶颈逐层演进 MS-2 → MS-3 → MS-4）**：

```mermaid
flowchart LR
    MS1["MS-1 规范单体 v1.0\nFastAPI + PG + Alembic\nJWT/RBAC + FSM + Savepoint测试\n(瓶颈：高并发读/写直击 DB)"] --> MS2["MS-2 高并发防超卖 v2.0\nRedis 防穿透/击穿/雪崩\nLua 原子预扣零超卖 + 幂等键\n令牌桶限流 429 + Locust压测"]
    MS2 --> MS3["MS-3 异步削峰 v3.0\nTransactional Outbox 发件箱\nSKIP LOCKED 断网自愈\nCelery 5 + RabbitMQ DLX\n15分钟超时自动关单回补双库存"]
    MS3 --> MS4["MS-4 生产毕业版 v4.0\n多阶段非root Dockerfile + CI\nNginx 双副本负载均衡/Gzip\nPrometheus + Grafana + Jaeger\nOWASP API Top 10 安全基线"]
```

4. **Spot Weaknesses & Trade-offs（主动说出当前架构的取舍与下一代演进方向）**：
   - 诚实指出“当前单实例 Redis 的局限（可用 **Redis Cluster / Sentinel，集群分片与哨兵主从自动故障切换** 提升高可用）”、“PG 单库写瓶颈（可引入读写分离 + 按 `user_id` 分库分表或 **PgBouncer，PostgreSQL 专用轻量级连接池代理**）”、“100% 全量 Trace 采样在 10 亿流量下需升级为 OTel Collector 尾部采样”——**能清晰讲出工程取舍（Trade-off）的候选人，才真正达到资深后端水平！**

---

## 5. Windows 11 性能剖析与安全加固踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在生产线上直接给 FastAPI 开 `cProfile` 监控所有请求，结果全站响应时间瞬间翻倍！ | `cProfile` 是**插桩式剖析**，每次函数调用都执行 C 钩子，开销高达 20%~100%！ | `cProfile` 仅用于本地/压测环境；**线上活进程剖析必须用外部采样器 `py-spy`**（对业务开销 < 2%），或用低频采样分析器！ |
| **坑 2** | 写内存泄漏复现 Demo 时写 `"X" * 4096`，结果 `tracemalloc` 发现只涨了几 KB 没涨 2MB！ | CPython 字节码编译器会对纯常量表达式 `"X" * 4096` 做**编译期常量折叠**，所有循环全指向同一块只读字符串内存！ | 模拟真实请求载荷时应构造动态不重复对象（如 `f"req-{id}-" + ("X" * 4080)` 或 `bytearray(4096)`）！ |
| **坑 3** | 配置了 `allow_origins=["*"]` + `allow_credentials=True`，浏览器直接报红字 `CORS policy: The value of the 'Access-Control-Allow-Origin' header must not be the wildcard '*'`！ | 浏览器安全规范明确禁止通配符 `*` 与携带 Cookie/认证头同时开启，这是高危安全反模式！ | 必须显式配置前端精确白名单列表（如 `["https://shop.example.com"]`），P3 `config.py` 已内置生产启动熔断防呆！ |
| **坑 4** | 在 GitHub Actions CI 或本地启动 `APP_ENV=production` 容器时报错 `生产环境禁止使用开发默认 JWT_SECRET_KEY`！ | 我们新增的 OWASP API2 安全熔断器成功挡住了把默认占位密钥带进生产的重大事故！ | 使用 `python -c "import secrets; print(secrets.token_urlsafe(48))"` 生成 48 字节强随机密钥并通过环境变量注入！ |
| **坑 5** | 跑完 `profiling_flamegraph_lab.py` 生成了 `flamegraph_cpu_hotspots.svg`，担心 `git add` 把临时图表误提交进仓库！ | 早在 `M01-L03` 我们就在根目录 `.gitignore` 第 48 行预设了 `flamegraph*.svg` 与 `*.prof` 忽略规则！ | 遵循命名约定 `flamegraph*.svg` / `*.prof` 即可自动屏蔽，绝不污染 Git 提交历史！ |
| **坑 6** | 在 Windows 11 上直接运行 `py-spy record --pid ...` 提示权限不足 `Access is denied`！ | `py-spy` 需要跨进程读取目标进程内存（Windows `ReadProcessMemory` API）！ | 在 Windows 11 上以**管理员身份运行 PowerShell**，或使用子进程启动模式 `py-spy record -o flamegraph.svg -- python ...`，在 Linux 容器内则需给调试容器加 **`SYS_PTRACE`（Linux 允许跨进程内存追踪调试的容器内核权限）**！ |

---

## 6. 分层练习、参考答案与课程总毕业验收清单（DoD）

### 6.1 基础巩固题（3 题）

**题 1（读懂火焰图与 `cProfile`）**：  
在 `cProfile` 输出中，函数 `A()` 的 `cumtime = 500 ms`、`tottime = 2 ms`；它内部调用的 `B()` 的 `cumtime = 490 ms`、`tottime = 485 ms`。请问：
1. 谁才是真正吃掉 CPU 的热点函数？
2. 在 SVG 火焰图里，应该优先看“最高的尖塔”还是“顶部最宽的平顶”？

**题 2（OWASP API1 vs API5 精准区分）**：  
下面两个真实漏洞分别属于 **IDOR 水平越权（API1: BOLA）** 还是 **功能级垂直越权（API5: BFLA）**？在 P3 中分别是用哪一层代码防住的？
- 漏洞甲：普通买家账号调用 `POST /api/v1/products` 成功上架了一件 0.01 元的假商品；
- 漏洞乙：普通买家 A 调用 `POST /api/v1/orders/999/cancel` 成功取消了买家 B 正在等待支付的秒杀订单！

**题 3（为什么 SSRF 防御不能只做简单的字符串判断 `if "127.0.0.1" in url`？）**：  
请举出至少 **3 种**能轻松绕过 `"127.0.0.1" in url` 黑名单的真实黑客攻击载荷！

---

### 6.2 进阶实战与毕业答辩题（2 题）

**题 4（动手排查内存泄漏并修复！）**：  
回到 `demos/M06/L07/profiling_flamegraph_lab.py` 的实验 2，将 `_LEAKY_AUDIT_CACHE: list[dict[str, Any]] = []` 改造成固定容量上限的环形缓冲区 **`collections.deque(maxlen=100)`**，重新用 `tracemalloc` 对比预热 100 次后与再跑 600 次后的内存快照——验证 `size_diff` 从 `+2426 KiB` 瞬间跌至接近 **`0 KiB`**！

**题 5（模拟大厂资深 Python 后端终面：3 分钟架构白板题）**：  
面试官提问：“请你结合 `P3-flash-commerce`，讲清楚如果大促瞬间涌入 5,000 QPS 抢购 100 台限量显卡，一次秒杀请求从浏览器发出到最终 15 分钟未支付自动释放库存，依次经过了哪些核心防线？每一道防线如果去掉会发生什么线上事故？”（请尝试不看答案先口述一遍，再展开核对！）

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **真正吃掉 CPU 的热点是 `B()`！** `A()` 自身只花了 `2 ms`（只是调度入口），`490 ms` 全花在它调用的 `B()` 里，且 `B()` 自身代码直接消耗了 `485 ms`。
2. 在火焰图里永远**看宽不看高**——纵轴只是调用嵌套深度，横轴宽度才是 CPU 占比；顶部最宽的平顶（Plateau）才是正在疯狂空转 CPU 的热点代码！

#### 题 2 参考答案
- **漏洞甲**属于 **API5: BFLA（垂直/功能级越权）** —— 在 P3 中由路由层依赖项 **`Depends(require_roles(UserRole.OPERATOR, UserRole.ADMIN))`** 拦截，直接返回 `403`；
- **漏洞乙**属于 **API1: BOLA / IDOR（水平/对象级越权）** —— 买家 A 本身有权调 `/cancel` 接口，但无权操作别人的订单对象！在 P3 中由业务层 `OrderService.cancel_order` 校验 **`order.user_id == actor_user_id or actor_role == "admin"`** 拦截返回 `403`！

#### 题 3 参考答案
以下全部可以 100% 绕过 `"127.0.0.1" in url`：
1. **IPv6 回环**：`http://[::1]:8000/metrics`；
2. **云厂商元数据链接本地 IP**：`http://169.254.169.254/latest/meta-data/`；
3. **本地域名 / 私有内网 IP / 整数 IP 编码**：`http://localhost:16393`、`http://10.0.0.5:5432`、`http://2130706433/`（`127.0.0.1` 的十进制整数形式，`ipaddress` 与系统解析器会自动归一化识别！）。因此必须先 `urlparse` + `ipaddress` 语义解析网段，并对域名做 DNS 解析后逐一核验真实 IP！

#### 题 4 参考答案
```python
from collections import deque

_BOUNDED_AUDIT_CACHE: deque[dict[str, Any]] = deque(maxlen=100)
# 当预热满 100 条后，再持续写入 600 条时旧元素自动从左侧淘汰并被引用计数实时回收，
# tracemalloc 两次快照 size_diff 趋近于 0 KiB，彻底根治内存泄漏！
```

#### 题 5 参考答案（资深后端标准面试答辩结构）
按请求生命周期依次经过 **7 道防线**：
1. **Nginx 反向代理网关**：隐藏内网拓扑、限制大包 `1m`、Gzip 压缩、双副本负载均衡与单点宕机无感切换（去掉 → 单点故障全站宕机、内网直曝）；
2. **Redis + Lua 分布式令牌桶限流（`429` + `Retry-After`）**：入口削峰防刷，拦下恶意高频脚本（去掉 → 瞬间突发流量冲垮应用 Worker）；
3. **`Idempotency-Key` 幂等校验**：防买家弱网连点或前端重试造成重复下单（去掉 → 同用户扣两份库存建两笔单）；
4. **Redis Lua 原子预扣库存 + `buyers` Set 一人一单**：把 5,000 QPS 写冲突挡在内存单线程原子脚本里，只放行真正抢到库存的 100 人（去掉 → 5,000 请求全涌进 PG 争抢同一行锁瞬间拖垮数据库或超卖）；
5. **PostgreSQL 同事务写 `orders` + `outbox_events`（Transactional Outbox）**：保证订单落盘与超时关单事件 100% 原子一致，且绝不在 DB 事务内调外部 MQ（去掉 → MQ 闪断丢消息或长事务打爆连接池）；
6. **Celery + `FOR UPDATE SKIP LOCKED` Outbox Relay → RabbitMQ DLX 15 分钟延迟队列**：可靠投递延迟事件，到期未支付自动触发幂等关单（`WHERE status='pending'`）并双回补 PG/Redis 库存、保留 `buyers` 防黄牛（去掉 → 恶意占单锁死库存）；
7. **全链路可观测性 + OWASP 安全基线**：Prometheus/Grafana 盯紧 P99 与错误率、Jaeger 1 秒定位慢查询 Span、IDOR/RBAC/安全头/白名单 CORS 守住安全底线！

</details>

---

### 6.4 课程终极毕业验收清单（P3 Milestone 4 DoD · 38 / 38 圆满收官！）

对照 `MASTER_PLAN.md` 的 `M06-L07` 与 **P3 Milestone 4 完整毕业作品**验收标准，全部打勾即宣告你正式完成**从 0 基础到资深 Python 后端工程师**的全部 38 单元体系化修炼！

- [ ] 跑通 `python .\demos\M06\L07\profiling_flamegraph_lab.py`，打开生成的 `flamegraph_cpu_hotspots.svg` 火焰图，验证 CPU 提速 **160×+** 及 `tracemalloc` 精准锁定泄漏行号。
- [ ] 跑通 `python .\demos\M06\L07\owasp_idor_ssrf_lab.py`，并逐条核对 [security_audit_checklist.md](../../demos/M06/L07/security_audit_checklist.md) 中的 OWASP API Top 10（2023）全部 10 项防线。
- [ ] 在 `projects/p3_flash_commerce/` 启动全栈 `docker compose --profile prod --profile obs --profile mq up -d --build --wait`，验通安全响应头、公网 `/metrics -> 403`、内网 Prometheus 双 `up`、Grafana 实时看板、Jaeger 链路瀑布图以及全套 **44 条全绿自动化测试**。
- [ ] 能够合上文档，在白板上画出并流畅复述 `P3-flash-commerce` 从 **MS-1 → MS-2 → MS-3 → MS-4** 的高并发、高可用、可观测与安全演进全景图！

> **🎓 毕业寄语**：  
> 从 `M01-L01` 第一次打开 Windows PowerShell 打破“黑框恐惧”，到亲手打磨出 `P1` 多进程日志引擎、`P2` 高性能异步短链服务，再到今天完整交付生产级的 `P3-flash-commerce v4.0.0` 高并发秒杀与订单系统——你走过的每一步都经得起真实代码与线上指标的检验。愿你永远保持这份“不满足于调包、敢钻到底层、用数据说话”的工程师底色，在真实生产世界里构建出更强大、更优雅的后端系统！

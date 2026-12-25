# M03-L03｜上下文管理器与资源生命周期安全

> **所属阶段**：M03 Python 进阶特性与运行时底层原理（第 3 / 6 单元）  
> **前置依赖**：`M02-L06`（`try/except/finally` 与文件 I/O）、`M03-L01`（`yield` 生成器）、`M03-L02`（装饰器基础）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M03/L03/ctx_protocol_and_contextlib.py`（L2 Demo 1：`__enter__`/`__exit__` 协议拆解、`True` vs `False` 异常传播对比、`@contextmanager` 漏写 `try...finally` 暗坑、`suppress` 与 `ExitStack`）
> - `demos/M03/L03/connection_pool_ctx.py`（L2 核心 Demo 2：3 槽位微型数据库连接池泄漏事故复现 vs 类协议自动归还 vs `@contextmanager` 自动事务提交/回滚）

---

## 0. 本节学习导航与知识点难度分析

早在 `M02-L06` 读写文件时，你就已经熟练写过 `with open("data.txt", encoding="utf-8") as f:`。当时我们只告诉你要用 `with` 来自动关闭文件，但并没有揭开它背后的魔法。

在真实的高并发后端系统中，**文件**只是众多受限系统资源中最普通的一种——更昂贵、更容易把线上服务打瘫的资源还有：
- **数据库连接池（Connection Pool，提前建好并复用的一组有限数据库连接，通常只有 10~50 个槽位）**
- **文件句柄（File Handle，操作系统分配给程序用来读写已打开文件的“通行证编号”，单进程同时可打开的上限有限）**
- **线程锁 / 分布式锁（Lock）**
- **网络套接字（Socket，操作系统用于收发网络数据的底层通信端点）与 HTTP 客户端会话（Session）**
- **临时文件、内存映射与测试环境打桩（Mock，在测试中临时替换真实依赖）**

所有这些有限资源都遵循同一条铁律——**资源生命周期（Resource Lifecycle：申请 Acquire → 使用 Use → 归还/释放 Release）**。一旦代码在“使用”阶段中途抛异常、提前 `return` 或开发者粗心漏写了 `release()`，就会发生**资源泄漏（Resource Leak，已占用的稀缺资源永远无法归还给系统）**。在生产环境中，只要漏掉 30 个数据库连接，整个网站就会瞬间假死、全部接口报 504 网关超时！

Python 为此提供了优雅到极致的语言级安全护栏——**上下文管理器（Context Manager，通过 `with` 语句把“进入前的资源准备”和“离开后的必执行清理”强行绑定成一个不可分割的整体，哪怕中途报错也能 100% 兜底释放资源）**。学完本节，你不仅能看透 `with` 的底层协议，还能把 `M03-L01` 的 `yield` 与 `M03-L02` 的装饰器融会贯通，亲手写出工业级连接池租约与数据库事务管理器！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **L2 难点 1：`with` 语句协议（`__enter__` / `__exit__`）与异常传播** | `L2` | ① 误以为 `with obj as x:` 里的 `x` 一定就是 `obj` 本身（错！`x` 绑定的是 **`obj.__enter__()` 的返回值**）；② 看到 `__exit__(self, exc_type, exc_val, exc_tb)` 三个神秘参数直接发懵，不知道没报错时它们全是 `None`；③ 最容易搞反 **`__exit__` 返回 `True` vs `False`** 的含义——以为返回 `True` 代表“正常”，其实返回 `True` 代表**“吞掉异常不再向外抛出”**！ |
| **L2 难点 2：`@contextlib.contextmanager` 生成器简写** | `L2` | ① 刚学完 `yield`，突然看到一个只 `yield` 一次的函数居然能用在 `with` 语句里，脑子转不过弯；② **90% 开发者都踩过的头号大坑**：在 `@contextmanager` 里忘了用 `try ... finally:` 包住 `yield`，结果正常跑没问题，一旦 `with` 块里抛异常，`yield` 后面的清理代码**一行都不会执行**，直接造成资源泄漏！ |
| **L2 难点 3：异常发生时保证连接/锁/文件必释放 + 动态多资源管理** | `L2` | ① 习惯手动写 `conn = pool.acquire(); ...; pool.release(conn)`，觉得“我记得写 `release` 就行”，没意识到中途任何一行抛异常或提前 `return` 都会跳过 `release`；② 运行期才知道要同时打开 N 个文件（例如传进来一个含 5 个路径的列表），不知道怎么写动态数量的 `with`（答案：`contextlib.ExitStack`）。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（L2）：`with` 协议、`__exit__` 返回值与 `@contextmanager` 暗坑** | **酒店房卡与自动退房系统**：刷卡进门（`__enter__`）拿到房卡（`as token`）；哪怕你在房间里不小心打碎了杯子（抛出异常），出门退房流程（`__exit__`）依然一定会执行。至于酒店是“登记上报赔款（返回 `False` 传播异常）”还是“自认倒霉免单放行（返回 `True` 抑制异常）”，全看 `__exit__` 返回值！ | `demos/M03/L03/ctx_protocol_and_contextlib.py` | 对比 `suppress_errors=False`（外层捕获 `ValueError`）与 `True`（外层无异常继续运行）；复现 `@contextmanager` 漏写 `try...finally` 导致 `RELEASE` 消失；演示 `suppress` 与 `ExitStack` 自动关闭动态 3 个文件句柄。 | `with` 本质是编译器保障的 `try...finally` 协议封装；`@contextmanager` 通过 `gen.throw()` 把 `with` 块异常重新抛进 `yield` 处。 |
| **Demo 2（核心 L2）：连接池泄漏事故复现与自动兜底** | **只有 3 把钥匙的健身房储物柜**：如果不走自动还钥匙闸机（不用 `with`），前 3 个客人中途突发急事直接翻窗走了（抛异常跳过 `release`），第 4 个正常客人到前台只能干瞪眼（`PoolExhaustedError` 耗尽瘫痪）！装上自动回收闸机后，不管谁怎么离开，钥匙 100% 归位！ | `demos/M03/L03/connection_pool_ctx.py` | 实验 1 仅 3 次 SQL 报错就把 3 槽位连接池彻底打穿，第 4 个合法查询直接瘫痪；实验 2 改用类协议 `pool.connection()` 后连续 4 次报错依然 `3/3` 满血健康；实验 3 用 `@contextmanager` 实现无异常自动 `COMMIT`、报错自动 `ROLLBACK` 并 100% 归还连接。 | 用上下文管理器锁死有限资源生命周期；将“资源借还”与“事务边界”统一收口，为 `M04-L04` 数据库事务与 `M05` FastAPI `yield` 依赖打牢根基。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **双剑合璧写上下文管理器**：能熟练使用**类协议（`__enter__` / `__exit__`）**和 **`@contextlib.contextmanager`（`try ... yield ... finally`）**两种方式编写零泄漏的上下文管理器。
2. **精准掌控异常传播**：能清晰说出 `__exit__` 的 3 个异常参数含义，以及返回 `True` 与 `False`（或 `None`）对异常传播的截然不同影响。
3. **会用标准库 `contextlib` 利器**：知道何时使用 `contextlib.suppress` 和 `contextlib.ExitStack` 写出地道、简洁的工业级代码。

---

## 1. 环境准备：进入工作区并激活环境

打开 Windows 11 PowerShell，进入工作区根目录并激活 `pyexpert` 环境：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
python --version
```

**预期终端输出**：

```text
(pyexpert) PS E:\workspace\pythonExpert> python --version
Python 3.12.x
```

---

## 2. 拆解 `with` 语句底层协议与 `@contextmanager` 暗坑（L2）

### 2.1 `with` 语句底层到底干了什么？

只要一个类实现了**上下文管理协议（Context Management Protocol）**规定的两个魔术方法，它就可以放进 `with` 语句里使用：
1. **`__enter__(self)`**：进入 `with` 代码块之前自动调用。它的**返回值**会被赋值给 `as` 后面的变量（如果没写 `as`，返回值直接忽略）。
2. **`__exit__(self, exc_type, exc_val, exc_tb)`**：离开 `with` 代码块时**100% 保证调用**（无论是正常跑完、遇到 `return`/`break`，还是中途抛出异常！）。它接收的 3 个参数合称**异常三元组**：
   - 如果 `with` 块平安无事结束，这 3 个参数全部是 `None`；
   - 如果 `with` 块内抛出了异常，它们分别是：**异常类型**（如 `ValueError`）、**异常实例对象**（如 `ValueError('余额不足')`）、**异常追踪栈对象（`TracebackType`，记录报错行号与调用链）**。

```mermaid
flowchart TD
    Start["进入 with manager as target:"] --> Enter["1. 调用 manager.__enter__()\n返回值绑定给 target"]
    Enter --> Body["2. 执行 with 代码块内的业务逻辑"]
    Body -->|"正常结束 / return"| ExitOK["3a. 调用 manager.__exit__(None, None, None)\n执行清理工作"]
    ExitOK --> Done["继续执行 with 后面的代码"]
    Body -->|"中途抛出异常 E"| ExitErr["3b. 调用 manager.__exit__(type(E), E, tb)\n先执行清理工作，再看返回值"]
    ExitErr --> Check{"__exit__ 返回值为真 (True) 吗？"}
    Check -->|"False / None（默认推荐）"| ReRaise["将异常 E 原样继续向外抛出！"]
    Check -->|"True（异常抑制，慎用）"| Suppress["吞掉异常 E，假装无事发生，继续执行后续代码"]
```

> **红线警告**：在 99% 的业务和基础架构代码里，`__exit__` 都必须返回 **`False`**（或不写 `return`，默认返回 `None` 等价于假值），确保清理完资源后把异常如实暴露给上层！只有在极少数明确需要忽略特定非致命异常的场景（例如下面要讲的 `contextlib.suppress`），才允许返回 `True`。

### 2.2 用 `@contextlib.contextmanager` 5 行写出上下文管理器（及头号大坑！）

每次都写一个带 `__init__`、`__enter__`、`__exit__` 的类有时显得偏重。Python 标准库 `contextlib` 提供了装饰器 **`@contextmanager`**，把 `M03-L01` 的 `yield` 生成器直接变成上下文管理器：
- `yield` **之前**的代码 = `__enter__`（`yield` 出来的值就是 `as target` 拿到的值）；
- `yield` **之后**的代码 = `__exit__`。

**但是！这里藏着 Python 界最致命的一个新手暗坑**：你可以把 `yield` 想象成**“把整个 `with` 缩进代码块原地塞进 `yield` 这一行位置去执行”**（底层原理是 `@contextmanager` 会调用生成器的 `throw()` 方法，把 `with` 块里的异常从 `yield` 这一行原地炸出来）。因此，如果你没有把 `yield` 包在 `try ... finally:` 里，异常会直接冲出函数，**`yield` 下面的资源释放代码一行都不会执行！**

### 2.3 标准库 `contextlib` 两大实用工具

1. **`contextlib.suppress(*exceptions)`**：当你**明确知道并希望安全忽略**某个预期异常（比如“删一个可能本来就不存在的临时文件 `FileNotFoundError`”）时，用 `with suppress(FileNotFoundError): path.unlink()` 替代丑陋的 `try ... except: pass`，意图一目了然！
2. **`contextlib.ExitStack`（上下文清理栈）**：当你在写代码时**不知道运行期要同时打开多少个文件或连接**（例如用户传进一个包含任意数量路径的 `list[Path]`），没法硬编码写 5 层嵌套 `with`，只需把每个资源用 `stack.enter_context(...)` 动态压入 `ExitStack`。离开 `with ExitStack() as stack:` 时，它会严格按照**后进先出（LIFO，Last In First Out，最后打开的资源最先关闭，就像叠盘子一样从顶上往回撤）**的顺序 100% 自动关闭所有资源！

### 2.4 Demo 1 实战：协议拆解、异常传播、暗坑复现与 `ExitStack`

完整阅读 `demos/M03/L03/ctx_protocol_and_contextlib.py`：

```python
# 文件路径：demos/M03/L03/ctx_protocol_and_contextlib.py
"""
M03-L03 Demo 1：with 协议底层拆解、__exit__ 返回值机制、@contextmanager 必踩暗坑与 ExitStack

演示内容：
  1. 完整拆解 __enter__ / __exit__(exc_type, exc_val, exc_tb) 的触发时机与参数含义；
  2. 对比 __exit__ 返回 False（默认，原样传播异常）vs 返回 True（抑制/吞掉异常）；
  3. 复现 @contextlib.contextmanager 头号大坑：忘记用 try...finally 包裹 yield 导致异常时漏清理！
  4. 标准库神器：contextlib.suppress（显式安全忽略特定异常）与 contextlib.ExitStack（动态多资源管理）。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L03\\ctx_protocol_and_contextlib.py
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from types import TracebackType


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. 类实现上下文管理器：透视 __enter__ / __exit__ 与 True/False 异常传播
# ==============================================================================
class AuditGuard:
    """
    演示标准上下文管理器协议。
    - suppress_errors=False（默认，强烈推荐）：发生异常时先清理，再让异常正常向外抛出；
    - suppress_errors=True（仅特殊场景慎用）：__exit__ 返回 True，直接吞掉异常不再外抛！
    """

    def __init__(self, task_name: str, *, suppress_errors: bool = False) -> None:
        self.task_name = task_name
        self.suppress_errors = suppress_errors
        self.exited = False

    def __enter__(self) -> str:
        print(f"  [__enter__] 进入任务上下文: {self.task_name}")
        # __enter__ 的返回值会被绑定到 `with ... as target:` 的 target 变量上
        return f"TOKEN<{self.task_name}>"

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool:
        self.exited = True
        if exc_type is None:
            print(f"  [__exit__]  任务 {self.task_name} 正常完成，无异常。")
            return False

        print(
            f"  [__exit__]  捕获到异常信息: type={exc_type.__name__}, "
            f"msg={exc_val!r}, has_tb={exc_tb is not None}"
        )
        if self.suppress_errors:
            print("  [__exit__]  返回 True -> 主动抑制（吞掉）该异常，with 之外代码继续正常执行！")
            return True

        print("  [__exit__]  返回 False -> 执行完清理后，将异常原样继续向外抛出！")
        return False


def demo_protocol_and_exit_return() -> None:
    section("1. __enter__ / __exit__ 协议与返回值 True vs False 对比")

    # (a) 正常执行，无异常
    with AuditGuard("正常对账") as token:
        print(f"  [with体内]  拿到 __enter__ 返回值: {token}")

    # (b) 发生异常且 __exit__ 返回 False（默认安全行为）
    print("\n--- 实验 B：with 块报错，__exit__ 返回 False ---")
    guard_propagate = AuditGuard("扣款记账", suppress_errors=False)
    try:
        with guard_propagate:
            raise ValueError("余额不足")
    except ValueError as err:
        print(f"  [with外部]  成功接收到原样传播出来的异常: {err}")
        assert guard_propagate.exited is True

    # (c) 发生异常且 __exit__ 返回 True（异常被抑制/吞掉）
    print("\n--- 实验 C：with 块报错，__exit__ 返回 True ---")
    guard_suppress = AuditGuard("非核心埋点", suppress_errors=True)
    with guard_suppress:
        raise RuntimeError("埋点服务器离线")
    print("  [with外部]  没有崩溃！程序继续平稳往下运行（异常已被 __exit__ 返回 True 抑制）。")
    assert guard_suppress.exited is True


# ==============================================================================
# 2. @contextlib.contextmanager 简写与“忘记 try...finally”致命陷阱
# ==============================================================================
@contextmanager
def buggy_temp_lock(lock_name: str, state: list[str]) -> Iterator[str]:
    """❌ 反面教材：yield 没包在 try...finally 里！with 块一旦抛异常，yield 后面的释放代码根本不跑！"""
    state.append(f"ACQUIRE:{lock_name}")
    yield lock_name
    # 如果 with 代码块里抛了异常，异常会在 yield 处重新抛出，下面这行永远不会执行！
    state.append(f"RELEASE:{lock_name}")


@contextmanager
def safe_temp_lock(lock_name: str, state: list[str]) -> Iterator[str]:
    """✅ 工业标准写法：必须用 try ... finally 把 yield 牢牢包住！"""
    state.append(f"ACQUIRE:{lock_name}")
    try:
        yield lock_name
    finally:
        state.append(f"RELEASE:{lock_name}")


def demo_contextmanager_try_finally_trap() -> None:
    section("2. @contextmanager 头号大坑：不写 try...finally 导致异常时锁泄漏")

    bad_trace: list[str] = []
    try:
        with buggy_temp_lock("ORDER-LOCK", bad_trace):
            raise RuntimeError("处理订单中途崩溃")
    except RuntimeError:
        pass
    print(f"[没写 try...finally] 轨迹: {bad_trace}  <-- 灾难！RELEASE 根本没执行，锁永久泄漏！")
    assert bad_trace == ["ACQUIRE:ORDER-LOCK"]

    good_trace: list[str] = []
    try:
        with safe_temp_lock("ORDER-LOCK", good_trace):
            raise RuntimeError("处理订单中途崩溃")
    except RuntimeError:
        pass
    print(f"[写了 try...finally] 轨迹: {good_trace}  <-- 报错后依然精准释放锁！")
    assert good_trace == ["ACQUIRE:ORDER-LOCK", "RELEASE:ORDER-LOCK"]


# ==============================================================================
# 3. 标准库 contextlib 实用双绝：suppress 与 ExitStack
# ==============================================================================
def demo_suppress_and_exit_stack() -> None:
    section("3. 标准库实用工具：contextlib.suppress 与 ExitStack 动态多文件管理")

    # (1) suppress：替代冗长丑陋的 `try: path.unlink() except FileNotFoundError: pass`
    with tempfile.TemporaryDirectory() as tmp_dir:
        base = Path(tmp_dir)
        ghost_file = base / "already_deleted.tmp"
        with suppress(FileNotFoundError):
            ghost_file.unlink()
        print("[suppress]  安全忽略了预期内的 FileNotFoundError，代码意图清晰零噪音！")

        # (2) ExitStack：当运行期才知道要同时打开多少个文件/连接时，动态入栈并按后进先出(LIFO)全部关闭
        shard_paths = [base / f"shard_{i}.log" for i in range(3)]
        for idx, p in enumerate(shard_paths):
            p.write_text(f"shard-{idx}-ok\n", encoding="utf-8")

        opened_handles = []
        with ExitStack() as stack:
            for p in shard_paths:
                fh = stack.enter_context(p.open("r", encoding="utf-8"))
                opened_handles.append(fh)
            contents = [fh.read().strip() for fh in opened_handles]
            print(f"[ExitStack] 动态同时打开 {len(opened_handles)} 个分片文件，读取结果: {contents}")
            assert all(not fh.closed for fh in opened_handles)

        # 离开 ExitStack 后，所有动态打开的句柄保证全部自动关闭！
        all_closed = all(fh.closed for fh in opened_handles)
        print(f"[ExitStack] 离开 with 后，全部 {len(opened_handles)} 个文件句柄均已关闭? {all_closed}")
        assert all_closed


def main() -> None:
    demo_protocol_and_exit_return()
    demo_contextmanager_try_finally_trap()
    demo_suppress_and_exit_stack()
    print("\n[OK] Demo 1 全部协议演示与断言通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M03\L03\ctx_protocol_and_contextlib.py
```

**实测预期终端输出**：

```text
====================================================================
 1. __enter__ / __exit__ 协议与返回值 True vs False 对比
====================================================================
  [__enter__] 进入任务上下文: 正常对账
  [with体内]  拿到 __enter__ 返回值: TOKEN<正常对账>
  [__exit__]  任务 正常对账 正常完成，无异常。

--- 实验 B：with 块报错，__exit__ 返回 False ---
  [__enter__] 进入任务上下文: 扣款记账
  [__exit__]  捕获到异常信息: type=ValueError, msg=ValueError('余额不足'), has_tb=True
  [__exit__]  返回 False -> 执行完清理后，将异常原样继续向外抛出！
  [with外部]  成功接收到原样传播出来的异常: 余额不足

--- 实验 C：with 块报错，__exit__ 返回 True ---
  [__enter__] 进入任务上下文: 非核心埋点
  [__exit__]  捕获到异常信息: type=RuntimeError, msg=RuntimeError('埋点服务器离线'), has_tb=True
  [__exit__]  返回 True -> 主动抑制（吞掉）该异常，with 之外代码继续正常执行！
  [with外部]  没有崩溃！程序继续平稳往下运行（异常已被 __exit__ 返回 True 抑制）。

====================================================================
 2. @contextmanager 头号大坑：不写 try...finally 导致异常时锁泄漏
====================================================================
[没写 try...finally] 轨迹: ['ACQUIRE:ORDER-LOCK']  <-- 灾难！RELEASE 根本没执行，锁永久泄漏！
[写了 try...finally] 轨迹: ['ACQUIRE:ORDER-LOCK', 'RELEASE:ORDER-LOCK']  <-- 报错后依然精准释放锁！

====================================================================
 3. 标准库实用工具：contextlib.suppress 与 ExitStack 动态多文件管理
====================================================================
[suppress]  安全忽略了预期内的 FileNotFoundError，代码意图清晰零噪音！
[ExitStack] 动态同时打开 3 个分片文件，读取结果: ['shard-0-ok', 'shard-1-ok', 'shard-2-ok']
[ExitStack] 离开 with 后，全部 3 个文件句柄均已关闭? True

[OK] Demo 1 全部协议演示与断言通过！
```

---

## 3. 核心后端实战：连接池泄漏事故复现与自动事务上下文（L2）

### 3.1 为什么连接池泄漏是后端最惨烈的“慢性谋杀”？

在真实生产中（比如 `M05` 的 PostgreSQL 连接池），每次和数据库建立 TCP 网络连接与身份认证握手非常耗时，所以后端程序会在启动时提前建好一个**连接池（Connection Pool）**，假设最大上限是 `max_size = 3`（生产通常是 20~50）。

- 如果业务代码写成手动 `conn = pool.acquire()` → 执行 SQL → `pool.release(conn)`，只要某个冷门接口在 `execute(sql)` 时抛了一次异常，那条连接就**永远卡在 `in_use` 里再也没人归还**！
- 服务不会立刻挂掉，但随着报错慢慢累积，几小时后最后 1 条空闲连接也被耗尽——**哪怕最简单的健康检查查询也会瞬间全部超时瘫痪，整台服务器只能重启急救！**

更进一步，在数据库业务里（例如“扣减库存 + 创建订单”），两条 SQL 必须捆绑成一个**数据库事务（Transaction，要么全部成功生效，要么只要任意一步失败就全部撤销回滚的原子操作单元）**：
- 成功离开 `with` → 自动执行 **`COMMIT`（提交事务，永久落盘）**；
- 中途抛出任何异常 → 自动执行 **`ROLLBACK`（回滚事务，撤销已扣库存）**，再把异常原样抛出；
- **无论成功还是回滚** → `finally` 中 100% 执行 `release(conn)` 把连接还给连接池！

### 3.2 Demo 2 实战：3 槽位连接池事故复现与双方案修复

完整阅读 `demos/M03/L03/connection_pool_ctx.py`：

```python
# 文件路径：demos/M03/L03/connection_pool_ctx.py
"""
M03-L03 核心 Demo 2：数据库连接池泄漏事故复现 vs 上下文管理器自动兜底归还

业务背景：
  生产环境的数据库连接是极其昂贵的有限资源（连接池通常只有几十个槽位）。
  本 Demo 模拟一个只有 3 个连接槽位的微型连接池（MiniConnectionPool）：
  1. 事故复现（不用 with）：手写 acquire / release，业务中途抛异常跳过 release -> 仅 3 次报错就彻底耗尽连接池，
     第 4 个完全正常的请求也无法获得连接，整个后端服务雪崩假死！
  2. 工业正解 A（类上下文管理器）：用 __enter__ / __exit__ 封装租约，即使频繁报错也 100% 自动归还连接！
  3. 工业正解 B（@contextmanager 事务边界）：同时管理“借还连接”与“成功自动 COMMIT / 异常自动 ROLLBACK”。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L03\\connection_pool_ctx.py
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import TracebackType


class PoolExhaustedError(RuntimeError):
    """连接池耗尽异常：所有槽位都被占满且未归还，新请求彻底卡死！"""


class QueryExecutionError(RuntimeError):
    """模拟 SQL 执行中途报错（如唯一键冲突、网络超时）。"""


@dataclass
class FakeDBConnection:
    """模拟一条底层数据库连接，记录事务提交与回滚次数。"""

    conn_id: str
    in_transaction: bool = False
    commits: int = 0
    rollbacks: int = 0
    executed_sqls: list[str] = field(default_factory=list)

    def begin(self) -> None:
        self.in_transaction = True

    def execute(self, sql: str) -> None:
        self.executed_sqls.append(sql)
        if "BAD_SQL" in sql:
            raise QueryExecutionError(f"[{self.conn_id}] SQL 语法/约束错误: {sql}")

    def commit(self) -> None:
        if self.in_transaction:
            self.commits += 1
            self.in_transaction = False

    def rollback(self) -> None:
        if self.in_transaction:
            self.rollbacks += 1
            self.in_transaction = False


class PooledConnectionLease:
    """方式 A：用类协议（__enter__ / __exit__）封装单次连接租约，离开 with 必归还。"""

    def __init__(self, pool: MiniConnectionPool) -> None:
        self._pool = pool
        self._conn: FakeDBConnection | None = None

    def __enter__(self) -> FakeDBConnection:
        self._conn = self._pool.acquire()
        return self._conn

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool:
        if self._conn is not None:
            self._pool.release(self._conn)
            self._conn = None
        return False  # 绝不吞掉业务异常，归还连接后继续向外抛出


class MiniConnectionPool:
    """只有 max_size 个槽位的微型数据库连接池。"""

    def __init__(self, max_size: int = 3) -> None:
        self.max_size = max_size
        self._idle: deque[FakeDBConnection] = deque(
            FakeDBConnection(conn_id=f"PG-CONN-{i}") for i in range(1, max_size + 1)
        )
        self._in_use: set[str] = set()

    @property
    def idle_count(self) -> int:
        return len(self._idle)

    @property
    def in_use_count(self) -> int:
        return len(self._in_use)

    def acquire(self) -> FakeDBConnection:
        if not self._idle:
            raise PoolExhaustedError(
                f"连接池已耗尽！(可用 0 / 总数 {self.max_size}，已泄漏占用的连接: {sorted(self._in_use)})"
            )
        conn = self._idle.popleft()
        self._in_use.add(conn.conn_id)
        return conn

    def release(self, conn: FakeDBConnection) -> None:
        if conn.conn_id not in self._in_use:
            raise ValueError(f"重复归还或非法连接: {conn.conn_id}")
        self._in_use.remove(conn.conn_id)
        self._idle.append(conn)

    def connection(self) -> PooledConnectionLease:
        """返回类实现的上下文管理器（用于 `with pool.connection() as conn:`）。"""
        return PooledConnectionLease(self)

    @contextmanager
    def transaction(self) -> Iterator[FakeDBConnection]:
        """
        方式 B：用 @contextmanager 同时托管“连接借还”+“事务提交/回滚”！
        - 正常离开 with 块 -> 自动 commit()
        - 中途抛出任意异常 -> 自动 rollback() 并原样 re-raise
        - 无论成功或失败 -> finally 中 100% release() 归还连接给连接池！
        """
        conn = self.acquire()
        try:
            conn.begin()
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            self.release(conn)


def section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f" {title}")
    print("=" * 70)


# ==============================================================================
# 实验 1：事故复现 —— 不用 with，中途异常导致连接池 3 个槽位全部泄漏死锁！
# ==============================================================================
def demo_connection_leak_disaster() -> None:
    section("实验 1（线上事故复现）：不用 with 时，3 次异常直接打穿连接池！")

    pool = MiniConnectionPool(max_size=3)

    def naive_handle_request(order_id: int, sql: str) -> None:
        conn = pool.acquire()
        # ❌ 致命写法：若下面这行抛异常，pool.release(conn) 根本执行不到！
        conn.execute(sql)
        pool.release(conn)

    for order_id in range(1, 4):
        try:
            naive_handle_request(order_id, f"INSERT BAD_SQL order={order_id}")
        except QueryExecutionError as err:
            print(
                f"  [请求 #{order_id} 报错] {err} | "
                f"当前池状态: 可用={pool.idle_count}, 占用中={pool.in_use_count}"
            )

    # 第 4 个完全正常的查询进来：连接池已经彻底枯竭！
    try:
        naive_handle_request(4, "SELECT * FROM products WHERE id = 1")
    except PoolExhaustedError as err:
        print(f"\n  [请求 #4 彻底瘫痪！] 哪怕 SQL 完全合法，也直接炸裂 -> {err}")
        assert pool.idle_count == 0
        assert pool.in_use_count == 3
    else:
        raise AssertionError("预期应触发 PoolExhaustedError")


# ==============================================================================
# 实验 2：类上下文管理器修复 —— 报错 6 次依然 0 泄漏，正常请求稳如泰山！
# ==============================================================================
def demo_safe_pool_with_class_ctx() -> None:
    section("实验 2（方式 A - 类协议修复）：with pool.connection() 零连接泄漏")

    pool = MiniConnectionPool(max_size=3)
    sql_batch = [
        "INSERT BAD_SQL #1",
        "SELECT 1",
        "INSERT BAD_SQL #2",
        "INSERT BAD_SQL #3",
        "INSERT BAD_SQL #4",
        "SELECT 2",
    ]

    succeeded = 0
    failed = 0
    for idx, sql in enumerate(sql_batch, start=1):
        try:
            with pool.connection() as conn:
                conn.execute(sql)
                succeeded += 1
        except QueryExecutionError:
            failed += 1
        print(
            f"  [请求 #{idx}] sql={sql:<20} | "
            f"处理后池状态: 可用={pool.idle_count}/{pool.max_size}, 占用中={pool.in_use_count}"
        )

    assert succeeded == 2 and failed == 4
    assert pool.idle_count == 3 and pool.in_use_count == 0
    print("  结论：经历 4 次中途异常，连接池依然 3/3 满血健康，0 连接泄漏！")


# ==============================================================================
# 实验 3：@contextmanager 事务边界 —— 自动 COMMIT / ROLLBACK + 必归还连接
# ==============================================================================
def demo_transaction_contextmanager() -> None:
    section("实验 3（方式 B - @contextmanager）：自动事务提交/回滚 + 连接归还")

    pool = MiniConnectionPool(max_size=3)

    # 场景 1：正常下单 -> 自动 COMMIT + 归还连接
    with pool.transaction() as conn1:
        conn1.execute("UPDATE inventory SET stock = stock - 1 WHERE sku = 'SKU-1'")
        conn1.execute("INSERT INTO orders VALUES ('ORD-100')")
    print(
        f"  [正常下单后] {conn1.conn_id}: commits={conn1.commits}, "
        f"rollbacks={conn1.rollbacks}, 池可用={pool.idle_count}/{pool.max_size}"
    )
    assert conn1.commits == 1 and conn1.rollbacks == 0 and pool.idle_count == 3

    # 场景 2：扣完库存写订单时报错 -> 自动 ROLLBACK + 归还连接 + 原样抛异常
    failed_conn: FakeDBConnection | None = None
    try:
        with pool.transaction() as conn2:
            failed_conn = conn2
            conn2.execute("UPDATE inventory SET stock = stock - 1 WHERE sku = 'SKU-2'")
            conn2.execute("INSERT BAD_SQL duplicate_order")
    except QueryExecutionError as err:
        print(f"  [异常下单捕获] {err}")

    assert failed_conn is not None
    print(
        f"  [异常回滚后] {failed_conn.conn_id}: commits={failed_conn.commits}, "
        f"rollbacks={failed_conn.rollbacks}, 池可用={pool.idle_count}/{pool.max_size}"
    )
    assert failed_conn.commits == 0 and failed_conn.rollbacks == 1 and pool.idle_count == 3


def main() -> None:
    demo_connection_leak_disaster()
    demo_safe_pool_with_class_ctx()
    demo_transaction_contextmanager()
    print("\n[OK] Demo 2 全部连接池与事务上下文实验通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M03\L03\connection_pool_ctx.py
```

**实测预期终端输出**：

```text
======================================================================
 实验 1（线上事故复现）：不用 with 时，3 次异常直接打穿连接池！
======================================================================
  [请求 #1 报错] [PG-CONN-1] SQL 语法/约束错误: INSERT BAD_SQL order=1 | 当前池状态: 可用=2, 占用中=1
  [请求 #2 报错] [PG-CONN-2] SQL 语法/约束错误: INSERT BAD_SQL order=2 | 当前池状态: 可用=1, 占用中=2
  [请求 #3 报错] [PG-CONN-3] SQL 语法/约束错误: INSERT BAD_SQL order=3 | 当前池状态: 可用=0, 占用中=3

  [请求 #4 彻底瘫痪！] 哪怕 SQL 完全合法，也直接炸裂 -> 连接池已耗尽！(可用 0 / 总数 3，已泄漏占用的连接: ['PG-CONN-1', 'PG-CONN-2', 'PG-CONN-3'])

======================================================================
 实验 2（方式 A - 类协议修复）：with pool.connection() 零连接泄漏
======================================================================
  [请求 #1] sql=INSERT BAD_SQL #1    | 处理后池状态: 可用=3/3, 占用中=0
  [请求 #2] sql=SELECT 1             | 处理后池状态: 可用=3/3, 占用中=0
  [请求 #3] sql=INSERT BAD_SQL #2    | 处理后池状态: 可用=3/3, 占用中=0
  [请求 #4] sql=INSERT BAD_SQL #3    | 处理后池状态: 可用=3/3, 占用中=0
  [请求 #5] sql=INSERT BAD_SQL #4    | 处理后池状态: 可用=3/3, 占用中=0
  [请求 #6] sql=SELECT 2             | 处理后池状态: 可用=3/3, 占用中=0
  结论：经历 4 次中途异常，连接池依然 3/3 满血健康，0 连接泄漏！

======================================================================
 实验 3（方式 B - @contextmanager）：自动事务提交/回滚 + 连接归还
======================================================================
  [正常下单后] PG-CONN-1: commits=1, rollbacks=0, 池可用=3/3
  [异常下单捕获] [PG-CONN-2] SQL 语法/约束错误: INSERT BAD_SQL duplicate_order
  [异常回滚后] PG-CONN-2: commits=0, rollbacks=1, 池可用=3/3

[OK] Demo 2 全部连接池与事务上下文实验通过！
```

### 3.3 深度工程细节：类实现 vs `@contextmanager` 怎么选？

| 对比维度 | 类协议（`__enter__` / `__exit__`） | `@contextlib.contextmanager`（`yield`） |
| :--- | :--- | :--- |
| **代码量** | 稍长（需要建类和写 2~3 个方法） | 极简清爽（一个函数 10 行搞定） |
| **状态与方法暴露** | 更适合封装复杂对象状态、属性或辅助方法（如 `PooledConnectionLease`） | 适合“准备 → `yield` → 清理”线性流程（如 `transaction()`、计时器、临时切目录） |
| **可重用性** | 可以自由设计成支持多次 `with` 复用 | 每次调用函数产出一个一次性生成器（不能把同一个生成器对象放进两个 `with`） |
| **隐藏伏笔（`M05` FastAPI）** | 未来异步版叫 **`async with`（`__aenter__` / `__aexit__`）** | FastAPI 的 **`Depends` 依赖注入（如 `get_db()`）**正是原封不动照搬了 `@contextmanager` 的 `try: yield db finally: db.close()` 范式！ |

> **代码细节顺手科普**：
> - **`collections.deque`（双端队列）**：连接池用 `deque` 存放空闲连接，是因为从队头弹出 `popleft()` 和队尾归还 `append()` 都是 **$O(1)$ 常数时间**，而普通 `list.pop(0)` 需要把后面所有元素往前搬一格（$O(n)$）。
> - **为什么 `conn.begin()` 必须写在 `try:` 里面而非外面？** 一旦 `conn = self.acquire()` 成功借出连接，之后任何一步（哪怕开启事务 `begin()` 本身因断网报错）都必须在 `try ... finally:` 保护下，确保 `self.release(conn)` 100% 兜底执行，连最细微的泄漏缝隙都彻底封死！
> - **为什么 `transaction()` 里捕获 `except BaseException:` 而不是 `except Exception:`？** 因为如果程序收到 `KeyboardInterrupt`（用户按 `Ctrl+C`）或异步取消 `CancelledError`（将在 `M03-L06` 学到的异步任务取消信号，它们继承自 `BaseException` 而非 `Exception`），你同样需要**回滚未完成的数据库事务**再把信号继续抛出，绝不能留下半拉子锁表事务！
> - **多上下文一行并写**：Python 支持同时管理多个上下文，例如拷贝大文件时写成：
>   ```python
>   with (
>       src_path.open("r", encoding="utf-8") as src,
>       dst_path.open("w", encoding="utf-8") as dst,
>   ):
>       for line in src:
>           dst.write(line)
>   ```

---

## 4. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因剖析 | 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | **Windows 下 `PermissionError: [WinError 32] 另一个程序正在使用此文件，进程无法访问`** | 这是 Windows 11 最高频专属坑！你在没有关闭文件句柄（或**还在 `with open(p)` 代码块内部**）时，就试图删除 `p.unlink()` 或重命名 `p.rename()`——Windows 操作系统会严格锁定已打开的文件，不像 Linux 允许边开边删！ | 务必确保**完全退出 `with` 代码块**（句柄已彻底关闭）之后，再对该文件执行 `unlink()`、`rename()` 或 `shutil.move()`！ |
| **坑 2** | **`@contextmanager` 正常能清理，一报错就资源泄漏** | 忘了把 `yield` 包进 `try ... finally:`，异常从 `yield` 处直接炸出函数体，跳过了后面的清理语句。 | 形成肌肉记忆：写 `@contextmanager` 时**先把 `try: yield ... finally: cleanup()` 骨架敲出来**，再往里填代码！ |
| **坑 3** | **`RuntimeError: generator didn't stop`** 或 **`generator didn't yield`** | `@contextmanager` 要求生成器函数**必须且只能 `yield` 精确 1 次**；如果写了 0 次 `yield`（比如提前 `return`）或写了 2 次 `yield`，就会触发该报错。 | 确保无论走哪个分支，函数都能且仅能执行 1 次 `yield`。 |
| **坑 4** | **手写的 `__exit__` 不小心写了 `return True`，导致线上 Bug 全部“静音”消失** | 误以为 `return True` 表示“退出成功”，结果把 `with` 块里的 `ZeroDivisionError`、`KeyError` 全部静默吞掉！ | 记住铁律：**`__exit__` 默认 `return False`**；绝不随意吞异常！ |
| **坑 5** | **`ValueError: I/O operation on closed file`** | 在 `with open(...) as f:` 结束**之后**，又在外面试图 `f.read()`——或者在函数里 `with open(...) as f: return f` 把已经关闭的文件句柄返回出去了！ | 所有对 `f` 的读写必须在 `with` 块内部完成；如果确实要逐行流式返回给外层，请像 `M03-L01` 那样用 `yield from f` 把文件关闭推迟到生成器结束！ |

---

## 5. 分层练习与自测验收闭环

### 5.1 基础巩固题（3 题）

**题 1（类实现 vs `@contextmanager` 双版本对照）**：  
请分别用 **① 类协议（`__enter__` / `__exit__`）** 和 **② `@contextlib.contextmanager`** 两种方式，各写一个代码块耗时测量上下文管理器 `Timer(label: str)`，用法如下：
```python
with Timer("导入商品数据"):
    ...
# 离开 with 时（无论是否报错！）自动打印：[Timer] 导入商品数据 耗时: xx.xx ms
```

**题 2（预测异常传播结果）**：  
阅读下面两段代码，分别判断最后一行 `print("我能执行到吗？")` 能否被打印出来，并说明原因：
```python
# 片段 A
class SilentBox:
    def __enter__(self): return self
    def __exit__(self, exc_type, exc_val, exc_tb):
        return exc_type is ValueError

with SilentBox():
    raise ValueError("小错")
print("A: 我能执行到吗？")

# 片段 B
with SilentBox():
    raise KeyError("大错")
print("B: 我能执行到吗？")
```

**题 3（Windows 安全临时文件写入排错）**：  
下面代码在 Linux 上能跑，但在 Windows 11 上运行会报 `PermissionError: [WinError 32]`。请指出原因并修复：
```python
from pathlib import Path

tmp = Path("draft.tmp")
final = Path("config.json")
with tmp.open("w", encoding="utf-8") as f:
    f.write('{"env": "prod"}')
    tmp.replace(final)  # ❌ Windows 下在这里直接报 WinError 32！
```

---

### 5.2 进阶实战题（2 题｜直通工业级后端思维）

**题 4（手写环境变量临时覆盖上下文管理器 `temp_env`）**：  
在写后端单元测试时，经常需要在某个用例里临时把环境变量 `os.environ["APP_ENV"]` 改成 `"testing"`，测试结束后无论成功还是失败，都必须**精确恢复现场**（如果原本有值就恢复原值；如果原本不存在这个键就彻底 `pop` 删掉，绝不污染其他测试用例！）。  
请用 `@contextmanager` 实现 `temp_env(**overrides: str) -> Iterator[None]`，并写断言验证两种恢复情况（原本存在 vs 原本不存在）以及中途抛异常时的自动恢复！

**题 5（`ExitStack` 动态合并任意数量日志文件）**：  
假设你收到一个包含任意数量路径的列表 `log_files: list[Path]`，要求同时打开它们（或按顺序安全逐个打开并读取首行），最后把每个文件的第一行收集为 `list[str]` 返回，且保证哪怕第 3 个文件不存在抛 `FileNotFoundError`，前面已经打开的第 1、2 个文件句柄也 100% 全部关闭无泄漏！请用 `contextlib.ExitStack` 实现函数 `read_first_lines(log_files: list[Path]) -> list[str]`。

---

### 5.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
```python
from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from types import TracebackType


# 方式 ①：类实现
class TimerClass:
    def __init__(self, label: str) -> None:
        self.label = label
        self._start = 0.0

    def __enter__(self) -> TimerClass:
        self._start = time.perf_counter()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool:
        elapsed_ms = (time.perf_counter() - self._start) * 1000
        print(f"[Timer] {self.label} 耗时: {elapsed_ms:.2f} ms")
        return False


# 方式 ②：@contextmanager 实现（牢记 try...finally！）
@contextmanager
def timer_func(label: str) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000
        print(f"[Timer] {label} 耗时: {elapsed_ms:.2f} ms")
```

#### 题 2 参考答案
- **片段 A：能打印！** 因为抛出的 `exc_type` 正好是 `ValueError`，`exc_type is ValueError` 返回 `True`，`__exit__` 抑制了该异常。
- **片段 B：不能打印（直接崩溃抛出 `KeyError`）！** 因为 `KeyError is ValueError` 为 `False`，`__exit__` 返回 `False`，异常继续向外传播，程序中断。

#### 题 3 参考答案
**原因**：`tmp.replace(final)` 写在了 `with tmp.open(...)` 缩进内部，此时文件句柄 `f` 还没关闭，Windows 拒绝移动被锁定的文件！  
**修复**：把 `tmp.replace(final)` 移到 `with` 块外面（退出缩进，`f` 彻底刷盘关闭后再原子替换；下面使用临时目录确保运行后自动清理不留垃圾）：
```python
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td) / "draft.tmp"
    final = Path(td) / "config.json"
    with tmp.open("w", encoding="utf-8") as f:
        f.write('{"env": "prod"}')
    tmp.replace(final)  # ✅ 此时 f 已关闭，Windows 下顺畅执行！
    assert final.read_text(encoding="utf-8") == '{"env": "prod"}'
```

#### 题 4 参考答案
```python
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

# 哨兵对象（Sentinel）：一个独一无二、绝不会与任何字符串合法值撞车的占位标记
_MISSING = object()


@contextmanager
def temp_env(**overrides: str) -> Iterator[None]:
    previous: dict[str, str | object] = {}
    for key, value in overrides.items():
        previous[key] = os.environ.get(key, _MISSING)
        os.environ[key] = value
    try:
        yield
    finally:
        for key, old_val in previous.items():
            if old_val is _MISSING:
                os.environ.pop(key, None)
            else:
                assert isinstance(old_val, str)
                os.environ[key] = old_val


# 验证 1：原本不存在的键在异常退出后干净消失
assert "DEMO_TEMP_KEY" not in os.environ
try:
    with temp_env(DEMO_TEMP_KEY="testing"):
        assert os.environ["DEMO_TEMP_KEY"] == "testing"
        raise RuntimeError("模拟测试失败")
except RuntimeError:
    pass
assert "DEMO_TEMP_KEY" not in os.environ

# 验证 2：原本已存在的键在退出后精确恢复原值
os.environ["DEMO_EXIST_KEY"] = "prod"
try:
    with temp_env(DEMO_EXIST_KEY="staging"):
        assert os.environ["DEMO_EXIST_KEY"] == "staging"
    assert os.environ["DEMO_EXIST_KEY"] == "prod"
finally:
    os.environ.pop("DEMO_EXIST_KEY", None)
```

#### 题 5 参考答案
```python
from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path


def read_first_lines(log_files: list[Path]) -> list[str]:
    with ExitStack() as stack:
        handles = [
            stack.enter_context(path.open("r", encoding="utf-8"))
            for path in log_files
        ]
        return [fh.readline().strip() for fh in handles]
```
> 即使第 3 个文件打开时抛出 `FileNotFoundError`，`ExitStack.__exit__` 会立刻按逆序自动关闭第 2 个、第 1 个已经成功打开的文件句柄，零句柄泄漏！

</details>

---

### 5.4 本节自测验收清单（DoD）

- [ ] 已运行 `demos/M03/L03/ctx_protocol_and_contextlib.py`，亲眼验证 `__exit__` 返回 `True` vs `False` 对异常传播的影响，并记住 `@contextmanager` 必须用 `try...finally` 包裹 `yield`。
- [ ] 已运行 `demos/M03/L03/connection_pool_ctx.py`，亲眼见证不用 `with` 时仅 3 次异常即可打穿连接池，而上下文管理器能实现 0 连接泄漏与自动 `COMMIT`/`ROLLBACK`。
- [ ] 独立完成练习题 1 与题 4，能不用查阅资料分别用类和 `@contextmanager` 写出资源安全的上下文管理器。
- [ ] 牢记 Windows 11 专属排错要点：永远在彻底退出 `with open(...)` 后再删除或重命名文件（避开 `WinError 32`）。

> **下节预告（`M03-L04`）**：我们将直接潜入 **CPython 虚拟机最深处**——亲手实测**引用计数 + 分代垃圾回收（循环引用泄漏）**以及 Python 界最具争议的底层锁 **GIL（全局解释器锁）**真相！

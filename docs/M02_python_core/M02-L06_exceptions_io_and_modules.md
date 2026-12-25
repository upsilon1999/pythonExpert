# M02-L06｜异常治理、文件 I/O 与模块化包管理

> **所属阶段**：M02 Python 核心语法与工程化编程思维（第 6 / 7 单元）  
> **前置依赖**：`M02-L05`（已掌握类、浅层继承 `super()`、`@dataclass` 与组合思维）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12）+ VS Code  
> **配套文件**：
> - `demos/M02/L06/pathlib_io_demo.py`（L1 Demo 1：`pathlib.Path` 跨平台路径、Windows 强制 `encoding="utf-8"`、JSON 与 CSV `newline=""` 避坑读写）
> - `demos/M02/L06/exception_chaining.py`（L2 核心 Demo 2：`try/except/else/finally` 完整轨迹、吞异常线上灾难复现、自定义业务异常层级与 `raise ... from err` 根因链追踪）
> - `demos/M02/L06/pkg_import_lab/`（L2 核心 Demo 3：工业标准 `src/` 布局、`__init__.py`、`__main__.py`、`sys.path` 搜索路径与 `ModuleNotFoundError` 排错实战）

---

## 0. 本节学习导航与知识点难度分析

到此为止，你写的代码都还局限在“单个 `.py` 文件、内存里算完就打印结束”的玩具阶段。一旦你准备进入下一节构建我们的第一个工程实战项目 **P1 日志分析引擎（`p1_log_inspector`）**，马上就会撞上真实软件工程的三座大山：
1. **文件 I/O（Input/Output，程序从硬盘读取文件或把结果写入硬盘的输入输出操作）**：在 Windows 11 上拼路径遇到反斜杠转义、读写中文 JSON 报 `UnicodeDecodeError`、写出来的 CSV 打开竟隔一行空一行；
2. **异常治理（Exception Handling，程序遇到错误时如何优雅拦截、准确上报根因而不是直接崩溃或悄悄掩盖故障）**：新手最爱写 `try: ... except Exception: pass` 把报错藏起来，结果线上配置文件坏了整整一个月没人发现；
3. **模块化包管理（Modules & Packages，把代码按职责拆到多个 `.py` 文件和文件夹中并互相导入）**：明明文件就躺在旁边，敲下 `import` 却劈头盖脸砸来一个 `ModuleNotFoundError: No module named '...'`，百度半天越改越乱！

今天这节课，我们用 3 个直击痛点的实战实验，把 **跨平台文件 I/O、工业级异常治理、`src/` 包布局与 `import` 底层查找机制** 一次打通！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| `pathlib` 跨平台路径与 `json` / `csv` 读写 | `L1` | ① 在 Windows 上手拼字符串 `"C:\new\test.txt"` 结果 `\n` 和 `\t` 被当成换行和制表符；② 忘记显式指定 `encoding="utf-8"`，在中文 Windows 上默认用了 GBK 编码导致乱码或报错；③ 用 `csv.writer` 写文件忘记加 `newline=""`，在 Windows 上每写一行多出一行空白；④ 不用 `with` 打开文件导致文件句柄泄漏、Windows 报错“文件被另一程序占用”。 |
| **L2 难点 1：`try/except/else/finally`、自定义异常体系与绝不吞异常** | `L2` | ① 搞不清 `else` 和 `finally` 到底有什么用（以为把所有代码全塞进 `try:` 就完事了，结果误抓了不该抓的异常）；② 看到报错就条件反射写 `except Exception: pass`，把真正的线上故障伪装成“一切正常”；③ 把底层异常转成业务异常时只写 `raise ConfigLoadError(...)` 而漏掉 `from err`，导致最关键的原始报错堆栈（如 JSON 哪一行少了个括号）丢失或混乱。 |
| **L2 难点 2：模块、包、`__init__.py` 与 `import` 搜索路径（`sys.path`）** | `L2` | ① 分不清**模块（单个 `.py` 文件）**与**包（含多个模块的目录）**；② 直接运行包里面的某个子文件（如 `python src/mini_shop/service.py`）触发 `ModuleNotFoundError`，完全不理解为什么“明明在同一个项目里却找不到”；③ 不小心把自己的测试脚本命名为 `json.py` 或 `logging.py`，结果把 Python 标准库彻底遮蔽瘫痪！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1：`pathlib` 与 JSON / CSV 安全读写** | **智能导航地址对象 vs 手抄纸条**：手拼路径字符串就像拿笔抄地址，换个国家（Windows `\` → Linux `/`）全报错；`Path` 对象像地图 App，用 `/` 一拼自动适配当前操作系统。 | `demos/M02/L06/pathlib_io_demo.py` | 自动拼接出 Windows 标准反斜杠路径；在临时沙盒中无乱码写入/读回中文 JSON；CSV 原始文本精准为 3 行（无隔行空行），且退出后沙盒自动清理零残留。 | `pathlib` 面向对象路径抽象；字符编码显式契约（UTF-8）；Windows 换行符 `\r\n` 与 `csv` 模块 `newline=""` 协作机制。 |
| **Demo 2（核心 L2）：异常链追踪与绝不吞异常** | **医院转诊病历（`raise ... from err`）**：社区诊所（底层 JSON 解析）发现异常后转诊给市医院（业务异常 `ConfigLoadError`），必须把原始化验单（`__cause__`）钉在转诊单后面；绝不能撕掉化验单告诉病人“没事回家吧”（`except: pass`）！ | `demos/M02/L06/exception_chaining.py` | 观察 `try -> else -> finally` 与 `try -> except -> finally` 轨迹；复现吞异常把损坏 JSON 伪装成返回 `30` 的事故；实测 `raise ... from err` 在堆栈中完整保留 `JSONDecodeError` 根因与 `direct cause` 链条。 | Python 异常对象继承树；异常转译（Exception Translation）与隐式/显式异常链（`__cause__`）机制。 |
| **Demo 3（核心 L2）：`sys.path` 排错与标准 `src/` 包布局** | **快递员按地址簿找收件人（`sys.path`）**：你让 Python `import mini_shop`，它绝不会全盘扫描整个 C/D/E 盘，而只会按 `sys.path` 列表里的目录从头到尾挨个敲门；只要 `src/` 不在名单里，立刻报 `ModuleNotFoundError`！ | `demos/M02/L06/pkg_import_lab/run_import_lab.py` | 打印 `sys.path`；复现未注册 `src/` 时的 `ModuleNotFoundError`；演示注册 `src/` 及使用 PowerShell `$env:PYTHONPATH` + `python -m mini_shop` 零警告优雅运行。 | `sys.path` 导入搜索机制；`__init__.py` 与 `__main__.py` 角色分工；为何工业界统一推荐 `src/` 目录布局。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **跨平台无坑读写文件**：彻底告别 `os.path.join` 和手拼反斜杠，熟练使用 `pathlib.Path`、`with open(..., encoding="utf-8")` 与 `csv` 的 `newline=""` 读写 JSON/CSV 文件。
2. **搭建清晰业务异常体系**：能按需设计浅层继承自 `Exception` 的自定义异常树，熟练使用 `try/except/else/finally` 与 `raise BusinessError(...) from err` 保留完整根因，绝不写吞异常的 `except: pass`。
3. **10 秒定位 `ModuleNotFoundError`**：能通过打印 `sys.path` 一眼看穿导入失败的根因，理解 `__init__.py`、`__main__.py`、`__all__` 与 `src/` 布局，并熟练在 Windows PowerShell 中用 `python -m` 运行包模块。

---

## 1. 环境准备：确认终端与 `pyexpert` 环境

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

## 2. `pathlib` 跨平台路径与 JSON / CSV 安全读写（L1）

### 2.1 为什么现代 Python 强制推荐 `pathlib`？

你在 Windows 11 开发代码（路径分隔符是反斜杠 `\`），但未来你的后端服务会打包进 Docker Linux 容器上线（路径分隔符是正斜杠 `/`）。如果你用字符串硬拼路径：
- `"E:\workspace\new_data\test.json"` → 里面的 `\n` 会被当成换行符、`\t` 会被当成制表符，直接炸裂！

Python 标准库内置的 **`pathlib.Path`（面向对象的文件路径工具类，把路径包装成对象并自动适配当前操作系统分隔符）**彻底终结了这个历史包袱：
- **用 `/` 运算符拼接路径**：`Path("data") / "2026" / "orders.json"`，在 Windows 上自动渲染成 `data\2026\orders.json`，在 Linux/Docker 里自动渲染成 `data/2026/orders.json`；
- **定位当前脚本所在目录（高频必备）**：`Path(__file__).resolve().parent`——无论你在 PowerShell 哪个目录敲命令运行脚本，它都能精准找到脚本旁边的配置文件，不受当前工作目录影响！
- **快捷读写**：小文件可直接用 `p.write_text(..., encoding="utf-8")` 与 `p.read_text(encoding="utf-8")`，内部自动帮你打开并安全关闭文件。

### 2.2 Windows 11 读写文件的三条“保命铁律”

1. **铁律 1：必须用 `with` 上下文管理器打开文件**  
   文件打开后会占用操作系统的**文件句柄（File Handle，操作系统分配给程序用来操作某个文件的限量通行证）**。用 `with path.open(...) as f:`，哪怕代码块中途抛异常退出，Python 也会 100% 自动关闭文件（`with` 的底层机制我们将在 `M03-L03` 深入拆解）。
2. **铁律 2：文本读写永远显式写 `encoding="utf-8"`**  
   Linux/macOS 默认编码是 UTF-8，但中文 Windows 11 的历史默认编码常为 `GBK (cp936)`！不写 `encoding="utf-8"`，你在本机写出的中文文件放到 Docker 容器里读就会乱码或直接抛出 `UnicodeDecodeError`。
3. **铁律 3：在 Windows 上读写 CSV 必须写 `newline=""`**  
   **CSV（Comma-Separated Values，逗号分隔值，最常见的表格纯文本格式）**标准库 `csv.writer` 自己会写入 `\r\n` 换行符；如果 `open()` 没传 `newline=""`，Windows 文本模式还会把 `\n` 再翻译一次成 `\r\n`，结果变成 `\r\r\n`——打开一看**每两行之间多出一行大空行**！加上 `newline=""` 就能彻底免疫。

### 2.3 Demo 1 实战：`pathlib` 路径与 JSON / CSV 读写

查看配套脚本 `demos/M02/L06/pathlib_io_demo.py` 完整源码：

```python
# 文件路径：demos/M02/L06/pathlib_io_demo.py
"""
M02-L06 Demo 1：pathlib 跨平台路径与 JSON / CSV 安全读写（Windows 11 避坑版）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L06\\pathlib_io_demo.py
"""

from __future__ import annotations

import csv
import json
import tempfile
from pathlib import Path


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


def demo_pathlib_basics() -> None:
    section("实验 1：pathlib.Path 跨平台路径拼接与常用属性")

    # __file__ 是当前脚本的路径；resolve() 将其转为不含 .. 的标准绝对路径
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent

    # 用 "/" 运算符拼接路径：Windows 自动转成 "\"，Linux/Docker 自动用 "/"，彻底告别手拼反斜杠！
    virtual_config = script_dir / "config" / "app.json"

    print("当前脚本绝对路径 :", script_path)
    print("脚本所在目录     :", script_dir)
    print("文件名 (name)    :", script_path.name)
    print("纯文件名 (stem)  :", script_path.stem)
    print("后缀名 (suffix)  :", script_path.suffix)
    print("拼接出的配置路径 :", virtual_config)
    assert script_path.exists()
    assert script_path.suffix == ".py"


def demo_json_and_csv_io() -> None:
    section("实验 2：JSON 与 CSV 读写（强制 UTF-8 + Windows CSV newline='' 铁律）")

    # 使用 TemporaryDirectory 创建独立临时沙盒目录，with 结束自动清理，不污染工作区
    with tempfile.TemporaryDirectory(prefix="m02_l06_io_") as tmp_dir:
        base = Path(tmp_dir)
        data_dir = base / "exports"
        # parents=True 自动补齐中间缺失目录；exist_ok=True 目录已存在时不报错
        data_dir.mkdir(parents=True, exist_ok=True)

        # --- 1) JSON 写入与读取 ---
        report = {
            "service": "order-api",
            "region": "华东一区",
            "total_orders": 2,
            "items": [
                {"order_id": "ORD-001", "user": "张三", "amount": "199.50"},
                {"order_id": "ORD-002", "user": "李四", "amount": "89.00"},
            ],
        }
        json_file = data_dir / "report.json"

        # ensure_ascii=False 让中文直接可读（而不是 \u534e\u4e1c）；indent=2 美化缩进
        json_text = json.dumps(report, ensure_ascii=False, indent=2)
        json_file.write_text(json_text, encoding="utf-8")

        loaded_report = json.loads(json_file.read_text(encoding="utf-8"))
        print("JSON 文件路径 :", json_file)
        print("JSON 读回验证 :", loaded_report["region"], "| 订单数:", loaded_report["total_orders"])
        assert loaded_report == report

        # --- 2) CSV 写入与读取（Windows 必写 newline="" 防隔行空行！） ---
        csv_file = data_dir / "orders.csv"
        fieldnames = ["order_id", "user", "amount"]

        with csv_file.open(mode="w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(report["items"])

        # 验证原始文本行没有多余空行
        raw_lines = csv_file.read_text(encoding="utf-8").splitlines()
        print("CSV 原始行内容:", raw_lines)
        assert len(raw_lines) == 3  # 1 行表头 + 2 行数据

        with csv_file.open(mode="r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        print("CSV DictReader 读回:", rows)
        assert rows == report["items"]

    print("临时沙盒目录已自动清理，工作区保持 100% 干净！")


if __name__ == "__main__":
    demo_pathlib_basics()
    demo_json_and_csv_io()
    print("\n[OK] Demo 1 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M02\L06\pathlib_io_demo.py
```

**预期终端输出**（临时目录随机后缀 `m02_l06_io_xxxx` 每次运行都会不同）：

```text
==================================================================
  实验 1：pathlib.Path 跨平台路径拼接与常用属性
==================================================================
当前脚本绝对路径 : E:\workspace\pythonExpert\demos\M02\L06\pathlib_io_demo.py
脚本所在目录     : E:\workspace\pythonExpert\demos\M02\L06
文件名 (name)    : pathlib_io_demo.py
纯文件名 (stem)  : pathlib_io_demo
后缀名 (suffix)  : .py
拼接出的配置路径 : E:\workspace\pythonExpert\demos\M02\L06\config\app.json

==================================================================
  实验 2：JSON 与 CSV 读写（强制 UTF-8 + Windows CSV newline='' 铁律）
==================================================================
JSON 文件路径 : C:\Users\Upsil\AppData\Local\Temp\m02_l06_io_h1xspik8\exports\report.json
JSON 读回验证 : 华东一区 | 订单数: 2
CSV 原始行内容: ['order_id,user,amount', 'ORD-001,张三,199.50', 'ORD-002,李四,89.00']
CSV DictReader 读回: [{'order_id': 'ORD-001', 'user': '张三', 'amount': '199.50'}, {'order_id': 'ORD-002', 'user': '李四', 'amount': '89.00'}]
临时沙盒目录已自动清理，工作区保持 100% 干净！

[OK] Demo 1 全部实验与断言通过！
```

> **代码细节顺手科普（拒绝黑盒）**：
> 1. **`json.dumps` vs `json.loads`**：带 `s` 的是操作 **string（字符串）**——`dumps`（dump string）把 Python 字典**序列化（把内存里的 Python 数据结构转成可存盘或跨网络传输的文本字符串）**成 JSON 字符串，`loads`（load string）把 JSON 字符串**反序列化（把文本字符串还原回内存里的 Python 对象）**回 Python 字典；不带 `s` 的 `json.dump(obj, f)` / `json.load(f)` 则是直接读写已打开的文件对象。
> 2. **`tempfile.TemporaryDirectory`**：Python 标准库提供的临时目录工具，会在系统 `Temp` 目录里建一个随机命名的空文件夹，离开 `with` 块时自动彻底删掉，写自动化测试和演练脚本时超级好用！

---

## 3. 核心难点 1：异常治理体系与根因链保留（L2）

### 3.1 `try / except / else / finally` 四段式精确语义

很多初学者只用 `try` 和 `except`，把 50 行代码全塞进 `try:` 里——这是极其危险的坏习惯，因为你很容易不小心把后面不相干代码的 Bug 也误吞掉了！

工业级写法的原则是：**`try` 块越短越精准越好（只包住可能抛预期异常的那 1~2 行）**，配合完整的四段式语义：

```mermaid
flowchart TD
    TRY["1. try 块\n仅放可能抛特定异常的最小代码"] -->|抛出了匹配的异常| EXC["2. except 块\n精准捕获、转译或记录日志"]
    TRY -->|完全无异常| ELSE["3. else 块\n仅在 try 成功时执行的后续业务"]
    EXC --> FIN["4. finally 块\n无论成功/失败/return 必定执行的清理"]
    ELSE --> FIN
```

> **高危暗坑提示：永远不要在 `finally` 块里写 `return`！**  
> 如果你在 `finally` 里写了 `return`，它会**强行覆盖** `try`/`else` 里原本要返回的值，甚至会**静默吞掉 `try` 里尚未捕获的严重异常**！`finally` 的唯一职责是释放资源（关连接、解锁、删临时文件）。

### 3.2 资深后端的 4 条异常治理铁律

1. **绝不吞异常（严禁裸 `except:` 或 `except Exception: pass`）**：
   - 裸 `except:` 甚至连你按 `Ctrl+C` 触发的 `KeyboardInterrupt` 都会拦截，导致程序关都关不掉！
   - `except Exception: pass` 更致命：它把严重的配置错误、数据库连接断开、数据损坏静默伪装成“一切正常”，把本该秒级暴露的 Bug 拖成午夜雪崩事故。
2. **精准捕获 + 分层自定义业务异常**：
   - 在项目里建一个统一基类 `class AppError(Exception):`（携带人类可读的 `message` 和机器可识别的 `error_code`），再按业务领域派生极浅（1 层）的子类，例如 `ConfigLoadError`、`InvalidOrderAmountError`。
   - 到了 `M05-L05`（FastAPI 全局异常治理）时，你只要在最外层写一个全局拦截器捕获 `AppError`，就能自动把所有业务错误转成标准 HTTP JSON 响应，而把未知的系统 Bug 转成 **HTTP 500（服务器内部错误）** 告警！
3. **异常转译必须带 `from err`（保留完整异常链）**：
   - 当底层抛出 `json.JSONDecodeError` 时，你在业务层把它转译成更好懂的 `ConfigLoadError`，**千万别只写 `raise ConfigLoadError(...)`**，必须写成：
     ```python
     raise ConfigLoadError("加载服务超时配置失败") from err
     ```
   - 这样 Python 会把原始底层异常对象原封不动地挂在新异常的 **`__cause__`（直接原因属性）**上，并在报错堆栈（**Traceback，记录报错瞬间的完整函数调用链路清单**）里清清楚楚印出 `"The above exception was the direct cause of the following exception"`，让你一眼看到根因在 JSON 第 1 行第 22 列！
4. **只捕获你能处理或要转译的异常，处理不了就让它冒泡（Bubble Up）**：
   - 如果底层工具函数不知道该怎么向用户报错，不要瞎 `try/except` 打印一句就返回 `None`——让异常自然向上抛给有能力做决策的调用层（或 Web 框架全局处理器）去统一处理！

### 3.3 Demo 2 实战：四段式轨迹、吞异常灾难与 `raise ... from err` 异常链

查看配套脚本 `demos/M02/L06/exception_chaining.py` 完整源码：

```python
# 文件路径：demos/M02/L06/exception_chaining.py
"""
M02-L06 Demo 2（核心 L2）：异常体系、绝不吞异常与异常链（raise ... from e）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L06\\exception_chaining.py
"""

from __future__ import annotations

import json
import traceback


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 1. 工业级自定义业务异常体系（浅层继承 Exception + 携带业务错误码）
# ---------------------------------------------------------------------------
class AppError(Exception):
    """项目统一业务异常基类：所有可预期的业务错误都继承自它。"""

    def __init__(self, message: str, *, error_code: str = "APP_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code


class ConfigLoadError(AppError):
    """配置文件读取或解析失败。"""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="CONFIG_LOAD_FAILED")


class InvalidOrderAmountError(AppError):
    """订单金额不合法（业务校验失败）。"""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="INVALID_ORDER_AMOUNT")


# ---------------------------------------------------------------------------
# 实验 1：try / except / else / finally 四段式完整执行流
# ---------------------------------------------------------------------------
def parse_positive_int(raw: str) -> int:
    print(f"  -> 尝试解析输入: {raw!r}")
    try:
        value = int(raw)
    except ValueError as err:
        print(f"     [except ] 转换失败: {err}")
        raise InvalidOrderAmountError(f"输入 {raw!r} 不是合法整数") from err
    else:
        # 只有 try 块“完全没有抛异常”时才执行 else！
        print(f"     [else   ] 解析成功，进入业务校验: value={value}")
        if value <= 0:
            raise InvalidOrderAmountError(f"金额必须大于 0，收到: {value}")
        return value
    finally:
        # 无论成功还是抛异常，finally 永远执行（常用于释放锁、关闭连接等兜底清理）
        print("     [finally] 清理阶段必定执行")


def demo_try_except_else_finally() -> None:
    section("实验 1：try / except / else / finally 四段式执行轨迹")

    ok = parse_positive_int("42")
    print("  正常返回值:", ok)
    assert ok == 42

    for bad_input in ("abc", "-5"):
        try:
            parse_positive_int(bad_input)
        except InvalidOrderAmountError as err:
            print(f"  调用方捕获业务异常 -> code={err.error_code}, msg={err.message}")


# ---------------------------------------------------------------------------
# 实验 2（反面教材）：吞异常（except Exception: pass）的线上灾难
# ---------------------------------------------------------------------------
def load_timeout_swallow_buggy(raw_json: str) -> int:
    """
    极其危险的写法：
    把所有异常默默吞掉并返回默认值，导致配置 JSON 写坏了整整一个月没人知道！
    """
    try:
        data = json.loads(raw_json)
        return int(data["timeout_seconds"])
    except Exception:  # noqa: BLE001
        pass  # 致命恶习：既不打日志也不上报，把真实事故藏得严严实实！
    return 30


def demo_swallowing_exception_disaster() -> None:
    section("实验 2（反面教材）：吞异常如何把严重配置故障伪装成“一切正常”")

    broken_json = '{"timeout_seconds": 5'  # 故意少写一个右大括号，JSON 语法已损坏！
    timeout = load_timeout_swallow_buggy(broken_json)
    print("配置 JSON 已彻底损坏，但吞异常代码竟静默返回:", timeout)
    print("后果：服务带着错误的 30 秒超时跑上生产，直到雪崩才发现配置文件早就坏了！")
    assert timeout == 30


# ---------------------------------------------------------------------------
# 实验 3（工业正解）：异常转译 + raise ... from err 保留根因链路
# ---------------------------------------------------------------------------
def load_timeout_clean(raw_json: str) -> int:
    """
    正确做法：
    将底层技术异常（JSONDecodeError / KeyError / ValueError）转译为语义清晰的业务异常，
    同时用 `from err` 把底层根因原封不动地挂在 __cause__ 上，方便排查线上堆栈！
    """
    try:
        data = json.loads(raw_json)
        return int(data["timeout_seconds"])
    except (json.JSONDecodeError, KeyError, ValueError) as err:
        raise ConfigLoadError("加载服务超时配置失败，请检查配置文件格式与字段") from err


def demo_exception_chaining() -> None:
    section("实验 3（工业正解）：raise CustomError(...) from err 保留完整根因链")

    broken_json = '{"timeout_seconds": 5'
    try:
        load_timeout_clean(broken_json)
    except ConfigLoadError as err:
        print(f"业务层收到明确异常 : [{err.error_code}] {err.message}")
        print(f"底层根因 (__cause__): {type(err.__cause__).__name__} -> {err.__cause__}")
        assert isinstance(err.__cause__, json.JSONDecodeError)

        # 打印完整双层堆栈片段，直观看到 "The above exception was the direct cause..."
        formatted = "".join(traceback.format_exception(err))
        print("\n--- 真实异常链堆栈节选 ---")
        for line in formatted.splitlines():
            if (
                "JSONDecodeError" in line
                or "direct cause" in line
                or "ConfigLoadError" in line
            ):
                print(" ", line)


if __name__ == "__main__":
    demo_try_except_else_finally()
    demo_swallowing_exception_disaster()
    demo_exception_chaining()
    print("\n[OK] Demo 2 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M02\L06\exception_chaining.py
```

**预期终端输出**：

```text
==================================================================
  实验 1：try / except / else / finally 四段式执行轨迹
==================================================================
  -> 尝试解析输入: '42'
     [else   ] 解析成功，进入业务校验: value=42
     [finally] 清理阶段必定执行
  正常返回值: 42
  -> 尝试解析输入: 'abc'
     [except ] 转换失败: invalid literal for int() with base 10: 'abc'
     [finally] 清理阶段必定执行
  调用方捕获业务异常 -> code=INVALID_ORDER_AMOUNT, msg=输入 'abc' 不是合法整数
  -> 尝试解析输入: '-5'
     [else   ] 解析成功，进入业务校验: value=-5
     [finally] 清理阶段必定执行
  调用方捕获业务异常 -> code=INVALID_ORDER_AMOUNT, msg=金额必须大于 0，收到: -5

==================================================================
  实验 2（反面教材）：吞异常如何把严重配置故障伪装成“一切正常”
==================================================================
配置 JSON 已彻底损坏，但吞异常代码竟静默返回: 30
后果：服务带着错误的 30 秒超时跑上生产，直到雪崩才发现配置文件早就坏了！

==================================================================
  实验 3（工业正解）：raise CustomError(...) from err 保留完整根因链
==================================================================
业务层收到明确异常 : [CONFIG_LOAD_FAILED] 加载服务超时配置失败，请检查配置文件格式与字段
底层根因 (__cause__): JSONDecodeError -> Expecting ',' delimiter: line 1 column 22 (char 21)

--- 真实异常链堆栈节选 ---
  json.decoder.JSONDecodeError: Expecting ',' delimiter: line 1 column 22 (char 21)
  The above exception was the direct cause of the following exception:
      raise ConfigLoadError("加载服务超时配置失败，请检查配置文件格式与字段") from err
  ConfigLoadError: 加载服务超时配置失败，请检查配置文件格式与字段

[OK] Demo 2 全部实验与断言通过！
```

> **代码细节顺手科普**：
> 1. **`# noqa: BLE001`**：给 `ruff` 静态检查器的豁免注释（`BLE001` 代表“盲目捕获宽泛的 `Exception`”——工业代码检查器会自动帮你抓出这类坏味道！）。
> 2. **`except (json.JSONDecodeError, KeyError, ValueError) as err:`**：用**元组**把多种可预期的异常打包在一起统一捕获，同时绝不误伤 `MemoryError`、`TypeError` 等意外程序 Bug！
> 3. **`traceback.format_exception(err)`**：`traceback` 是 Python 标准库专门用来提取、格式化错误堆栈文本的工具模块，常用于自定义日志系统打印完整故障链路。

---

## 4. 核心难点 2：模块、包、`__init__.py` 与 `import` 搜索路径（L2）

### 4.1 彻底厘清 4 个核心工程概念

- **模块（Module）**：任意一个 `.py` 文件就是一个模块（例如 `pricing.py`）。
- **包（Package）**：包含多个 `.py` 模块且通常带有 `__init__.py` 文件的文件夹（例如 `mini_shop/`）。
  - **`__init__.py`**：包的入口初始化文件。除了标识这是一个正式包外，还可以把最常用的公开接口导入进来，并用 **`__all__ = ["quote_order"]`（声明该包对外正式暴露的公共接口白名单）**管理导出边界。
  - **`__main__.py`**：包的命令行入口文件。只要包里有它，你就可以直接用 `python -m mini_shop` 把整个包当命令运行（这就是 `python -m pytest`、`python -m uvicorn` 背后的真实原理！）。
- **`sys.path`（模块搜索路径列表，Python 执行 `import xxx` 时按顺序挨个查找目标模块/包的目录名单）**：
  当你写 `import mini_shop` 时，Python 按以下严格顺序找：
  1. **内置模块与已缓存模块（`sys.modules`）**：同一个模块在一次进程运行中只会被加载执行一次，后续 `import` 直接走内存缓存；
  2. **`sys.path[0]`**：如果你用 `python a/b/script.py` 运行，它是 **`script.py` 所在的目录**；如果你用 `python -m ...` 运行，它是**当前终端所在的工作目录**；
  3. **环境变量 `PYTHONPATH`**：你额外指定的源码搜索目录（例如 `src`）；
  4. **Python 标准库与 Conda 虚拟环境的 `site-packages` 目录**（所有 `pip install` 装的第三方包都在这里）。

```mermaid
flowchart LR
    IMP["import mini_shop"] --> M1["1. sys.modules\n内存缓存"]
    M1 -->|未命中| M2["2. sys.path[0]\n脚本目录或当前目录"]
    M2 -->|未找到| M3["3. PYTHONPATH\n环境变量目录"]
    M3 -->|未找到| M4["4. 标准库 与\nsite-packages"]
    M4 -->|全未找到| ERR["抛出\nModuleNotFoundError"]
```
- **绝对导入（Absolute Import）vs 相对导入（Relative Import）**：
  - **绝对导入（工业首选）**：始终从顶级包名写起，例如 `from mini_shop.pricing import calc_discounted_price`，清晰无歧义；
  - **相对导入**：用 `.` 表示当前包、`..` 表示上级包，例如 `from .pricing import calc_discounted_price`（仅限包内部使用，**绝对不能在直接运行的顶层脚本里用**，否则必报 `ImportError: attempted relative import with no known parent package`！）。

### 4.2 为什么工业界统一采用 `src/` 目录布局？

看看我们在 `demos/M02/L06/pkg_import_lab/` 里搭建的标准迷你工程结构（下一节项目 1 `p1_log_inspector` 和后面的项目 2、项目 3 全都采用这一布局！）：

```text
pkg_import_lab/
├── run_import_lab.py          # 演示脚本
└── src/                       # 源码隔离目录（不直接混在项目根目录）
    └── mini_shop/             # 真正的 Python 包
        ├── __init__.py        # 包入口与 __all__ 导出
        ├── __main__.py        # 支持 `python -m mini_shop` 的命令行入口
        ├── pricing.py         # 底层价格计算模块
        └── service.py         # 业务服务模块（绝对导入 mini_shop.pricing）
```

为什么要多套一层 `src/` 而不是把 `mini_shop/` 直接裸露在项目根目录？
- **防“碰巧能跑”假象**：如果包直接放在根目录，你在根目录跑测试时因为 `sys.path[0]` 是当前目录，代码“碰巧”能导入成功，结果打包部署到线上/Docker 后却报 `ModuleNotFoundError`！放在 `src/` 下，强制你用 **`PYTHONPATH=src`** 或 **`pip install -e .`（可编辑安装模式，将项目注册进 Conda 环境的 `site-packages`，改代码实时生效，将在 `M02-L07` 实操）**以完全贴近生产环境的方式导入包！

### 4.3 Demo 3 实战：复现 `ModuleNotFoundError` 与 `src/` 布局正解

先查看 `demos/M02/L06/pkg_import_lab/` 下的全部 5 个源码文件：

```python
# 文件路径：demos/M02/L06/pkg_import_lab/src/mini_shop/pricing.py
"""底层的价格计算模块。"""

from __future__ import annotations

from decimal import Decimal


def calc_discounted_price(unit_price: Decimal, quantity: int, discount: Decimal) -> Decimal:
    if quantity <= 0:
        raise ValueError("商品数量必须大于 0")
    return (unit_price * quantity * discount).quantize(Decimal("0.01"))
```

```python
# 文件路径：demos/M02/L06/pkg_import_lab/src/mini_shop/service.py
"""业务服务模块：演示包内推荐使用绝对导入（也可使用显式相对导入）。"""

from __future__ import annotations

from decimal import Decimal

# 推荐的绝对导入：从顶级包名 mini_shop 开始写，清晰无歧义
from mini_shop.pricing import calc_discounted_price


def quote_order(sku: str, unit_price: Decimal, quantity: int, *, is_vip: bool = False) -> dict[str, str]:
    discount = Decimal("0.85") if is_vip else Decimal("1.00")
    total = calc_discounted_price(unit_price, quantity, discount)
    return {
        "sku": sku,
        "quantity": str(quantity),
        "total": f"{total:.2f} CNY",
    }
```

```python
# 文件路径：demos/M02/L06/pkg_import_lab/src/mini_shop/__init__.py
"""
mini_shop 包的对外入口文件（__init__.py）。

工业惯例：
1. 标识当前目录是一个正式的 Python 包（Regular Package）；
2. 通过 __all__ 显式声明“对外公开的 API”，隐藏内部实现细节。
"""

from __future__ import annotations

from mini_shop.service import quote_order

__all__ = ["quote_order"]
```

```python
# 文件路径：demos/M02/L06/pkg_import_lab/src/mini_shop/__main__.py
"""
mini_shop 包的命令行入口文件（__main__.py）。

当执行 `python -m mini_shop` 时，Python 会自动执行本文件（与 `python -m pytest` 原理相同）。
"""

from __future__ import annotations

from decimal import Decimal

from mini_shop import quote_order


def main() -> None:
    result = quote_order("SKU-DEMO", Decimal("100.00"), 2, is_vip=True)
    print("[python -m mini_shop] 报价示例:", result)


if __name__ == "__main__":
    main()
```

```python
# 文件路径：demos/M02/L06/pkg_import_lab/run_import_lab.py
"""
M02-L06 Demo 3（核心 L2）：模块、包、sys.path 搜索顺序与 ModuleNotFoundError 排错实战

本脚本位于 `demos/M02/L06/pkg_import_lab/`，故意采用工业标准 `src/` 布局：
    pkg_import_lab/
    ├── run_import_lab.py
    └── src/
        └── mini_shop/
            ├── __init__.py
            ├── __main__.py
            ├── pricing.py
            └── service.py

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L06\\pkg_import_lab\\run_import_lab.py
"""

from __future__ import annotations

import importlib
import sys
from decimal import Decimal
from pathlib import Path


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


def demo_sys_path_and_src_layout() -> None:
    section("实验 1：查看 Python 的模块搜索地图（sys.path）")

    lab_root = Path(__file__).resolve().parent
    src_dir = lab_root / "src"

    print("当前脚本目录 (sys.path[0]) :", sys.path[0])
    print("src/ 包目录路径            :", src_dir)
    print("当前 sys.path 前 3 项      :", sys.path[:3])

    section("实验 2：复现经典 ModuleNotFoundError（src/ 尚未加入搜索路径）")

    # 如果环境中刚好没把 src/ 加进 PYTHONPATH，直接 import mini_shop 必然失败
    if str(src_dir) not in sys.path:
        try:
            importlib.import_module("mini_shop")
        except ModuleNotFoundError as err:
            print("成功复现经典报错:", repr(err))
            print("原因：Python 按 sys.path 从头找到尾，没在里面看到 src/ 目录！")

    section("实验 3：将 src/ 加入搜索路径，优雅导入 mini_shop 包")

    # 注意：生产/开发工程中，我们通常通过设置 PYTHONPATH=src 或 `pip install -e .`
    # 来注册 src/ 目录，而不是在业务代码里到处硬写 sys.path.insert！
    # 这里为了单文件自包含演示，临时将 src_dir 插入 sys.path[0]。
    sys.path.insert(0, str(src_dir))
    mini_shop = importlib.import_module("mini_shop")

    print("成功导入模块对象 :", mini_shop)
    print("包的实际文件路径 :", mini_shop.__file__)
    print("包对外公开 API   :", mini_shop.__all__)

    quote = mini_shop.quote_order("SKU-KB-01", Decimal("299.00"), 2, is_vip=True)
    print("调用 quote_order :", quote)
    assert quote == {"sku": "SKU-KB-01", "quantity": "2", "total": "508.30 CNY"}


if __name__ == "__main__":
    demo_sys_path_and_src_layout()
    print("\n[OK] Demo 3 全部实验与断言通过！")
```

#### 步骤 A：运行 `run_import_lab.py` 观察 `sys.path` 机制

```powershell
python .\demos\M02\L06\pkg_import_lab\run_import_lab.py
```

**预期终端输出**（其中 Conda 路径会随你的本地安装位置略有不同）：

```text
==================================================================
  实验 1：查看 Python 的模块搜索地图（sys.path）
==================================================================
当前脚本目录 (sys.path[0]) : E:\workspace\pythonExpert\demos\M02\L06\pkg_import_lab
src/ 包目录路径            : E:\workspace\pythonExpert\demos\M02\L06\pkg_import_lab\src
当前 sys.path 前 3 项      : ['E:\\workspace\\pythonExpert\\demos\\M02\\L06\\pkg_import_lab', '...', '...']

==================================================================
  实验 2：复现经典 ModuleNotFoundError（src/ 尚未加入搜索路径）
==================================================================
成功复现经典报错: ModuleNotFoundError("No module named 'mini_shop'")
原因：Python 按 sys.path 从头找到尾，没在里面看到 src/ 目录！

==================================================================
  实验 3：将 src/ 加入搜索路径，优雅导入 mini_shop 包
==================================================================
成功导入模块对象 : <module 'mini_shop' from 'E:\\workspace\\pythonExpert\\demos\\M02\\L06\\pkg_import_lab\\src\\mini_shop\\__init__.py'>
包的实际文件路径 : E:\workspace\pythonExpert\demos\M02\L06\pkg_import_lab\src\mini_shop\__init__.py
包对外公开 API   : ['quote_order']
调用 quote_order : {'sku': 'SKU-KB-01', 'quantity': '2', 'total': '508.30 CNY'}

[OK] Demo 3 全部实验与断言通过！
```

#### 步骤 B：对比“直接运行包内子文件（必报错）” vs “`PYTHONPATH` + `python -m`（工业正解）”

先试试新手最爱犯的错——直接运行包里面的 `service.py`：

```powershell
python .\demos\M02\L06\pkg_import_lab\src\mini_shop\service.py
```

**预期终端输出（必报错）**：

```text
Traceback (most recent call last):
  File "E:\workspace\pythonExpert\demos\M02\L06\pkg_import_lab\src\mini_shop\service.py", line 8, in <module>
    from mini_shop.pricing import calc_discounted_price
ModuleNotFoundError: No module named 'mini_shop'
```

为什么报错？因为直接运行 `service.py` 时，Python 把 `sys.path[0]` 设成了 `...\src\mini_shop`（包的**里面**），它往里找自然找不到名为 `mini_shop` 的顶层包！

现在用 PowerShell 临时设置 `PYTHONPATH` 并通过 **`python -m mini_shop`** 运行（用完顺手清除临时环境变量）：

```powershell
$env:PYTHONPATH = ".\demos\M02\L06\pkg_import_lab\src"
python -m mini_shop
Remove-Item Env:PYTHONPATH
```

**预期终端输出**：

```text
[python -m mini_shop] 报价示例: {'sku': 'SKU-DEMO', 'quantity': '2', 'total': '170.00 CNY'}
```

> **代码细节顺手科普**：
> 1. **`importlib.import_module("mini_shop")`**：Python 标准库提供的“以编程方式动态导入模块”函数，效果等价于 `import mini_shop`，方便我们在 Demo 里用 `try/except` 演示导入失败后再动态导入。
> 2. **为什么 PowerShell 用 `$env:PYTHONPATH = "..."` 而不是网上的 `export PYTHONPATH=...`？**  
>    `export` 是 Linux/macOS Bash 语法；在 Windows 11 PowerShell 中设置当前会话临时环境变量的正确语法是 `$env:变量名 = "值"`，清理则用 `Remove-Item Env:变量名`！

---

## 5. Windows 11 常见报错与排错指南（踩坑清单）

| 序号 | 典型报错或诡异现象 | 根因剖析 | 正确修复方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | `UnicodeDecodeError: 'gbk' codec can't decode byte ...` | 中文 Windows 11 默认使用 GBK 编码打开文本文件，而你的 JSON/CSV/日志文件实际是 UTF-8 编码。 | 所有 `open()`、`read_text()`、`write_text()` 一律显式传入 **`encoding="utf-8"`**！ |
| **坑 2** | Windows 下用 `csv.writer` 写出的 CSV 文件打开后**隔一行空一行** | `open()` 没传 `newline=""`，导致 `\r\n` 被 Windows 文本模式二次转换成了 `\r\r\n`。 | 读写 CSV 时 `open()` 固定写成 `open(..., encoding="utf-8", newline="")`。 |
| **坑 3** | `SyntaxWarning: invalid escape sequence '\d'` 或路径找不到文件 | 用普通字符串手拼 Windows 路径（如 `"E:\data\new\test.txt"`），反斜杠被当成了转义符。 | 彻底改用 **`pathlib.Path`**（用 `/` 拼接），或在万不得已写正则/字符串路径时加原始字符串前缀 `r"E:\data\new\test.txt"`。 |
| **坑 4** | `AttributeError: module 'json' has no attribute 'loads'`（或 `logging`、`email`、`random` 等标准库突然失灵） | **遮蔽标准库惨案**：你在当前目录下建了一个名叫 `json.py` 的练习文件！因为 `sys.path[0]`（当前目录）排在标准库前面，Python 把你自己的 `json.py` 当成了标准库！ | **严禁**把自己的脚本或目录命名为标准库同名（如 `json.py`、`csv.py`、`http.py`、`test.py`、`logging.py`）；改名并删掉同目录下的 `__pycache__/` 即可恢复！ |
| **坑 5** | `ModuleNotFoundError: No module named 'xxx'` | ① 直接运行了包里面的子文件；② `src/` 目录未注册进 `PYTHONPATH` 或未执行 `pip install -e .`；③ 忘了激活正确的 `pyexpert` Conda 环境。 | 第一步打印 `import sys; print(sys.path)` 对照排查；统一在项目根目录用 `python -m 包名` 运行，或通过 `pip install -e .` 安装项目包。 |

---

## 6. 分层练习与自测验收闭环

### 6.1 基础巩固题（3 题）

**题 1（概念与异常轨迹判断）**：  
观察下面函数，分别传入 `"10"`、`"0"`、`"abc"` 时，依次会打印哪几行日志？最终返回或抛出什么？

```python
def divide_100(raw: str) -> float:
    try:
        num = int(raw)
        res = 100 / num
    except ValueError:
        print("A: 非法数字")
        return -1.0
    except ZeroDivisionError:
        print("B: 不能除以 0")
        return 0.0
    else:
        print("C: 计算成功")
        return res
    finally:
        print("D: 结束清理")
```

**题 2（PowerShell 实操排错体验）**：  
在 Windows 11 PowerShell 中，不使用 `run_import_lab.py`，直接通过设置 `$env:PYTHONPATH` 与 `python -c` 一行命令调用 `mini_shop.quote_order("SKU-99", Decimal("50.00"), 3)` 并打印结果，执行完后清除 `$env:PYTHONPATH`。

**题 3（动手编码：`pathlib` + JSON 安全配置加载器）**：  
编写一个函数 `load_json_config(path: Path) -> dict[str, object]`：
1. 若文件不存在，抛出自定义异常 `ConfigNotFoundError`（继承自 `AppError`）；
2. 若文件存在但 JSON 格式损坏，捕获 `json.JSONDecodeError`，用 `raise ConfigFormatError(...) from err` 转译并保留根因链；
3. 若解析结果不是字典（例如文件内容是个 JSON 数组 `[1, 2, 3]`），抛出 `ConfigFormatError("配置根节点必须是 JSON 对象")`。

---

### 6.2 进阶实战题（2 题）

**题 4（真实场景实战：带脏行容错的 CSV 订单汇总器）**：  
某运营每天会导出一份 `orders.csv`（列为 `order_id,amount`），但偶尔会有 1~2 行数据缺失金额或金额写成 `"N/A"`。如果遇到坏行直接让整个脚本崩溃体验太差，如果写 `except Exception: pass` 又会导致漏算金额没人知道！
请设计一个函数 `summarize_orders_csv(csv_path: Path) -> tuple[Decimal, list[str]]`：
- 用 `pathlib` + `csv.DictReader` + `encoding="utf-8"` + `newline=""` 读取文件；
- 对每一行精准捕获 `(ValueError, InvalidOperation, KeyError)`（其中 `InvalidOperation` 来自 `decimal` 模块，是传入 `"N/A"` 等非法文本给 `Decimal(...)` 时抛出的专属异常），**既不让整批任务崩溃，也绝不吞异常**——把出问题的行号、原始内容与错误原因记录进 `errors: list[str]` 错误报告列表；
- 最终返回 `(有效订单总金额, 错误详情列表)`，实现“**局部容错 + 显式可观测上报**”的工业级批处理范式！

**题 5（深度排障：为什么 `a.py` 导入 `b.py`、`b.py` 又导入 `a.py` 会爆 `ImportError`？）**：  
这种现象叫**循环导入（Circular Import）**。假设你的项目中 `order.py` 顶部写了 `from user import get_user`，而 `user.py` 顶部又写了 `from order import get_orders`：
1. 结合“模块加载时按顺序从上到下执行并注册进 `sys.modules`”的原理，推演为什么会触发 `ImportError: cannot import name ... from partially initialized module`？
2. 在工程架构上，最根本、最优雅的破解方法是什么（而不是把 `import` 藏到函数里面凑合）？

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- 传入 **`"10"`**：依次打印 `C: 计算成功` → `D: 结束清理`，返回 `10.0`（即使 `else` 里写了 `return`，`finally` 依然会在真正返回前执行！）。
- 传入 **`"0"`**：依次打印 `B: 不能除以 0` → `D: 结束清理`，返回 `0.0`。
- 传入 **`"abc"`**：依次打印 `A: 非法数字` → `D: 结束清理`，返回 `-1.0`。

#### 题 2 参考答案
在 Windows 11 PowerShell 中依次执行：
```powershell
$env:PYTHONPATH = ".\demos\M02\L06\pkg_import_lab\src"
python -c "from decimal import Decimal; from mini_shop import quote_order; print(quote_order('SKU-99', Decimal('50.00'), 3))"
Remove-Item Env:PYTHONPATH
```
**预期输出**：
```text
{'sku': 'SKU-99', 'quantity': '3', 'total': '150.00 CNY'}
```

#### 题 3 参考答案
```python
from __future__ import annotations

import json
from pathlib import Path


class AppError(Exception):
    pass


class ConfigNotFoundError(AppError):
    pass


class ConfigFormatError(AppError):
    pass


def load_json_config(path: Path) -> dict[str, object]:
    if not path.exists():
        raise ConfigNotFoundError(f"配置文件不存在: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise ConfigFormatError(f"配置文件 JSON 格式损坏: {path}") from err
    if not isinstance(data, dict):
        raise ConfigFormatError("配置根节点必须是 JSON 对象")
    return data
```

#### 题 4 参考答案
```python
from __future__ import annotations

import csv
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path


def summarize_orders_csv(csv_path: Path) -> tuple[Decimal, list[str]]:
    total = Decimal("0.00")
    errors: list[str] = []

    with csv_path.open(mode="r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        # start=2 因为第 1 行是表头，数据从第 2 行开始
        for line_no, row in enumerate(reader, start=2):
            raw_amount = (row.get("amount") or "").strip()
            try:
                if not raw_amount:
                    raise ValueError("金额字段为空")
                amount = Decimal(raw_amount)
                if amount < Decimal("0.00"):
                    raise ValueError(f"金额不能为负数: {amount}")
            except (ValueError, InvalidOperation) as err:
                errors.append(f"第 {line_no} 行解析失败 (row={row}): {err}")
            else:
                total += amount

    return total, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "orders.csv"
        p.write_text(
            "order_id,amount\nORD-1,99.50\nORD-2,N/A\nORD-3,50.00\nORD-4,-10\n",
            encoding="utf-8",
        )
        total, errs = summarize_orders_csv(p)
        print("汇总金额:", total)
        print("错误报告:", errs)
        assert total == Decimal("149.50")
        assert len(errs) == 2
```

#### 题 5 参考答案
1. **底层推演**：
   - Python 开始导入 `order.py`，先在 `sys.modules` 里建一个空壳模块对象，然后从第 1 行往下执行；
   - 第 1 行遇到 `from user import get_user`，于是暂停执行 `order.py`（此时 `order.py` 下面的 `def get_orders` **还没定义**！），转去加载 `user.py`；
   - `user.py` 第 1 行遇到 `from order import get_orders`，Python 查 `sys.modules` 发现 `order` 已经在里面了（半成品空壳），试图从中取 `get_orders` 却根本找不到，于是立刻炸出 `ImportError: cannot import name 'get_orders' from partially initialized module 'order'`！
2. **工程架构根本解法（打破环形依赖，变成单向有向无环图 DAG——依赖箭头只能单向流动、绝不首尾相接形成死循环的结构）**：
   - **抽取公共底层模块**：把 `order.py` 和 `user.py` 共同依赖的数据模型/类型抽到更底层的 `models.py` 中，让上层单向依赖下层；
   - **或引入更高层协调服务**：让 `checkout_service.py` 同时导入 `order.py` 与 `user.py` 来协调两者，彻底消除底层模块之间的互相导入！

</details>

---

### 6.4 本节自测验收清单（DoD）

完成以下全部 5 项打勾，即可进入 M02 阶段的收官实战单元 `M02-L07`（类型注解、Ruff、pytest 与启动项目 1 `P1-log-inspector`）：

- [ ] 已在 Windows 11 PowerShell 下完整跑通 `pathlib_io_demo.py`、`exception_chaining.py`、`run_import_lab.py` 及 `python -m mini_shop` 命令。
- [ ] 能脱口说出 Windows 11 读写文本和 CSV 的三条铁律（`with`、`encoding="utf-8"`、`newline=""`）。
- [ ] 能用自己的话解释为什么绝不能写 `except Exception: pass`，以及 `raise CustomError(...) from err` 的 `__cause__` 价值。
- [ ] 能解释 `sys.path` 的搜索顺序、为什么直接运行包内子文件会报 `ModuleNotFoundError`，以及为什么不要把脚本命名为 `json.py`。
- [ ] 已独立完成至少 2 道基础题 + 1 道进阶实战题（强烈推荐亲手敲一遍题 4 的“局部容错 + 错误显式上报”CSV 汇总器，它正是下一节 P1 日志分析工具的核心思路！）。

# M02-L07｜工程化起手式：类型注解、Ruff 规范与 pytest 测试（+ 启动项目 1 基础版）

> **所属阶段**：M02 Python 核心语法与工程化编程思维（第 7 / 7 单元｜**阶段收官 & P1 启动**）  
> **前置依赖**：`M02-L01 ~ M02-L06`（已完整掌握 Python 核心语法、容器、函数、OOP、`@dataclass`、异常治理与 `src/` 包结构）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12）+ VS Code  
> **配套文件**：
> - `demos/M02/L07/pytest_patterns/typing_and_lint_lab.py`（L2 Demo 1：现代 Type Hints 全景、`str | None` 类型收窄、`TypedDict`、`Literal` 与 `mypy` 静态抓虫）
> - `demos/M02/L07/pytest_patterns/log_line_parser.py` & `test_log_line_parser.py`（L2 核心 Demo 2：`pytest` 四大核心模式——Fixture、参数化边界测试、异常断言、`monkeypatch` 与“故意埋雷防回归”实验）
> - **`projects/p1_log_inspector/`**（**项目 1 基础版完整工程**：`pyproject.toml` + `environment.yml` + `src/log_inspector/` + `tests/` + `sample_logs/sample_access.log`）

---

## 0. 本节学习导航与知识点难度分析

恭喜你走到 **M02 阶段的收官里程碑**！学完前 6 节，你已经能用 Python 写出结构清晰、逻辑严谨的业务代码。但“**能写出来**”和“**敢部署到线上且半年后依然敢大改重构**”之间，还隔着一道巨大的工程分水岭——**工程化质量保障三板斧**：

1. **类型注解（Type Hints） + `mypy`**：不用运行代码，在写完的 0.5 秒内提前抓出 `NoneType has no attribute ...`、参数传错类型等低级事故；
2. **`ruff`（超高速代码规范检查与自动格式化器）**：用 Rust 编写，毫秒级一站式替代传统的 Flake8 + Black + isort，自动消灭未用变量、乱序导入、可变默认参数与风格分歧；
3. **`pytest`（Python 工业界绝对标准的自动化测试框架）**：为你搭建一张“**重构安全网**”——以后在 M03 把项目 1 改造成流式生成器与多进程引擎时，只要 `pytest` 全绿，你就敢拍胸脯保证功能没有改坏！

本节学完后，我们将立刻把 M02 全阶段所学熔于一炉，正式启动并验收你的第一个可写进简历的工业级命令行工程——**项目 1：`P1-log-inspector`（访问日志分析与异常诊断引擎·基础版）**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| `ruff` 格式化与静态规范检查 | `L1` | 分不清**格式化器（Formatter，只管空格/换行/引号等排版美观）**与**静态检查器（Linter，抓潜在 Bug 和坏味道，如未用变量、可变默认参数）**的区别；不知道所有工具规则都可以统一收口在 `pyproject.toml` 里。 |
| **L2 难点 1：现代 Type Hints 与 `mypy` 静态检查** | `L2` | ① 误以为加了类型注解后 Python **运行期**会自动报错拦截错误类型（错！Python 运行期默认忽略类型注解，必须靠 `mypy` 在**运行前静态扫描**，或靠后面 FastAPI/Pydantic 做运行期校验）；② 遇到 `str \| None` 不理解为什么直接写 `.strip()` 会被 `mypy` 报红（需要用 `if x is None:` 做**类型收窄**）；③ 在网上看到老教材还在教 `from typing import List, Dict, Optional`，不知道 Python 3.12 已经直接原生支持更清爽的 `list[str]`、`str \| None`。 |
| **L2 难点 2：`pytest` 单元测试、Fixture、参数化与 Mock** | `L2` | ① 觉得“我自己手动跑一遍 `print` 看一眼不就行了吗，干嘛还要写测试代码？”（没经历过改一行代码导致 3 个老功能悄悄崩坏的惨痛教训）；② 写测试时把一堆用例塞进一个 `for` 循环，结果第 2 个挂了后面 8 个全不跑，不懂 `@pytest.mark.parametrize` 独立报告每个用例的威力；③ 测试直接读写真实环境变量或固定路径，导致测试用例之间互相污染。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（L2）：现代 Type Hints 与 `mypy` 静态检查** | **登机前的安检 X 光机**：等到飞机上天（代码上线运行）才发现漏带证件或装错行李就晚了；`mypy` 像安检机，不用起飞就能把 `None` 空指针、字典少字段全部照出来。 | `demos/M02/L07/pytest_patterns/typing_and_lint_lab.py` | 正常运行全部断言通过；使用 `mypy` 检查零报错，且直观理解 `str \| None` 必须先判空收窄与 `TypedDict` 对字典键的静态护航。 | Python 动态运行时与静态类型检查（Gradual Typing，渐进式类型系统）的解耦设计；类型收窄机制。 |
| **Demo 2（核心 L2）：`pytest` 参数化、Fixture 与防回归测试** | **汽车出厂碰撞测试台**：每换一颗螺丝（重构代码），不用靠人眼猜安不安全，把车推上自动化测试台跑 20 项标准撞击（正常/空行/畸形/超时/负阈值），全绿才准出厂！ | `demos/M02/L07/pytest_patterns/test_log_line_parser.py` | 12 条独立测试用例全部 `PASSED`；故意在 `log_line_parser.py` 里注入一个小 Bug，重跑 `pytest` 瞬间标红精准指出失败输入与行号。 | 自动化测试金字塔底座（单元测试）；`@pytest.mark.parametrize` 用例隔离；`monkeypatch` 与 `tmp_path` 打造零副作用测试。 |
| **项目 1 启动（M02 毕业大考）：`P1-log-inspector` 基础版** | **运维急诊室体检仪**：把杂乱的原始访问日志喂进去，1 秒输出总请求数、错误率、P95/P99 尾延迟、Top-N 慢接口与异常 IP 诊断书（Markdown / JSON）。 | `projects/p1_log_inspector/`（完整 `src/` 工程 + `tests/`） | `python -m log_inspector` 精准输出结构化诊断报告；`ruff check .` 零警告、`mypy src tests` 零报错、`pytest --cov` 覆盖率 > 90% 全绿！ | 现代 Python 项目标准打包配置（`pyproject.toml` + `src/` 布局 + `pip install -e .`）与纯函数分层架构。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标 / M02 阶段毕业 Gate）
1. **写出地道现代 Type Hints**：熟练使用 `list[str]`、`str | None`、`Literal`、`TypedDict`、`Callable`、`Protocol`，并理解 `mypy` 静态检查的价值。
2. **养成“三板斧”工程肌肉记忆**：每次写完代码都能熟练执行 `ruff check` + `ruff format` + `mypy` + `pytest`，把低级错误消灭在提交 Git 之前。
3. **独立驾驭项目 1 基础版**：成功在本地安装、运行并测试 `projects/p1_log_inspector/`，满足 M02 阶段毕业标准（`ruff` 零警告、`mypy` 通过、`pytest` 覆盖率 ≥ 80%）。

---

## 1. 环境准备：激活 `pyexpert` 并确认三板斧工具

打开 Windows 11 PowerShell，进入工作区根目录并激活 `pyexpert` 环境（如果此前尚未创建 `pyexpert` 环境，请先执行 `conda env create -f .\env\environment.base.yml`）：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
python --version
ruff --version
mypy --version
pytest --version
```

**预期终端输出**（具体小版本号可能略新，均可正常使用）：

```text
(pyexpert) PS E:\workspace\pythonExpert> python --version
Python 3.12.x
ruff 0.8.x
mypy 1.13.x (compiled: yes)
pytest 8.3.x
```

> **提示**：如果你还想体验“测试覆盖率报告”，项目 1 的 `projects/p1_log_inspector/environment.yml` 已包含 `pytest-cov`；在 `pyexpert` 环境中也可执行一次 `pip install pytest-cov` 补齐。

---

## 2. 现代 Type Hints 与 `mypy` 静态类型检查（L2）

### 2.1 为什么动态语言 Python 越来越强调 Type Hints？

在 `M02-L01` 我们学过 Python 是**动态强类型**语言。但当项目超过 5,000 行代码、由 5 个工程师协作维护时，不写类型注解的代码简直是噩梦——看到 `def process(data, cfg):`，你根本不知道 `data` 是字典、列表还是 `None`，IDE 也无法给出精准代码补全！

于是现代 Python（3.10 ~ 3.12+）全面拥抱**类型注解（Type Hints，给变量、函数参数与返回值标明预期数据类型的语法标签）**，搭配**静态类型检查器（Static Type Checker，在不运行程序的前提下，像编译器一样扫描源码并提前揪出类型不匹配与空指针风险的工具，Python 生态事实标准为 `mypy`）**：

| 常见需求 | 现代 Python 3.12 标准写法（推荐） | 过时老写法（仅作看懂旧代码用） |
| :--- | :--- | :--- |
| 字符串列表 | `list[str]` | `typing.List[str]` |
| 键为字符串、值为整数的字典 | `dict[str, int]` | `typing.Dict[str, int]` |
| 可为空的字符串（联合类型） | `str \| None` | `typing.Optional[str]` |
| 只能取有限几个固定字符串 | `Literal["INFO", "WARN", "ERROR"]` | 只能靠注释口头约定 |
| 固定字段结构的字典（如 JSON） | `class ServiceHealth(TypedDict): ...` | `dict[str, Any]`（失去所有提示） |
| 函数作为参数 | `collections.abc.Callable[[int], str]` | `typing.Callable[[int], str]` |

> **关键认知澄清**：  
> Python 解释器在**运行期**并不会因为你写了 `def add(a: int, b: int) -> int:` 就阻止别人传字符串 `add("a", "b")`！类型注解的两大真正价值在于：① **运行前**由 `mypy` 与 VS Code 瞬间标红拦截 Bug；② 在 `M05` 中，**FastAPI 与 Pydantic v2** 会读取你的类型注解，自动完成 HTTP 请求校验与 API 接口文档生成！

### 2.2 Demo 1 实战：现代类型注解与类型收窄（Type Narrowing）

查看配套脚本 `demos/M02/L07/pytest_patterns/typing_and_lint_lab.py` 完整源码：

```python
# 文件路径：demos/M02/L07/pytest_patterns/typing_and_lint_lab.py
"""
M02-L07 Demo 1：现代 Python 3.12 类型注解（Type Hints）全景

演示内容：
  1. 内置泛型容器：list[str]、dict[str, int]、tuple[str, ...]
  2. 联合类型与可空类型：str | None（PEP 604）
  3. 字面量限定：Literal["INFO", "WARN", "ERROR"]
  4. 字典结构契约：TypedDict（给字典加上字段名与类型约束）
  5. 类型收窄（Type Narrowing）：先判 `is None` 再调用字符串方法，避免线上 AttributeError

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L07\\pytest_patterns\\typing_and_lint_lab.py

静态类型检查（需在已安装 mypy 的 pyexpert 环境中运行）：
    mypy .\\demos\\M02\\L07\\pytest_patterns\\typing_and_lint_lab.py
"""

from __future__ import annotations

from typing import Literal, TypedDict

LogLevel = Literal["INFO", "WARN", "ERROR"]


class ServiceHealth(TypedDict):
    """TypedDict：声明一个字典必须包含哪些键、每个键对应什么类型。"""

    service: str
    level: LogLevel
    latency_ms: float
    tags: list[str]


def normalize_user_label(raw_name: str | None) -> str:
    """
    类型收窄（Type Narrowing）标准写法：
    因为参数可能是 None，如果直接写 raw_name.strip().upper()，
    mypy 会在运行前直接报红拦截；先用 `if raw_name is None:` 守卫即可安全收窄为 str。
    """
    if raw_name is None:
        return "ANONYMOUS"
    cleaned = raw_name.strip()
    return cleaned.upper() if cleaned else "ANONYMOUS"


def build_health_payload(
    service: str,
    *,
    latency_ms: float,
    tags: list[str] | None = None,
) -> ServiceHealth:
    if latency_ms >= 1000.0:
        level: LogLevel = "ERROR"
    elif latency_ms >= 300.0:
        level = "WARN"
    else:
        level = "INFO"
    return {
        "service": service,
        "level": level,
        "latency_ms": latency_ms,
        "tags": [] if tags is None else list(tags),
    }


def main() -> None:
    print("=== 1. 类型收窄（str | None）实测 ===")
    print("None       ->", normalize_user_label(None))
    print("'  alice ' ->", normalize_user_label("  alice "))
    assert normalize_user_label(None) == "ANONYMOUS"
    assert normalize_user_label("  alice ") == "ALICE"

    print("\n=== 2. TypedDict + Literal 结构化字典实测 ===")
    ok_health = build_health_payload("order-api", latency_ms=42.5, tags=["cn-east"])
    slow_health = build_health_payload("pay-api", latency_ms=1280.0)
    print("正常服务:", ok_health)
    print("超时服务:", slow_health)
    assert ok_health["level"] == "INFO"
    assert slow_health["level"] == "ERROR"
    print("\n[OK] Demo 1 全部类型注解实验通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行并执行 `mypy` 静态检查：

```powershell
python .\demos\M02\L07\pytest_patterns\typing_and_lint_lab.py
mypy --strict .\demos\M02\L07\pytest_patterns\typing_and_lint_lab.py
```

**预期终端输出**：

```text
=== 1. 类型收窄（str | None）实测 ===
None       -> ANONYMOUS
'  alice ' -> ALICE

=== 2. TypedDict + Literal 结构化字典实测 ===
正常服务: {'service': 'order-api', 'level': 'INFO', 'latency_ms': 42.5, 'tags': ['cn-east']}
超时服务: {'service': 'pay-api', 'level': 'ERROR', 'latency_ms': 1280.0, 'tags': []}

[OK] Demo 1 全部类型注解实验通过！
Success: no issues found in 1 source file
```

> **动手小实验**：试着把 `normalize_user_label` 里的 `if raw_name is None: return "ANONYMOUS"` 暂时注释掉，再跑一次 `mypy --strict`，你会立刻看到它报红拦截：`error: Item "None" of "str | None" has no attribute "strip"`！这就是**类型收窄（Type Narrowing，通过条件判断把宽泛联合类型缩小为具体安全类型）**防线上空指针崩溃的威力！（实验完记得恢复代码）

---

## 3. 代码质量守门员：`ruff` 静态检查与自动格式化（L1）

在团队协作中，最浪费生命的事就是吵“缩进用 2 空格还是 4 空格”、“单引号还是双引号”、“import 怎么排序”。现代 Python 生态已经用 **`ruff`（Rust 编写的超高速一体化静态检查器 Linter + 代码格式化器 Formatter）**彻底终结了争论：

- **查潜在 Bug 和坏味道（Lint）**：`ruff check .`
  - 我们在 `pyproject.toml` 里开启了 6 组黄金规则集：
    - `E`（PEP 8 基础格式错误，如单行过长）
    - `F`（Pyflakes 逻辑错误，如未定义变量、未使用的 `import`）
    - `I`（isort 自动整理 `import` 分组顺序：标准库 → 第三方库 → 本地包）
    - `B`（flake8-bugbear 抓经典深坑！比如 `B006` 自动揪出 `def f(x=[])` 可变默认参数！）
    - `UP`（pyupgrade 提醒你把过时的 `Optional[str]` 升级为现代 `str | None`）
    - `SIM`（flake8-simplify 简化冗余逻辑写法）
- **自动一键修复与排版格式化**：
  - `ruff check --fix .`：自动修复可安全修正的问题（如清理多余 import、自动排好 import 顺序）；
  - `ruff format .`：毫秒级统一全项目缩进、换行、引号与空行风格（等价于旧时代的 Black）。

---

## 4. 核心难点：`pytest` 自动化单元测试四大模式（L2）

### 4.1 为什么资深工程师把单元测试称为“重构的安全网”？

**单元测试（Unit Testing，针对单个函数或类编写自动化验证代码，确保它在正常输入、边界值和异常输入下都严格符合预期）**绝不是“给领导看的额外负担”，它能帮你守住两条底线：
1. **防回归（Regression Prevention）**：今天修复了 Bug A，明天优化性能时不小心把 Bug A 又改回来了——自动化测试能在 0.1 秒内把你拦下来；
2. **倒逼好设计**：如果一个函数很难写单元测试（比如到处读写全局变量、硬编码连线上数据库），那几乎 100% 说明这个函数设计得耦合太重，需要拆成纯函数或用 `Protocol` 解耦！

### 4.2 `pytest` 四大核心武器速览

1. **零样板 `assert` 断言**：函数名以 `test_` 开头、文件名以 `test_` 开头，`pytest` 自动发现；直接写原生 `assert a == b`，失败时自动展开左右两边的真实值差异！
2. **`@pytest.mark.parametrize`（参数化测试）**：用一份测试函数模板，批量喂入 10 组边界输入（空行、纯空格、超大数字、畸形文本、非法状态码），**每一组都是独立测试用例**，一个挂了绝不耽误其他用例报告！
3. **`@pytest.fixture`（测试夹具，用来准备和清理可复用测试前置数据/环境的工厂函数）**：把重复构造测试对象、创建临时文件（内置 `tmp_path` 夹具）抽出来，测试函数只需把夹具名写成参数，`pytest` 自动注入！
4. **`pytest.raises` 与 `monkeypatch`（环境与依赖隔离）**：
   - `with pytest.raises(ValueError, match="不能为负数"):` 精准验证“该报错的时候必须报出正确类型和提示的错”；
   - `monkeypatch` 能在单个用例期间临时篡改环境变量或替换外部函数，用例结束自动还原，绝不污染全局环境！

### 4.3 Demo 2 实战：日志行解析器与 `pytest` 测试套件

查看被测模块 `demos/M02/L07/pytest_patterns/log_line_parser.py` 完整源码：

```python
# 文件路径：demos/M02/L07/pytest_patterns/log_line_parser.py
"""
M02-L07 Demo 2（被测模块）：日志行解析器与慢请求告警横幅

本模块专门配合 `test_log_line_parser.py` 演示 pytest 单元测试四大模式：
  - 基础断言
  - @pytest.mark.parametrize 参数化边界测试
  - @pytest.fixture 夹具与 tmp_path
  - pytest.raises 异常断言与 monkeypatch 环境隔离
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

# 匹配格式：2026-12-25T10:00:01Z 10.0.0.1 GET /api/orders 200 45.2ms
_LOG_PATTERN = re.compile(
    r"^(?P<ts>\S+)\s+"
    r"(?P<ip>\S+)\s+"
    r"(?P<method>[A-Z]+)\s+"
    r"(?P<path>\S+)\s+"
    r"(?P<status>\d{3})\s+"
    r"(?P<latency>\d+(?:\.\d+)?)ms$"
)


@dataclass(frozen=True, slots=True)
class ParsedLine:
    timestamp: str
    client_ip: str
    method: str
    path: str
    status_code: int
    latency_ms: float


def parse_log_line(raw_line: str) -> ParsedLine | None:
    """
    解析单行访问日志：
    - 空行、纯空白行或不符合格式的畸形行返回 None（由调用方统计坏行数）；
    - 合法行返回不可变的 ParsedLine 值对象。
    """
    stripped = raw_line.strip()
    if not stripped:
        return None

    match = _LOG_PATTERN.match(stripped)
    if match is None:
        return None

    status_code = int(match.group("status"))
    if not (100 <= status_code <= 599):
        return None

    return ParsedLine(
        timestamp=match.group("ts"),
        client_ip=match.group("ip"),
        method=match.group("method"),
        path=match.group("path"),
        status_code=status_code,
        latency_ms=float(match.group("latency")),
    )


def is_slow_request(entry: ParsedLine, *, threshold_ms: float = 500.0) -> bool:
    """判断单条请求是否超过慢接口阈值；阈值为负数时显式抛出 ValueError。"""
    if threshold_ms < 0:
        raise ValueError("慢请求阈值不能为负数")
    return entry.latency_ms >= threshold_ms


def build_alert_prefix() -> str:
    """读取环境变量 APP_ENV 生成告警前缀（演示用 monkeypatch 隔离测试）。"""
    env_name = os.getenv("APP_ENV", "dev").upper()
    return f"[{env_name}-ALERT]"
```

再查看测试文件 `demos/M02/L07/pytest_patterns/test_log_line_parser.py` 完整源码：

```python
# 文件路径：demos/M02/L07/pytest_patterns/test_log_line_parser.py
"""
M02-L07 Demo 2（测试套件）：pytest 单元测试四大核心模式实战

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    pytest -v .\\demos\\M02\\L07\\pytest_patterns\\test_log_line_parser.py
"""

from __future__ import annotations

from pathlib import Path

import pytest

from log_line_parser import (
    ParsedLine,
    build_alert_prefix,
    is_slow_request,
    parse_log_line,
)


# ---------------------------------------------------------------------------
# 模式 1：Fixture 测试夹具——把重复构造的测试样本抽出来复用
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_slow_entry() -> ParsedLine:
    return ParsedLine(
        timestamp="2026-12-25T10:00:05Z",
        client_ip="10.0.0.8",
        method="POST",
        path="/api/v1/checkout",
        status_code=200,
        latency_ms=850.5,
    )


# ---------------------------------------------------------------------------
# 模式 2：@pytest.mark.parametrize 参数化——一份代码批量轰炸所有边界用例！
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("raw_line", "expected_status", "expected_latency"),
    [
        ("2026-12-25T10:00:01Z 10.0.0.1 GET /api/items 200 12.5ms", 200, 12.5),
        ("2026-12-25T10:00:02Z 10.0.0.2 POST /api/pay 500 12345.67ms", 500, 12345.67),
        ("  2026-12-25T10:00:03Z 10.0.0.3 GET /health 200 0ms  \n", 200, 0.0),
    ],
    ids=["normal_200", "huge_latency_500", "trimmed_zero_ms"],
)
def test_parse_valid_lines(
    raw_line: str,
    expected_status: int,
    expected_latency: float,
) -> None:
    parsed = parse_log_line(raw_line)
    assert parsed is not None
    assert parsed.status_code == expected_status
    assert parsed.latency_ms == pytest.approx(expected_latency)


@pytest.mark.parametrize(
    "bad_line",
    [
        "",
        "    \t\n",
        "THIS IS A CORRUPTED LOG LINE",
        "2026-12-25T10:00:01Z 10.0.0.1 GET /api/items 999 10ms",  # 非法 HTTP 状态码
        "2026-12-25T10:00:01Z 10.0.0.1 GET /api/items 200 -5ms",  # 负数耗时
    ],
    ids=["empty", "whitespace_only", "corrupted_text", "invalid_status_999", "negative_latency"],
)
def test_parse_invalid_lines_return_none(bad_line: str) -> None:
    assert parse_log_line(bad_line) is None


# ---------------------------------------------------------------------------
# 模式 3：pytest.raises 异常断言 + 使用自定义 Fixture
# ---------------------------------------------------------------------------
def test_is_slow_request_with_fixture(sample_slow_entry: ParsedLine) -> None:
    assert is_slow_request(sample_slow_entry, threshold_ms=500.0) is True
    assert is_slow_request(sample_slow_entry, threshold_ms=1000.0) is False


def test_is_slow_request_rejects_negative_threshold(sample_slow_entry: ParsedLine) -> None:
    with pytest.raises(ValueError, match="不能为负数"):
        is_slow_request(sample_slow_entry, threshold_ms=-1.0)


# ---------------------------------------------------------------------------
# 模式 4：monkeypatch 环境变量隔离 + 内置 tmp_path 临时目录夹具
# ---------------------------------------------------------------------------
def test_build_alert_prefix_isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    assert build_alert_prefix() == "[PROD-ALERT]"

    monkeypatch.delenv("APP_ENV", raising=False)
    assert build_alert_prefix() == "[DEV-ALERT]"


def test_parse_lines_from_temp_file(tmp_path: Path) -> None:
    log_file = tmp_path / "mini.log"
    log_file.write_text(
        "2026-12-25T10:00:01Z 10.0.0.1 GET /a 200 10ms\n"
        "bad line\n"
        "2026-12-25T10:00:02Z 10.0.0.2 GET /b 503 900ms\n",
        encoding="utf-8",
    )
    valid = [
        entry
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if (entry := parse_log_line(line)) is not None
    ]
    assert len(valid) == 2
    assert valid[1].status_code == 503
```

在 PowerShell 中运行 `pytest`：

```powershell
pytest -v .\demos\M02\L07\pytest_patterns\test_log_line_parser.py
```

**预期终端输出**：

```text
========================= test session starts =========================
collected 12 items

demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_valid_lines[normal_200] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_valid_lines[huge_latency_500] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_valid_lines[trimmed_zero_ms] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_invalid_lines_return_none[empty] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_invalid_lines_return_none[whitespace_only] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_invalid_lines_return_none[corrupted_text] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_invalid_lines_return_none[invalid_status_999] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_invalid_lines_return_none[negative_latency] PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_is_slow_request_with_fixture PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_is_slow_request_rejects_negative_threshold PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_build_alert_prefix_isolated_env PASSED
demos/M02/L07/pytest_patterns/test_log_line_parser.py::test_parse_lines_from_temp_file PASSED

========================= 12 passed in 0.05s ==========================
```

> **强烈建议亲手做一次“防回归体验实验”**：  
> 打开 `log_line_parser.py`，故意把第 47 行 `if not (100 <= status_code <= 599):` 注释掉，再跑一次 `pytest -v`，观察 `test_parse_invalid_lines_return_none[invalid_status_999]` 在 **0.05 秒内**精准报红抓现行！这就是自动化测试给工程师的底气！（体验完记得取消注释恢复原样）

> **代码细节顺手科普（拒绝黑盒）**：
> 1. **正则表达式（Regex，用特殊符号规则匹配文本格式的模式语言）`re.compile(...)`**：里面的 `(?P<status>\d{3})` 叫“命名捕获组”，意思是“抓取连续 3 位数字并起名叫 `status`”，后面就能直接用 `match.group("status")` 读出它。
> 2. **`pytest.approx(expected_latency)`**：浮点比较助手（回想 `M02-L01` 的浮点精度坑！直接用 `==` 比两个 `float` 有时会有微小舍入误差，`pytest.approx` 自动容忍极小浮点误差）。
> 3. **海象运算符 `:=`（Walrus Operator，Python 3.8+）**：`if (entry := parse_log_line(line)) is not None` 意思是“把解析结果赋给 `entry` 的同时立刻判断它不为 `None`”，避免把 `parse_log_line(line)` 调用两遍！

---

## 5. 启动项目 1：`P1-log-inspector` 基础版架构与全绿验收

现在我们把 M02 全部 7 节课的知识组装成一个**真实、可安装的现代 Python 工程项目**：`projects/p1_log_inspector/`！

### 5.1 工程目录与分层数据流

```text
projects/p1_log_inspector/
├── environment.yml            # 本项目独立 Conda 环境定义
├── pyproject.toml             # 现代 Python 唯一核心配置文件（打包 + Ruff + mypy + pytest）
├── README.md                  # 项目说明文档
├── sample_logs/
│   └── sample_access.log      # 20 行真实模拟访问日志（含 200/4xx/5xx/慢接口/异常 IP/空行/畸形行）
├── src/
│   └── log_inspector/
│       ├── __init__.py        # 公共导出 API 与版本号
│       ├── __main__.py        # 支持 `python -m log_inspector`
│       ├── models.py          # 不可变值对象 (@dataclass frozen+slots)
│       ├── parser.py          # 日志行纯函数解析 + 文件读取
│       ├── analyzer.py        # 核心指标聚合引擎（状态码分布、Top-N 慢接口、P95/P99、异常 IP）
│       ├── reporter.py        # Markdown / JSON 报告渲染器
│       └── cli.py             # argparse 命令行参数解析与退出码控制
└── tests/
    ├── conftest.py            # 共享 pytest Fixtures
    ├── test_parser.py         # 参数化边界与异常测试
    ├── test_analyzer.py       # 百分位算法与聚合统计测试
    └── test_cli.py            # CLI 端到端测试（含 capsys 捕获输出）
```

数据流非常清爽，每一层职责单一、单向流动（绝无循环导入）：

```mermaid
flowchart LR
    LOG["sample_access.log\n原始文本日志"] --> PARSER["parser.py\n解析为 LogEntry\n+ 统计畸形行"]
    PARSER --> ANALYZER["analyzer.py\n计算错误率 / P95 / P99\nTop慢接口 / 异常IP"]
    ANALYZER --> REPORTER["reporter.py\n渲染 Markdown 或 JSON"]
    REPORTER --> CLI["cli.py\n输出到终端或 --output 文件"]
```

> **为什么后端性能诊断必看 P95 / P99 而不是只看“平均耗时”？**  
> **百分位延迟（Percentile Latency，例如 P95 = 把所有请求耗时从小到大排好队，排在第 95% 位置的那个耗时值）**是资深后端的核心指标！假设 99 个请求耗时 10ms，但 1 个核心下单请求卡了 5,000ms——“平均耗时”看起来只有 59ms（极具欺骗性），而 **P99 耗时直接飙到 5,000ms**，一眼暴露长尾卡顿真凶！

### 5.2 理解 `pyproject.toml` 与可编辑安装（`pip install -e .`）

打开 `projects/p1_log_inspector/pyproject.toml`（完整内容见该文件），它把过去零散的 `setup.py`、`pytest.ini`、`mypy.ini`、`.flake8` 全部统一收口到一个文件里：
- **`[project.scripts]`**：声明 `log-inspector = "log_inspector.cli:main"`——安装后，你甚至可以在 PowerShell 直接敲 `log-inspector` 当作原生系统命令运行！
- **`[tool.ruff]` / `[tool.mypy]` / `[tool.pytest.ini_options]`**：团队里每个人拉下代码，工具行为 100% 一致，彻底告别“我电脑上明明没报错”。
- **可编辑安装（Editable Install，`pip install -e .`）**：在 Conda 环境的 `site-packages` 里建一条指向 `src/` 的快捷方式，既彻底解决 `ModuleNotFoundError`，又让你修改 `src/` 代码后无需重装、实时生效！

### 5.3 实操验收：一键跑通项目 1 与“工程质量三板斧”

在 Windows 11 PowerShell 中进入项目 1 目录并执行：

```powershell
cd E:\workspace\pythonExpert\projects\p1_log_inspector
conda activate pyexpert
pip install -e .
```

**步骤 1：运行命令行日志分析（Markdown 诊断报告）**

```powershell
python -m log_inspector .\sample_logs\sample_access.log --top 3
```

**预期终端输出**：

```text
# 访问日志诊断报告（P1-log-inspector）

## 1. 核心概览

| 指标 | 数值 |
| :--- | ---: |
| 非空日志总行数 | 20 |
| 有效请求数 | 19 |
| 畸形日志行数 | 1 |
| 异常请求数 (4xx/5xx) | 8 |
| 异常率 | 42.11% |
| 平均耗时 | 328.53 ms |
| P95 耗时 | 1520.50 ms |
| P99 耗时 | 1520.50 ms |
| 最大耗时 | 1520.50 ms |

## 2. HTTP 状态码分布

| 状态码 | 请求次数 |
| :---: | ---: |
| 200 | 10 |
| 201 | 1 |
| 401 | 2 |
| 404 | 1 |
| 429 | 2 |
| 500 | 1 |
| 502 | 1 |
| 504 | 1 |

## 3. Top 慢接口排行

| 接口 | 调用次数 | 平均耗时 (ms) | 最大耗时 (ms) |
| :--- | ---: | ---: | ---: |
| `GET /api/v1/reports/export` | 3 | 1107.50 | 1520.50 |
| `POST /api/v1/checkout` | 3 | 520.13 | 630.00 |
| `GET /api/v1/orders` | 2 | 408.40 | 740.00 |

## 4. 高频异常 IP 排行

| 客户端 IP | 异常次数 (4xx/5xx) |
| :--- | ---: |
| `192.168.1.99` | 4 |
| `10.0.0.16` | 3 |
| `10.0.0.17` | 1 |
```

**步骤 2：导出 JSON 报告到终端**

```powershell
python -m log_inspector .\sample_logs\sample_access.log --top 2 --format json
```

**预期终端输出**（节选）：

```json
{
  "total_lines": 20,
  "valid_requests": 19,
  "malformed_lines": 1,
  "error_requests": 8,
  "error_rate_pct": 42.11,
  "avg_latency_ms": 328.53,
  "max_latency_ms": 1520.5,
  "p95_latency_ms": 1520.5,
  "p99_latency_ms": 1520.5,
  "status_distribution": {
    "200": 10,
    "201": 1,
    "401": 2,
    "404": 1,
    "429": 2,
    "500": 1,
    "502": 1,
    "504": 1
  },
  "top_slow_endpoints": [
    {
      "endpoint": "GET /api/v1/reports/export",
      "count": 3,
      "avg_latency_ms": 1107.5,
      "max_latency_ms": 1520.5
    },
    {
      "endpoint": "POST /api/v1/checkout",
      "count": 3,
      "avg_latency_ms": 520.13,
      "max_latency_ms": 630.0
    }
  ],
  "top_error_ips": [
    {
      "client_ip": "192.168.1.99",
      "error_count": 4
    },
    {
      "client_ip": "10.0.0.16",
      "error_count": 3
    }
  ]
}
```

**步骤 3：执行工程质量三板斧（M02 毕业硬性通关命令！）**

```powershell
ruff check .
mypy src tests
pytest --cov=log_inspector --cov-report=term-missing
```

**预期终端输出**（三项全部零警告、零报错、全绿，覆盖率 ≥ 90%）：

```text
All checks passed!
Success: no issues found in 11 source files
========================= test session starts =========================
...
========================= 21 passed in 0.12s ==========================
Name                             Stmts   Miss  Cover   Missing
--------------------------------------------------------------
src\log_inspector\__init__.py        7      0   100%
src\log_inspector\analyzer.py       37      0   100%
src\log_inspector\cli.py            25      0   100%
src\log_inspector\models.py         33      0   100%
src\log_inspector\parser.py         28      0   100%
src\log_inspector\reporter.py       29      3    90%   ...
--------------------------------------------------------------
TOTAL                              163      7    96%
```

> **代码细节顺手科普**：
> 1. **`argparse` 与 `capsys`**：`argparse` 是 Python 标准库内置的命令行参数解析器（自动生成 `--help` 帮助文档并把 `--top 3` 转成整数 `3`）；`capsys` 是 `pytest` 内置测试夹具，专门用来捕获被测代码打印到 `stdout`/`stderr` 的文本以供断言。
> 2. **`cli.py` 为什么返回 `0`（成功）和 `1`（失败），并把错误信息写到 `file=sys.stderr`？**  
>    这是所有专业命令行程序的通用规范：**标准输出（`stdout`）**只放纯净的业务报告数据（方便用户重定向而不混入报错文字）；**标准错误输出（`stderr`）**专放错误日志；**退出码（Exit Code）**为 `0` 代表成功、非 `0` 代表失败，自动化脚本和 **CI 流水线（Continuous Integration，持续集成自动化检查流程，每次提交代码自动跑检查与测试）**全靠退出码判断任务有没有出错！
> 3. **为什么我们把 `parse_log_file` 留到 `M03-L01` 再升级？**  
>    仔细看 `parser.py`：现在它把所有 `LogEntry` 一次性装进一个 `list` 里再返回。分析几 MB 日志完全飞快，但如果线上给你一份 **2GB 的 Nginx 日志**，一次性塞进列表会把内存撑爆——即 **OOM（Out Of Memory，内存溢出崩溃）**！这正是我们在下一阶段 `M03-L01`（生成器流式管道）与 `M03-L05`（多进程加速）要亲手攻克的升级目标！

---

## 6. Windows 11 常见报错与排错指南（踩坑清单）

| 序号 | 典型报错或诡异现象 | 根因剖析 | 正确修复方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 运行 `pytest` 报 `ModuleNotFoundError: No module named 'log_inspector'` | ① 没有在 `projects/p1_log_inspector` 目录下运行（导致没读到 `pyproject.toml` 里的 `pythonpath = ["src"]`）；② 或没执行 `pip install -e .`。 | 先 `cd E:\workspace\pythonExpert\projects\p1_log_inspector`，再运行 `pip install -e .` 与 `pytest`。 |
| **坑 2** | 执行 `pip install -e .` 报权限错误或找不到 `setuptools` | ① 忘了先 `conda activate pyexpert` 导致装到了系统/Base Python；② 离线环境无构建依赖。 | 先确认终端前缀为 `(pyexpert)`，再执行 `pip install --no-build-isolation -e .`（若环境已有 `setuptools` 可免联网极速安装）。 |
| **坑 3** | `ruff check .` 报 `I001 Import block is un-sorted or un-formatted` | `import` 语句没有按“标准库 → 第三方 → 本地包”分组或未按字母排序。 | 直接运行 **`ruff check --fix .`**，Ruff 会在 10 毫秒内自动帮你排得整整齐齐！ |
| **坑 4** | 运行 `pytest` 时终端报错 `pytest : 无法将“pytest”项识别为 cmdlet...` | 当前 PowerShell 窗口没有激活包含 `pytest` 的 Conda 环境。 | 执行 `conda activate pyexpert`（或 `conda activate p1-log-inspector`），或使用 `python -m pytest` 明确指定当前 Python 解释器运行。 |
| **坑 5** | 在 PowerShell 跑 `python -m log_inspector ... > report.json` 后 JSON 中文在别的工具里打开乱码 | Windows PowerShell 5.1 的重定向符号 `>` 默认会写成带文件头标记（BOM）的 UTF-16 编码，许多 JSON 解析器只认标准 UTF-8，遇到 UTF-16 会直接报错或乱码！ | **永远优先使用工具自带的 `--output .\report.json` 参数**（我们在 `cli.py` 里强制用了纯净 `encoding="utf-8"`），不要依赖 PowerShell 5.1 的 `>` 重定向保存中文文本！ |

---

## 7. 分层练习与 M02 阶段毕业总验收（Milestone Gate）

### 7.1 基础巩固题（3 题）

**题 1（类型注解改错）**：  
下面函数在 `mypy --strict` 下有 **3 处**报错，请在不运行 `mypy` 的前提下全部找出来并写出正确版本：

```python
def find_user_email(users: dict[int, str], user_id: int) -> str:
    email = users.get(user_id)
    return email.lower()
```

**题 2（`pytest` 参数化练习）**：  
给 `projects/p1_log_inspector/tests/test_analyzer.py` 新增一组 `@pytest.mark.parametrize` 测试用例，验证当所有请求均为 `200 OK` 时，`error_requests == 0`、`error_rate_pct == 0.0`、`top_error_ips == ()`，且验证 `render_markdown(report)` 输出中包含 `"_未发现异常请求 IP_"`。

**题 3（`ruff` 规范实操）**：  
在 `projects/p1_log_inspector/` 目录下，分别执行 `ruff check .` 与 `ruff format --check .`，理解为什么 CI 流水线里一般用 `--check`（只检查不改代码，发现不规范直接报错拦截合并）。

---

### 7.2 进阶实战题（2 题｜直接为你的 P1 项目加分！）

**题 4（给 P1 新增 `--min-status` 过滤功能 + 补全测试）**：  
运维同事反馈：“有时候我只想看 **5xx 服务器错误** 的统计，不想把 `404` 混进来。”
请给 `projects/p1_log_inspector/` 增加一个命令行可选参数 `--min-status`（例如 `--min-status 500`，默认 `100`）：
1. 在 `cli.py` 的 `argparse` 中添加 `--min-status`（类型为 `int`）；
2. 在分析前用纯函数过滤只保留 `entry.status_code >= min_status` 的条目；
3. 为这个新功能补充至少 2 个单元测试，确保 `ruff check .`、`mypy src tests`、`pytest` 全部通过！

**题 5（架构思考：为 M03 性能优化埋下伏笔）**：  
打开 `projects/p1_log_inspector/src/log_inspector/parser.py` 和 `analyzer.py` 仔细观察：
1. 为什么 `analyze_entries` 的第一个参数类型注解特意写成了 `entries: Iterable[LogEntry]` 而不是 `entries: list[LogEntry]`？
2. 如果明天你要分析一个 **2GB（约 2,000 万行）** 的真实 Nginx 日志文件，现在的 `parse_log_file()` 和 `analyze_entries()` 里**哪两处**会吃光你的电脑内存？试着先凭直觉指出它们（下一阶段 `M03-L01` 我们将亲手用 `tracemalloc` 实测并彻底解决！）。

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
**问题分析**：
1. `users.get(user_id)` 的返回类型是 `str | None`（键可能不存在）；
2. 直接调用 `email.lower()` 会在 `email` 为 `None` 时触发运行期 `AttributeError`，`mypy` 报 `Item "None" of "str | None" has no attribute "lower"`；
3. 若允许返回 `None`，函数返回类型应标注为 `str | None`（或在找不到时抛出异常/返回默认值）。

**正确写法（返回 `str | None` 并做类型收窄）**：
```python
def find_user_email(users: dict[int, str], user_id: int) -> str | None:
    email = users.get(user_id)
    if email is None:
        return None
    return email.lower()
```

#### 题 2 参考答案
```python
from log_inspector.analyzer import analyze_entries
from log_inspector.models import LogEntry
from log_inspector.reporter import render_markdown


def test_all_ok_requests_have_zero_errors() -> None:
    entries = [
        LogEntry("2026-12-25T10:00:01Z", "10.0.0.1", "GET", "/health", 200, 5.0),
        LogEntry("2026-12-25T10:00:02Z", "10.0.0.2", "GET", "/health", 200, 7.0),
    ]
    report = analyze_entries(entries)
    assert report.error_requests == 0
    assert report.error_rate_pct == 0.0
    assert report.top_error_ips == ()
    assert "_未发现异常请求 IP_" in render_markdown(report)
```

#### 题 3 参考答案
- `ruff format .` 会直接改写本地文件，适合开发时自己排版；
- `ruff format --check .` 只检查“文件是否已经格式化好”，如果不符合规范则返回非 0 退出码且不改动代码——在 GitHub Actions CI 流水线里用来卡门，强迫提交者先在本地格式化好再提交！

#### 题 4 参考答案（核心改动思路）
1. 在 `cli.py` 的 `build_arg_parser()` 增加：
   ```python
   parser.add_argument(
       "--min-status",
       type=int,
       default=100,
       help="仅统计大于等于该 HTTP 状态码的请求（默认：100）",
   )
   ```
2. 在 `cli.py` 的 `main()` 中过滤：
   ```python
   filtered_entries = [e for e in entries if e.status_code >= args.min_status]
   report = analyze_entries(
       filtered_entries,
       total_lines=total_lines,
       malformed_lines=malformed_lines,
       top_n=args.top,
   )
   ```
3. 在 `tests/test_cli.py` 中补充 `--min-status 500` 的端到端断言用例，验证只保留 `504` 请求！

#### 题 5 参考答案
1. **为什么写 `Iterable[LogEntry]`**：`Iterable`（可迭代对象）是比 `list` 更宽泛的抽象协议——它既接受现在的 `list[LogEntry]`，也无缝接受 `M03-L01` 升级后的 **`yield` 生成器（逐行吐出日志，无需把所有日志装进列表）**，体现了“对输入宽松、对输出严格”的工程接口设计美学！
2. **2GB 日志的两大内存黑洞**：
   - 黑洞 1：`parser.py` 的 `entries: list[LogEntry] = []` 把 2,000 万个 `LogEntry` 对象全部囤在内存里（数 GB 内存直接爆掉！）；
   - 黑洞 2：`analyzer.py` 的 `latencies: list[float]` 和 `endpoint_latencies: dict[str, list[float]]` 把 2,000 万个耗时浮点数也全存进了列表（其实计算均值/最大值完全可以只存 `count + sum + max` 三个数字，无需存全量列表！）。

</details>

---

### 7.4 M02 阶段毕业总验收清单（Milestone Gate）

对照 `MASTER_PLAN.md` 的 M02 阶段验收标准，完成以下全部 5 项打勾，即宣告 **M02 Python 核心语法与工程化编程思维（7 / 7）正式毕业**，可以昂首迈入 **M03 Python 进阶特性与运行时底层原理**！

- [ ] 已跑通 `demos/M02/L07/pytest_patterns/` 的 `typing_and_lint_lab.py` 与 `test_log_line_parser.py`，并亲手做过一次“埋雷 → `pytest` 秒级拦截”的防回归实验。
- [ ] 已在 `projects/p1_log_inspector/` 中完成 `pip install -e .`，成功跑通 Markdown 与 JSON 两种日志诊断报告输出。
- [ ] 在 `projects/p1_log_inspector/` 中执行 `ruff check .` 达到 **0 警告**。
- [ ] 在 `projects/p1_log_inspector/` 中执行 `mypy src tests` 达到 **0 报错**。
- [ ] 在 `projects/p1_log_inspector/` 中执行 `pytest --cov=log_inspector` 全部通过且**测试覆盖率 ≥ 80%**（本基础版开箱已达 ~95%）。

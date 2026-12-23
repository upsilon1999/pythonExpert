# M01-L04 自学者视角审查报告与优化记录

> **审查对象**：`docs/M01_foundation/M01-L04_docker_and_compose.md`、`demos/M01/L04/` 及 `env/docker-compose.base.yml`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :---: |
| 1. 黑话泄露检查 | 7 处 | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 3 处 | 中 | 已全部修复 |
| 3. 认知跨度检查 | 1 处 | 中 | 已全部修复 |
| 4. 深度与原理检查 | 2 处 | 低~中 | 已补强 |
| 5. 文码一致性检查 | 1 处 | 低 | 已 100% 对齐 |
| 6. 验收有效性检查 | 0 处 | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 1.1 节）**：提到 Linux 内核隔离技术 `Namespace` 与 `Cgroups`，但未用大白话解释二者各自管什么。
   - **修复方案**：补充通俗括号解释（`Namespace` 管进程/文件/网络互相看不见，`Cgroups` 管 CPU/内存配额上限）。
2. **问题 2（第 1.2 节）**：直接出现“Docker 客户端与后台引擎”，未说明二者关系。
   - **修复方案**：在验证命令前补充一句通俗说明（命令行 CLI 是客户端，后台运行容器的 Daemon 是引擎），与第 7 节报错排错形成呼应。
3. **问题 3（第 4 节）**：出现“声明式 `YAML` 配置文件”，但 0 基础学员此前未系统接触过 `YAML` 格式与“声明式”概念。
   - **修复方案**：补充一句大白话说明，并特别提醒 YAML 只能用空格缩进、严禁使用 Tab 键。
4. **问题 4（第 4.2 节）**：出现缩写 `RESP` 未展开释义。
   - **修复方案**：补充完整英文与通俗解释（`Redis Serialization Protocol`，Redis 客户端与服务端约定的简单文本对话格式）。
5. **问题 5（第 7 节 坑 4）**：出现“伪终端（TTY）”但未解释 TTY 的含义。
   - **修复方案**：补充括号释义（“模拟人类键盘交互的命令行会话界面”）。
6. **问题 6（第 8 节 题 2 参考答案）**：直接写“AUTH 通过”，未提醒 `AUTH` 是 Redis 密码认证指令。
   - **修复方案**：改写为“密码认证（AUTH）通过”。
7. **问题 7（第 8 节 题 4）**：题目中引用了网上常见的 `docker compose down -v && docker compose up -d`，但 Windows 11 默认 PowerShell 5.1 并不支持 `&&`，容易误导 0 基础学员直接复制报错。
   - **修复方案**：明确标注该命令源自 Linux 教程，并提醒 PowerShell 5.1 需分行执行或用 `;` 连接。

### 维度二：步骤连贯性检查（Windows 11 实操防卡壳）
8. **问题 8（第 1.2 节）**：初稿直接让学员敲 `docker --version`，漏掉了尚未安装 Docker Desktop 时的官网指引及 Windows 11 必选项提示。
   - **修复方案**：补充“尚未安装 Docker Desktop？”提示框，明确勾选 `Use WSL 2 instead of Hyper-V`。
9. **问题 9（`demos/M01/L04/verify_container.py`）**：脚本头部注释里写了 `docker compose down && up -d`（PowerShell 5.1 语法陷阱），且 `write` 成功后的下一步提示未带 `--wait`，手速快的学员在容器刚启动 1 秒内执行 `read` 可能触发短暂连接失败。
   - **修复方案**：移除注释中的 `&&`，并在脚本提示与文档步骤中统一补上 `--wait`，彻底消除竞态卡壳。
10. **问题 10（`demos/M01/L04/verify_container.py` 首次实测发现）**：首次运行 `python -m py_compile` 时触发 Python 3.12+ 的 `SyntaxWarning: "\d" is an invalid escape sequence`（因为文档字符串里包含 `.\demos\...` 反斜杠路径）。
    - **修复方案**：将模块 docstring 改为原始字符串 `r"""..."""`，复测零警告通过。

### 维度三：认知跨度检查
11. **问题 11（第 3.1 节）**：仅用文字描述宿主机双端口（`16379` / `16380`）分别映射到两个容器相同的内部端口（`6379`），对 0 基础学员略抽象。
    - **修复方案**：新增一张 Mermaid 端口映射拓扑图，直观展现“宿主机不同端口 → 不同容器相同内部端口”的转发路径。

### 维度四：深度与原理检查
12. **问题 12（第 4.2 节）**：`docker-compose.yml` 的 `command` 中使用了 `exec redis-server ...`，初稿未解释为何要加 `exec`。
    - **修复方案**：在“YAML 配置里的 4 个工程小细节”中补充 PID 1 优雅停机原理（不加 `exec` 会导致 `down` 停机白等 10 秒强杀）。
13. **问题 13（第 5 节）**：高频命令表只列了 `docker compose` 子命令，未给学员查看本机已有镜像与命名数据卷的观测命令。
    - **修复方案**：补充 `docker images` 与 `docker volume ls`，让“静态镜像”与“命名数据卷”看得见摸得着。

### 维度五：文码一致性检查
14. **问题 14**：修改 `demos/M01/L04/verify_container.py` 补充 `--wait` 并移除 `&&` 后，同步更新了文档第 4.2 节完整代码与第 4.3 节预期输出，核对确保文档正文与仓库真实文件 100% 一字不差。

### 维度六：验收有效性检查
- 5 道分层练习（3 基础 + 2 进阶）+ M01-L04 自测 DoD + M01 阶段总通关 Milestone Gate 完整覆盖核心概念与真实事故防范。**本维度审查通过。**

---

## 3. 本地实测验证记录（Windows 11 + PowerShell 5.1 + Docker Engine 29.6.2）
- 语法校验：`python -m py_compile .\demos\M01\L04\verify_container.py` 零警告通过；`docker compose -f .\demos\M01\L04\docker-compose.yml config -q` 与 `docker compose -f .\env\docker-compose.base.yml config -q` 均返回退出码 `0`。
- 全链路实测：
  1. `docker compose -f .\demos\M01\L04\docker-compose.yml up -d --wait`：双 Redis 容器（`16379->6379`、`16380->6379`）均在 ~14 秒内达到 `(healthy)`。
  2. `python .\demos\M01\L04\verify_container.py write`：双容器 `AUTH`、`PING`、`SET`、`GET` 全成功；`exec -T` 成功读取 `DEMO_ROLE` 环境变量（`ephemeral-no-volume` / `persistent-with-volume`）。
  3. `docker compose down` + `up -d --wait` + `verify_container.py read`：无卷容器 `16379` 返回 `None`（数据丢失），挂卷容器 `16380` 完整读回原始中文测试数据（持久化验证通过）。
  4. `docker compose down -v`：彻底清理实验容器、网络与命名数据卷。

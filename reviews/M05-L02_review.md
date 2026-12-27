# M05-L02 自学者视角审查报告与优化记录

> **审查对象**：`docs/M05_web_engineering/M05-L02_layered_architecture_and_di.md`、`demos/M05/L02/layered_di_demo/`（含 `.env.example`、`app/` 全部模块及 `verify_di_demo.py`）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`依赖倒置原则 DIP`、`有向无环调用树`、代码中的 `Literal[...]`、`@dataclass(frozen=True, slots=True)`、`sqlite3.Row` 以及 `git check-ignore -v`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（第 6.2 节末尾提到“玩完后删掉 `.env` 和 `demo_users.sqlite3`”缺少一键可复制的 PowerShell 清理命令） | 低 | 已补齐 PowerShell 清理命令 |
| 3. 认知跨度检查 | 1 处（第 5 节首次出现多达 13 个文件的多目录工程包，缺少从底向上的“多文件阅读路线指引”） | 低 | 已在目录树正下方增补 5 步阅读顺序指南 |
| 4. 深度与原理检查 | 0 处（深度讲透关注点分离、Service 禁 `HTTPException` 原因、DI/IoC、依赖图与 `use_cache=True/False`、`try...yield...finally` 异常处理机制、`app.dependency_overrides` 与 12-Factor 配置优先级） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 13 份磁盘文件与文档内嵌代码块经 Python 脚本逐字节比对 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含四层越界捉虫、配置优先级与 Fail-Fast 判定、`yield` 漏写 `finally` 泄漏追踪、脱离 HTTP 写纯 Service 单测及 `use_cache=False` 独立审计事务思考） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 0.2 节）**：`依赖倒置原则（DIP）` 缺少大白话一句释义。
   - **修复方案**：直接补齐“高层业务不直接依赖具体数据库，而是双方共依抽象协议”的通俗定义。
2. **问题 2（第 3.2 节）**：`有向无环调用树` 偏图论黑话。
   - **修复方案**：改为直观的“多个依赖函数层层单向嵌套、绝不循环互指的调用树”。
3. **问题 3（第 5.5 节代码细节科普）**：`config.py` 中的 `Literal[...]`、`models/user.py` 中的 `slots=True`、`dependencies.py` 中的 `sqlite3.Row` 对 0 基础读者容易形成小卡点。
   - **修复方案**：在「代码细节顺手科普」中一次性增补这 3 条精准解惑说明。
4. **问题 4（第 7 节 坑 5）**：`git check-ignore -v .env` 缺少参数作用说明。
   - **修复方案**：补充括号释义“检查指定文件是否命中 `.gitignore` 及命中行号”。

### 维度二：步骤连贯性检查
5. **问题 5（第 6.2 节第 4 步）**：补齐 Windows 11 PowerShell 一键清理临时 `.env` 与 `demo_users.sqlite3` 的完整 `Remove-Item` 命令，确保从头复制到尾零卡壳。

### 维度三：认知跨度检查
6. **问题 6（第 5 节目录树下方）**：本节是课程中首次引入完整多子包分层工程（`models/`、`schemas/`、`repositories/`、`services/`、`routers/`），新增「多文件工程阅读顺序指南」消除初次面对多文件项目的迷失感。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **本地 Windows 11 真实运行实测（FastAPI `0.115.14` + `pydantic-settings 2.14.2` + `httpx 0.28.1`）**：
  - `python .\demos\M05\L02\layered_di_demo\verify_di_demo.py`：退出码 `0`，全部 4 大实验 100% 通过：
    - 实验 1A/1B：同一套 `Router` + `UserService` 零改代码，随 `STORAGE_BACKEND=memory` ↔ `sql` 自动切换仓储实现，赠送积分由配置项动态生效（`100` → `250`）；
    - 实验 2：故意触发 `409 Conflict` 与 `404 Not Found` 异常后，SQL 连接打开 `2` 次、关闭 `2` 次（`OPEN == CLOSE`，零泄漏）；
    - 实验 3：生产配置为 `sql` 时，`app.dependency_overrides[get_user_repo]` 成功零侵入接管为内存假库，解除覆写后真实 SQL 库依然仅含 `['bob_sql']` 零污染；
    - 实验 4：环境变量成功覆盖 `.env` 与默认值（`app_env=production`、`default_welcome_points=500`），缺 `X-API-Key` 秒返 `401`。
  - 真实 Uvicorn 启动实测（`uvicorn app.main:app --app-dir .\demos\M05\L02\layered_di_demo --host 127.0.0.1 --port 18002`）：`/health` 与 `/api/v1/users` 均正常返回 HTTP `200` JSON；
  - 全部 13 份磁盘文件与教学文档内嵌源码经脚本逐字节校验 **100% 一致**。
- **`.gitignore` 与 `git status` 检查**：根目录 `.gitignore` 已完整覆盖 `.env`、`.env.*`（放行 `!.env.example`）、`*.sqlite3`、`__pycache__/` 等规则，本单元无垃圾文件残留，无需增补规则。

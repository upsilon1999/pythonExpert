# M04-L04 自学者视角审查报告与优化记录

> **审查对象**：`docs/M04_backend_infra/M04-L04_transactions_mvcc_and_locks.md`、`demos/M04/L04/docker-compose.yml`、`demos/M04/L04/oversell_reproduce.py`、`demos/M04/L04/deadlock_lab.py`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`SQLSTATE`/`SSI`/`写偏斜`、`TOCTOU`/`CAS`、`threading.Barrier`/`DO $$` PL/pgSQL 匿名块、`ShareLock on transaction`、`ParamSpec`/`TypeVar`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（第 5.3 节提到查 `pg_stat_activity` 排查阻塞锁但未给可复制的实用 SQL） | 低 | 已补充即拷即用 SQL |
| 3. 认知跨度检查 | 1 处（第 5.1 节补齐死锁四大必要条件，串联“有序加锁打破循环等待”逻辑闭环） | 低 | 已优化补充 |
| 4. 深度与原理检查 | 0 处（涵盖 PostgreSQL vs MySQL InnoDB 对照、`xmin/xmax` MVCC 与 `VACUUM` 闭环、`40001`/`40P01` 重试装饰器） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份磁盘文件与文档内嵌代码块经脚本逐字节校验 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（覆盖隔离级别行为预测、悲观/乐观/原子更新选型、购物车防死锁、`RETURNING` 原子 SQL 与冲突重试装饰器） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 3.2 节表格）**：`SQLSTATE 40001`、`SSI 谓词锁`、`写偏斜异常` 缺少通俗解释。
   - **修复方案**：在 3.2 节表格内解释 `SQLSTATE` 5 位标准错误码含义，并用“值班医生同时请假”经典案例通俗解释**写偏斜（Write Skew）**。
2. **问题 2（第 4.1 节）**：`TOCTOU` 与 `CAS` 仅写英文缩写，未给出首次展开定义。
   - **修复方案**：补齐 `TOCTOU（Time-of-Check to Time-of-Use）` 与 `CAS（Compare-And-Swap，比较并交换）` 的大白话解释。
3. **问题 3（第 4.2 节源码）**：并发实验代码中出现 `threading.Barrier(2)` 及模式 B 中的 PL/pgSQL `DO $$ ... END $$;` 匿名块。
   - **修复方案**：紧接 Demo 1 代码后增补「代码细节顺手科普（发令枪 Barrier 与 PL/pgSQL 匿名块）」。
4. **问题 4（第 5.3 节死锁日志）**：报错信息显示 `waits for ShareLock on transaction 759`，初学者容易误解为什么不是行锁名。
   - **修复方案**：在 5.3 节输出解读中揭示 PostgreSQL 底层“行锁等待通过挂起等待持有事务 ID 结束来实现”的原理。
5. **问题 5（第 7.3 节题 5 答案）**：为 `ParamSpec` / `TypeVar` 补充简短类型注释提醒。

### 维度二：步骤连贯性检查
6. **问题 6（第 5.3 节线上排障）**：直接补充可复制运行的 `SELECT pid, state, wait_event_type, wait_event, query FROM pg_stat_activity ...` 实时查锁 SQL。

### 维度三：认知跨度检查
7. **问题 7（第 5.1 节死锁原理）**：补齐死锁四大必要条件（互斥、占有且等待、不可剥夺、循环等待），让“按主键升序加锁打破循环等待”的逻辑严丝合缝。

### 维度四、五、六审查结论
- 文档内嵌的 `docker-compose.yml`、`oversell_reproduce.py`、`deadlock_lab.py` 经脚本逐字节校验与磁盘文件 **100% 完全一致**；练习题兼顾概念辨析与生产代码实战。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **真实 PostgreSQL 16 双连接并发全流程实测**：
  - `python .\demos\M04\L04\oversell_reproduce.py`：退出码 `0`，精准复现无锁超卖至 **`stock = -1`**；悲观锁 `FOR UPDATE` 精准停在 **`0`**；乐观锁 CAS 1 胜 1 冲突（`stock = 0, version = 2`）；`READ COMMITTED` 复现不可重复读（`100 -> 80`）vs `REPEATABLE READ` 保持事务级快照（`100 -> 100`）；
  - `python .\demos\M04\L04\deadlock_lab.py`：退出码 `0`，交叉加锁真实触发 PostgreSQL **`ERROR: deadlock detected`（`Process 327 waits for ShareLock on transaction 759; blocked by process 326`）** 并自动回滚牺牲一方；改用 `ORDER BY id ASC FOR UPDATE` 升序加锁后 0 死锁，双转账成功且总额守恒（`Alice=1100.00, Bob=900.00`）；
  - 验证完毕后已执行 `docker compose -f .\demos\M04\L04\docker-compose.yml down -v` 清理容器与数据卷。
- **`.gitignore` 与 `git status` 检查**：本单元未产生本地临时垃圾文件，根目录 `.gitignore` 规则完全覆盖，无需增补。

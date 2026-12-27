# M04-L07 自学者视角审查报告与优化记录

> **审查对象**：`docs/M04_backend_infra/M04-L07_message_queue_and_rabbitmq.md`、`demos/M04/L07/docker-compose.yml`、`demos/M04/L07/reliable_ack_demo.py`、`demos/M04/L07/dlx_delay_demo.py`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`TPS`、`Celery Broker`/`事件溯源`、`mandatory=True`/`delivery_tag`/`heartbeat`/`%2f`、`Erlang 虚拟机`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（第 4.2 节标题写“试跑 10 秒”而下方命令为 `--delay 5`，且输出替换为实测精确时间戳） | 低 | 已对齐修复 |
| 3. 认知跨度检查 | 0 处（配齐 AMQP 五组件 Mermaid 图与 DLX 延迟关单 Mermaid 流转图） | — | 通过 |
| 4. 深度与原理检查 | 0 处（涵盖三板斧 + 幂等去重、DLX 队头阻塞、毒丸消息防死循环与 Outbox 模式伏笔） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份磁盘文件与文档内嵌代码块经脚本逐字节校验 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 3 处排雷、Topic 路由、DLX 队头阻塞、原子状态机关单与 Outbox 思考 + M04 阶段毕业总验收 Gate） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 0 节）**：首次出现 `TPS` 未展开全称与含义。
   - **修复方案**：补齐 `TPS（Transactions Per Second，每秒事务处理数）`。
2. **问题 2（第 2.1 节）**：`Celery Broker` 与 `事件溯源` 偏抽象。
   - **修复方案**：补充 `Celery Broker` 括号说明（关联 `M06-L04`），将 `事件溯源` 改为通俗的 `历史事件流反复回溯分析`。
3. **问题 3（第 3 节 & 3.1 节）**：表格里的 `mandatory=True` 与代码里的 `delivery_tag`、`heartbeat=30`、`%2f` 缺少通俗解释。
   - **修复方案**：在 3 节表格解释 `mandatory=True` 防静默丢路由；紧接 Demo 1 代码后增补「AMQP 代码细节顺手科普」块，逐一解释 `delivery_tag`、`heartbeat=30` 与 `%2f`。
4. **问题 4（第 5 节 坑 3）**：补充 `Erlang 虚拟机` 的括号大白话解释。

### 维度二：步骤连贯性检查
5. **问题 5（第 4.2 节）**：标题提到“试跑 10 秒”而命令为 `--delay 5`，修改为清晰提示“默认 5 秒快速验证，也可传 `--delay 10` 体验 10 秒延迟”，并将预期输出精准同步为本地实测真实输出（`实际延迟 = 5.13 s | 死信原因 = expired`）。

### 维度三、四、五、六审查结论
- 3 份磁盘文件（`docker-compose.yml`、`reliable_ack_demo.py`、`dlx_delay_demo.py`）与文档内嵌源码经脚本逐字节校验 **100% 完全一致**；
- 结尾完整配备 **M04 阶段毕业总验收清单（Milestone Gate）**，正式收官 M04 全部 7 个单元。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **真实 Docker RabbitMQ 3（`rabbitmq:3-management-alpine`）全流程实测**：
  - `docker compose -f .\demos\M04\L07\docker-compose.yml up -d --wait`：顺利拉取并启动，健康检查通过（`healthy`）；
  - `python .\demos\M04\L07\reliable_ack_demo.py`：退出码 `0`，实测复现 `auto_ack=True` 消费者崩溃后订单 `ORD-AUTO-001` 永久蒸发（队列返回 `None`），对比手动 ACK 崩溃后 RabbitMQ 自动重投且 `redelivered=True`，并验证 `message_id` 幂等去重拦截重复发券；
  - `python .\demos\M04\L07\dlx_delay_demo.py --delay 5`：退出码 `0`，订单消息在 `order.delay.queue` 静静计时 5 秒后精准到期（实测 `5.13 s`，`x-death` 原因 `expired`），由 `order.dlx.exchange` 自动路由至 `order.close.queue` 被关单消费者精准消费；
  - 验证完毕后已执行 `docker compose -f .\demos\M04\L07\docker-compose.yml down -v` 清理容器与数据卷。
- **`.gitignore` 与 `git status` 检查**：根目录 `.gitignore` 已覆盖 `rabbitmq_data/` 与 `__pycache__/`，本单元无临时垃圾文件残留，无需增补规则。

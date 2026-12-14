# 模拟广告平台 API 说明（Mock Ad Platform）

> 对应《AI Coding 开发指南》第 0 章决策「广告执行：完全模拟」与 1.4 节目录 `backend/app/mock_ad_platform/`。
> 本文档同时说明当前已实现的模拟投放规则，以及未来接入真实广告平台（Meta / Google Ads）的适配思路。**真实平台对接尚未实现**，文中相关章节均标注为规划。

## 1. 定位与边界

- **不接真实广告渠道**：所有「执行投放」都是本地确定性模拟，不产生真实费用、不发起外部网络请求。
- **进程内模块而非独立服务**：实现位于 `backend/app/mock_ad_platform/api.py`，由策略接口 `POST /api/v1/strategies/{id}/execute` 同步调用；没有单独的 Mock 服务端口。
- **可复现**：随机数以 `strategy.id` 为种子，同一策略在不同时间执行会得到相同的曝光/点击/花费（`mock_campaign_id` 含时间戳除外），便于测试与演示。
- **最小可用**：只返回首轮投放快照，不模拟时间推进、预算消耗曲线、审核状态流转与回调。

## 2. 对外接口（经由策略 API 暴露）

投放入口不在 `/api/v1/mock/*`，而是策略资源下的执行动作：

| 项目 | 说明 |
| :--- | :--- |
| 方法与路径 | `POST /api/v1/strategies/{strategy_id}/execute` |
| 认证 | `Authorization: Bearer <JWT>`（需登录，且策略必须属于当前用户） |
| 请求体 | 无 |
| 响应格式 | 统一 `{ "code": 0, "data": ExecutionResultRead, "msg": "ok" }` |
| 状态流转 | `strategies.status`：`draft`/`confirmed` → `executed` |

### 2.1 成功响应示例

```json
{
  "code": 0,
  "data": {
    "id": 1,
    "strategy_id": 12,
    "mock_campaign_id": "mock_12_1797150000",
    "impressions": 100000,
    "clicks": 2345,
    "cost": "2790.55",
    "status": "running"
  },
  "msg": "ok"
}
```

> `cost` 在 JSON 中是**字符串**：数据库列为 `Numeric(12, 2)`，Pydantic v2 将 `Decimal` 序列化为字符串避免精度丢失（与前端 `utils/format.ts` 的 `formatMoney` 约定一致）。

### 2.2 响应字段（`ExecutionResultRead`）

| 字段 | 类型 | 来源 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | int | `execution_results.id` | 执行结果主键 |
| `strategy_id` | int | `execution_results.strategy_id`（唯一） | 一条策略至多一条执行结果（一对一） |
| `mock_campaign_id` | str | 模拟生成 | 形如 `mock_{strategy_id}_{unix_ts}`，库内唯一 |
| `impressions` | int | 模拟计算 | 模拟曝光量 |
| `clicks` | int | 模拟计算 | 模拟点击量 |
| `cost` | str(Decimal) | 模拟计算 | 模拟消耗（元），不超过策略总预算 |
| `status` | str | 固定 `"running"` | 模拟计划状态 |

### 2.3 错误语义

| 场景 | HTTP 状态 | 业务 code | 说明 |
| :--- | :--- | :--- | :--- |
| 未携带/无效 JWT | 401 | 401 | 统一异常处理器返回 `{code, data, msg}` |
| 策略不存在或不属于当前用户 | 404 | 404 | 不泄露他人策略存在性 |
| 策略 `status == failed`（生成失败） | 400 | 400 | 失败策略不可执行 |
| 策略已执行且存在执行结果 | 400 | 400 | **执行不可重复**（幂等语义，见 `test_api.py::test_execute_twice_400`） |

## 3. 模拟算法（`execute_campaign`）

入口签名：`execute_campaign(strategy: Strategy) -> dict`，输入为已落库的 `Strategy` ORM 对象，返回可直接构造 `ExecutionResult` 的字段字典。

```text
rng = random.Random(strategy.id)
budget = float(strategy.budget)

impressions = int(budget * 10)              # 固定 CPM=100 元：每元 10 次曝光
ctr         = 0.015 + rng.random() * 0.02   # 1.5% ~ 3.5%
clicks      = int(impressions * ctr)
cpc         = 0.8 + rng.random() * 0.6      # 0.8 ~ 1.4 元
cost        = min(budget, round(clicks * cpc, 2))
mock_campaign_id = f"mock_{strategy.id}_{int(time.time())}"
status      = "running"
```

设计要点：

- **与平台无关**：当前模拟不区分 `douyin` / `wechat` / `weibo` / `xiaohongshu`，也不读取 `goal` 与受众；平台差异体现在 Agent 生成的策略本身（预算拆分、文案、出价、预估）。
- **成本封顶**：`cost = min(budget, clicks * cpc)`，保证模拟消耗不会超过总预算。
- **确定性**：同一 `strategy.id` 两次调用得到相同 `impressions` / `clicks` / `cost`，仅 `mock_campaign_id` 时间戳变化（由于数据库唯一约束且策略不可重复执行，不会产生冲突）。
- **未使用的策略字段**：`raw_json` 中的创意文案、阶段拆分、预估效果均不参与模拟投放计算。

## 4. 数据落库

`execution_results` 表（模型见 `backend/app/models/strategy.py`，迁移 `5902692f7ad1`）：

| 列 | 类型 | 约束 |
| :--- | :--- | :--- |
| `id` | int | PK |
| `strategy_id` | int | FK → `strategies.id`，UNIQUE |
| `mock_campaign_id` | varchar(64) | UNIQUE |
| `impressions` | int | 默认 0 |
| `clicks` | int | 默认 0 |
| `cost` | numeric(12,2) | 默认 0 |
| `status` | varchar(20) | 默认 `running` |

执行完成后：`execution_results` 新增一行，`strategies.status` 置为 `executed`；策略详情接口 `GET /api/v1/strategies/{id}` 通过 `selectinload(Strategy.execution_result)` 一并返回投放结果。

## 5. 测试覆盖

| 测试 | 位置 | 验证点 |
| :--- | :--- | :--- |
| `test_execute_strategy` | `backend/tests/test_api.py` | 执行成功返回模拟结果、落库、策略状态变为 `executed` |
| `test_execute_twice_400` | `backend/tests/test_api.py` | 同一策略重复执行返回 400 |

## 6. 已知限制（MVP 范围）

- 只返回首轮快照，无时间序列、无分日消耗、无学习期/赔付等真实投放概念；
- `status` 恒为 `running`，不存在 `paused` / `completed` / `rejected` 等状态流转；
- 无异步任务与回调机制（真实平台创建计划是异步审核）；
- 不校验策略内容的平台合规性（合规由 Agent 侧 RAG 与 Guardrails 负责）。

## 7. 接入真实平台的适配思路（规划，未实现）

若后续接入 Meta Marketing API / Google Ads API，建议保持 `/api/v1/strategies/{id}/execute` 契约不变，在 `mock_ad_platform` 同一层引入适配器接口：

```python
class AdPlatformAdapter(Protocol):
    def create_campaign(self, strategy: Strategy) -> dict: ...
    def fetch_metrics(self, campaign_id: str) -> dict: ...
```

概念映射参考：

| 本项目策略字段 | Meta Marketing API 对应概念 | Google Ads API 对应概念 |
| :--- | :--- | :--- |
| `platform` | 广告账户 / 版位（Facebook、Instagram 等） | Campaign 渠道类型 |
| `budget`、`daily_budget` | Campaign `daily_budget` / `lifetime_budget` | Campaign `budget_amount_micros` |
| `goal` | Campaign `objective`（OUTCOME_AWARENESS / OUTCOME_SALES / OUTCOME_TRAFFIC） | Campaign `advertising_channel_type` + 出价策略 |
| `audience` | AdSet `targeting` | AdGroup `targeting` / Audience |
| `ad_copies`（title/body/cta） | AdCreative | Responsive Search Ad |
| `bid_suggestion.mode` / `suggested_bid` | 出价策略 `bid_strategy` | Bidding Strategy |
| `phases` | 分阶段预算需由调度器拆分或人工调整 | 同左 |

接入时必须补充的能力（当前均未实现）：OAuth 凭据管理、请求限流与重试、异步审核状态轮询、指标回拉与对账、失败与拒审的原因落库、沙箱环境开关与真实花费防护。

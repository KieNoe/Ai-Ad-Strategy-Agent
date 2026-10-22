# 智能广告投放策略 Agent 数据库设计

## 1. ER 图（实体关系图）

```
erDiagram
    users ||--o{ strategies : "拥有"
    strategies ||--o{ tasks : "包含"
    strategies ||--|| execution_results : "对应"
    documents ||--o{ chunks : "切片"
    chunks ||--o{ rag_references : "被引用"

    users {
        int id PK
        string username
        string hashed_password
        datetime created_at
    }

    strategies {
        int id PK
        int user_id FK
        string goal_text
        string platform
        decimal budget
        string audience
        json raw_json
        string status
        datetime created_at
    }

    tasks {
        int id PK
        int strategy_id FK
        string step_name
        string tool_name
        json input_json
        json output_json
        int latency_ms
        string status
        datetime created_at
    }

    execution_results {
        int id PK
        int strategy_id FK
        string mock_campaign_id
        int impressions
        int clicks
        decimal cost
        string status
        datetime created_at
    }

    documents {
        int id PK
        string title
        string source_url
        text content
        datetime ingested_at
    }

    chunks {
        int id PK
        int document_id FK
        text content
        string embedding_id
        int chunk_index
    }
```

---

## 2. 核心表结构详情

### 2.1 `users` 用户表

| 字段名               | 类型           | 约束                 | 说明            |
| ----------------- | ------------ | ------------------ | ------------- |
| `id`              | INT          | PK, AUTO_INCREMENT | 用户ID          |
| `username`        | VARCHAR(64)  | UNIQUE, NOT NULL   | 用户名           |
| `hashed_password` | VARCHAR(255) | NOT NULL           | bcrypt 加密后的密码 |
| `created_at`      | DATETIME     | DEFAULT NOW()      | 注册时间          |

---

### 2.2 `strategies` 策略表（核心业务表）

| 字段名           | 类型            | 约束                        | 说明                                            |
| ------------- | ------------- | ------------------------- | --------------------------------------------- |
| `id`          | INT           | PK, AUTO_INCREMENT        | 策略ID                                          |
| `user_id`     | INT           | FK → users.id, NOT NULL   | 所属用户                                          |
| `goal_text`   | TEXT          | NOT NULL                  | 用户自然语言目标描述                                    |
| `platform`    | VARCHAR(32)   | NOT NULL                  | 投放平台（douyin/wechat/weibo/xiaohongshu）         |
| `budget`      | DECIMAL(12,2) | NOT NULL, CHECK > 100     | 总预算（元）                                        |
| `audience`    | VARCHAR(255)  | NOT NULL                  | 目标受众描述                                        |
| `goal`        | VARCHAR(32)   | NOT NULL                  | 营销目标（awareness/conversion/traffic）            |
| `constraints` | TEXT          | NULL                      | 额外约束条件                                        |
| `raw_json`    | JSON          | NOT NULL                  | Agent 生成的最终策略 JSON（符合 StrategySchema）         |
| `status`      | ENUM          | NOT NULL, DEFAULT 'draft' | 状态：draft/generating/confirmed/executed/failed |
| `created_at`  | DATETIME      | DEFAULT NOW()             | 创建时间                                          |
| `updated_at`  | DATETIME      | ON UPDATE NOW()           | 更新时间                                          |

**索引设计：**

- `INDEX idx_user_status (user_id, status)` — 支持历史记录页按用户+状态筛选
- `INDEX idx_created_at (created_at)` — 支持时间排序

---

### 2.3 `tasks` 日志表（Agent 执行步骤追踪）

| 字段名           | 类型          | 约束                           | 说明                                         |
| ------------- | ----------- | ---------------------------- | ------------------------------------------ |
| `id`          | INT         | PK, AUTO_INCREMENT           | 任务步骤ID                                     |
| `strategy_id` | INT         | FK → strategies.id, NOT NULL | 关联策略                                       |
| `step_name`   | VARCHAR(64) | NOT NULL                     | 步骤名称（如 "规划预算分配"）                           |
| `tool_name`   | VARCHAR(64) | NULL                         | 调用的工具名（如 `calculate_budget_split`）         |
| `input_json`  | JSON        | NULL                         | 工具入参                                       |
| `output_json` | JSON        | NULL                         | 工具返回结果                                     |
| `latency_ms`  | INT         | NULL                         | 工具执行耗时（毫秒）                                 |
| `status`      | ENUM        | NOT NULL, DEFAULT 'pending'  | 状态：pending/running/success/failed/retrying |
| `error_msg`   | TEXT        | NULL                         | 失败时的错误信息                                   |
| `retry_count` | INT         | DEFAULT 0                    | 重试次数                                       |
| `created_at`  | DATETIME    | DEFAULT NOW()                | 创建时间                                       |

**索引设计：**

- `INDEX idx_strategy_id (strategy_id)` — 支持按策略查询完整执行链
- `INDEX idx_status (status)` — 支持失败任务排查

---

### 2.4 `execution_results` 投放结果表

| 字段名                | 类型            | 约束                         | 说明                                  |
| ------------------ | ------------- | -------------------------- | ----------------------------------- |
| `id`               | INT           | PK, AUTO_INCREMENT         | 结果ID                                |
| `strategy_id`      | INT           | FK → strategies.id, UNIQUE | 关联策略（一对一）                           |
| `mock_campaign_id` | VARCHAR(128)  | NOT NULL                   | 模拟广告计划ID                            |
| `impressions`      | INT           | DEFAULT 0                  | 曝光量                                 |
| `clicks`           | INT           | DEFAULT 0                  | 点击量                                 |
| `cost`             | DECIMAL(12,2) | DEFAULT 0                  | 消耗金额                                |
| `ctr`              | DECIMAL(5,4)  | GENERATED                  | 点击率（clicks/impressions）             |
| `cpc`              | DECIMAL(8,2)  | GENERATED                  | 单次点击成本（cost/clicks）                 |
| `status`           | ENUM          | NOT NULL                   | 状态：pending/running/completed/failed |
| `executed_at`      | DATETIME      | DEFAULT NOW()              | 执行时间                                |

---

### 2.5 `documents` 知识库文档表

| 字段名           | 类型            | 约束                 | 说明     |
| ------------- | ------------- | ------------------ | ------ |
| `id`          | INT           | PK, AUTO_INCREMENT | 文档ID   |
| `title`       | VARCHAR(512)  | NOT NULL           | 文档标题   |
| `source_url`  | VARCHAR(1024) | UNIQUE             | 来源 URL |
| `content`     | LONGTEXT      | NOT NULL           | 原始全文   |
| `ingested_at` | DATETIME      | DEFAULT NOW()      | 入库时间   |

---

### 2.6 `chunks` 文档切片表

| 字段名            | 类型           | 约束                          | 说明                       |
| -------------- | ------------ | --------------------------- | ------------------------ |
| `id`           | INT          | PK, AUTO_INCREMENT          | 切片ID                     |
| `document_id`  | INT          | FK → documents.id, NOT NULL | 所属文档                     |
| `content`      | TEXT         | NOT NULL                    | 切片文本（约 500 字符 + 50 字符重叠） |
| `embedding_id` | VARCHAR(128) | NULL                        | 对应 ChromaDB 中的向量ID       |
| `chunk_index`  | INT          | NOT NULL                    | 在原文档中的顺序                 |

**索引设计：**

- `INDEX idx_document (document_id, chunk_index)` — 支持按文档顺序召回

---

## 3. 记忆数据存储设计

本项目采用**双轨记忆机制**，结构化偏好存 MySQL，高频会话存 Redis。

### 3.1 长期记忆（Redis 7）

| Key 模式                         | 类型     | Value 结构                                                                        | TTL  | 说明      |
| ------------------------------ | ------ | ------------------------------------------------------------------------------- | ---- | ------- |
| `user_pref:{user_id}`          | Hash   | `{platform: "douyin", budget_style: "conservative", copy_style: "short_video"}` | 30 天 | 用户偏好画像  |
| `session:{session_id}`         | List   | `[{role: "user", content: "..."}, {role: "assistant", content: "..."}]`         | 1 小时 | 短期会话上下文 |
| `strategy_cache:{strategy_id}` | String | JSON 序列化的策略对象                                                                   | 7 天  | 策略缓存    |

### 3.2 偏好写入与读取流程

```
写入（save_to_memory 工具）：
  Agent 识别用户确认过的偏好 → tools.py → redis.hset("user_pref:{user_id}", field, value)

读取（Planning 阶段）：
  agent.py run() → memory.load(user_id) → 注入提示词模板 → LLM 生成个性化策略
```

## 4. SQLAlchemy 2 模型实现要点

### 4.1 模型定义规范（Mapped[...] 风格）

```
# backend/app/models/strategy.py
from datetime import datetime
from decimal import Decimal
from sqlalchemy import String, DECIMAL, JSON, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from ..base import Base

class Strategy(Base):
    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    budget: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), nullable=False)
    audience: Mapped[str] = mapped_column(String(255), nullable=False)
    goal: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum("draft", "generating", "confirmed", "executed", "failed", name="strategy_status"),
        default="draft", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # 关系
    user: Mapped["User"] = relationship("User", back_populates="strategies")
    tasks: Mapped[list["Task"]] = relationship("Task", back_populates="strategy", cascade="all, delete-orphan")
    execution: Mapped["ExecutionResult"] = relationship("ExecutionResult", back_populates="strategy", uselist=False)
```

### 4.2 枚举类型统一管理

```
# backend/app/models/enums.py
from enum import Enum

class StrategyStatus(str, Enum):
    DRAFT = "draft"
    GENERATING = "generating"
    CONFIRMED = "confirmed"
    EXECUTED = "executed"
    FAILED = "failed"

class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    RETRYING = "retrying"
```

## 5. Alembic 迁移流程

```
cd backend

# 1. 初始化 Alembic（首次）
uv run alembic init alembic

# 2. 修改 alembic.ini 中的 sqlalchemy.url 为 mysql+aiomysql://...
# 或在 env.py 中读取 app.config.settings.DATABASE_URL

# 3. 自动生成迁移脚本
uv run alembic revision --autogenerate -m "init: users, strategies, tasks, execution_results"

# 4. 执行迁移
uv run alembic upgrade head

# 5. 后续变更
uv run alembic revision --autogenerate -m "add: documents and chunks for RAG"
uv run alembic upgrade head
```

---

## 6. 数据流向总结

```
用户提交表单
  → strategies 表 INSERT（status=draft）
  → Agent 主循环启动
    → tasks 表逐条 INSERT（每步工具调用）
    → Redis 读写长期记忆
    → ChromaDB 检索 RAG 片段
  → strategies 表 UPDATE raw_json（status=confirmed）
  → 用户确认执行
    → Mock 广告平台 API 调用
    → execution_results 表 INSERT
    → strategies 表 UPDATE（status=executed）
```

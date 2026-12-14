"""策略与认证接口集成测试（开发指南 10.1 分层 / 10.2 必测场景）。"""

import json

import pytest
from conftest import build_valid_strategy_json
from httpx import AsyncClient

BASE = "/api/v1"

# 集成测试：真实 MySQL + mock DeepSeek（10.3）+ 禁用 RAG（验证工具降级链路）
pytestmark = pytest.mark.usefixtures("clean_db", "mock_llm", "no_rag")


# ---------- 工具函数 ----------


async def register(client: AsyncClient, username: str = "tester") -> str:
    """注册用户并返回 JWT。"""
    resp = await client.post(
        f"{BASE}/auth/register",
        json={"username": username, "password": "secret123"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["code"] == 0 and body["msg"] == "ok"
    return body["data"]["token"]


def auth_header(token: str) -> dict[str, str]:
    """构造 Authorization 头。"""
    return {"Authorization": f"Bearer {token}"}


def parse_sse_events(raw: str) -> list[tuple[str, dict]]:
    """解析 SSE 文本为 (event, data) 列表。"""
    events: list[tuple[str, dict]] = []
    for block in raw.split("\n\n"):
        if not block.strip():
            continue
        event, data = "log", {}
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data = json.loads(line[len("data:"):].strip())
        events.append((event, data))
    return events


def generate_payload(**overrides) -> dict:
    """构造合法的 GenerateRequest（5.3），支持字段覆盖。"""
    payload = {
        "platform": "douyin",
        "budget": 10000,
        "duration_days": 10,
        "audience": "18-30岁都市白领",
        "goal": "conversion",
    }
    payload.update(overrides)
    return payload


async def generate_strategy(client: AsyncClient, token: str, **overrides) -> dict:
    """执行 SSE 生成并返回 result 事件的 data。"""
    resp = await client.post(
        f"{BASE}/strategies/generate",
        json=generate_payload(**overrides),
        headers=auth_header(token),
    )
    assert resp.status_code == 200, resp.text
    events = parse_sse_events(resp.text)
    results = [data for event, data in events if event == "result"]
    assert results, f"未收到 result 事件: {resp.text}"
    return results[-1]


# ---------- 认证 ----------


@pytest.mark.asyncio
async def test_register_then_login(client: AsyncClient) -> None:
    """注册返回 token；登录成功且返回同一用户名。"""
    token = await register(client, "alice")
    assert token

    resp = await client.post(
        f"{BASE}/auth/login",
        json={"username": "alice", "password": "secret123"},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["user"]["username"] == "alice"


@pytest.mark.asyncio
async def test_duplicate_register_conflict(client: AsyncClient) -> None:
    """重复用户名注册返回 409（5.1 错误码）。"""
    await register(client, "bob")
    resp = await client.post(
        f"{BASE}/auth/register",
        json={"username": "bob", "password": "secret123"},
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == 409


@pytest.mark.asyncio
async def test_login_wrong_password_401(client: AsyncClient) -> None:
    """密码错误返回 401。"""
    await register(client, "carol")
    resp = await client.post(
        f"{BASE}/auth/login",
        json={"username": "carol", "password": "wrong-pass"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 401


@pytest.mark.asyncio
async def test_missing_token_401(client: AsyncClient) -> None:
    """未携带 Token 访问受保护接口返回 401。"""
    resp = await client.get(f"{BASE}/strategies")
    assert resp.status_code == 401
    assert resp.json()["code"] == 401


@pytest.mark.asyncio
async def test_invalid_token_401(client: AsyncClient) -> None:
    """伪造 Token 返回 401。"""
    resp = await client.get(
        f"{BASE}/strategies", headers=auth_header("invalid.token.value")
    )
    assert resp.status_code == 401


# ---------- 策略生成（SSE） ----------


@pytest.mark.asyncio
async def test_generate_strategy_sse_flow(client: AsyncClient) -> None:
    """SSE 全流程：log/task/result 事件齐全，策略结构完整并落库。"""
    token = await register(client, "gen_user")
    result = await generate_strategy(client, token)

    assert "strategy_id" in result
    strategy = result["strategy"]
    assert strategy["platform"] == "douyin"
    assert strategy["budget"] == 10000
    assert strategy["daily_budget"] == 1000.0
    assert len(strategy["ad_copies"]) == 3
    assert strategy["phases"]

    # 详情接口应看到任务链与 raw_json（llm_plan + 4 工具 + llm_finalize）
    resp = await client.get(
        f"{BASE}/strategies/{result['strategy_id']}", headers=auth_header(token)
    )
    assert resp.status_code == 200
    detail = resp.json()["data"]
    assert detail["raw_json"]["goal"] == "conversion"
    tool_steps = {t["step_name"] for t in detail["tasks"] if t["tool_name"]}
    assert tool_steps == {
        "query_platform_policy",
        "calculate_budget_split",
        "generate_ad_copy",
        "estimate_performance",
    }


@pytest.mark.asyncio
async def test_generate_budget_below_minimum_422(client: AsyncClient) -> None:
    """预算低于 100 触发 422 校验失败（5.3 JSON Schema）。"""
    token = await register(client, "gen_user2")
    resp = await client.post(
        f"{BASE}/strategies/generate",
        json=generate_payload(budget=50),
        headers=auth_header(token),
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == 422


@pytest.mark.asyncio
async def test_generate_invalid_platform_422(client: AsyncClient) -> None:
    """非法平台枚举触发 422。"""
    token = await register(client, "gen_user3")
    resp = await client.post(
        f"{BASE}/strategies/generate",
        json=generate_payload(platform="tiktok"),
        headers=auth_header(token),
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_generate_unauthorized_401(client: AsyncClient) -> None:
    """未认证调用 SSE 生成返回 401（10.2 认证失败场景）。"""
    resp = await client.post(
        f"{BASE}/strategies/generate", json=generate_payload()
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 401


@pytest.mark.asyncio
async def test_generate_fallback_after_max_retries(
    client: AsyncClient, mock_llm
) -> None:
    """连续解析失败走规则降级：result 事件仍是可用策略并落库（10.2/8.1 方案四）。"""
    token = await register(client, "fallback_user")
    mock_llm(responses=["不是JSON", "还是不是", "依然不是", "最后一次也不是"])

    resp = await client.post(
        f"{BASE}/strategies/generate",
        json=generate_payload(),
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    events = parse_sse_events(resp.text)
    messages = [p["message"] for t, p in events if t == "log"]
    assert any("降级" in message for message in messages)

    results = [data for event, data in events if event == "result"]
    strategy = results[-1]["strategy"]
    assert strategy["daily_budget"] == 1000  # 规则模板：10000 / 10 天
    assert strategy["platform"] == "douyin"

    # 降级结果同样落库（前端历史可见）
    detail = await client.get(
        f"{BASE}/strategies/{results[-1]['strategy_id']}",
        headers=auth_header(token),
    )
    assert detail.json()["data"]["raw_json"]["daily_budget"] == 1000


@pytest.mark.asyncio
async def test_generate_retry_then_success(client: AsyncClient, mock_llm) -> None:
    """首轮 markdown 垃圾输出 → 重试后成功（10.2 JSON 解析失败重试场景）。"""
    token = await register(client, "retry_user")
    valid = build_valid_strategy_json()
    mock_llm(responses=[f"```json\n{valid[:80]}", valid])

    resp = await client.post(
        f"{BASE}/strategies/generate",
        json=generate_payload(),
        headers=auth_header(token),
    )
    assert resp.status_code == 200
    events = parse_sse_events(resp.text)
    assert any("重试" in p["message"] for t, p in events if t == "log")
    results = [data for event, data in events if event == "result"]
    assert results[-1]["strategy"]["daily_budget"] == 1000


# ---------- 列表 / 详情 / 执行 ----------


@pytest.mark.asyncio
async def test_strategy_list_pagination(client: AsyncClient) -> None:
    """历史列表分页：两条策略按创建倒序返回。"""
    token = await register(client, "list_user")
    first = await generate_strategy(client, token)
    second = await generate_strategy(client, token)

    resp = await client.get(
        f"{BASE}/strategies", params={"page": 1, "size": 10}, headers=auth_header(token)
    )
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["data"]]
    assert ids == [second["strategy_id"], first["strategy_id"]]


@pytest.mark.asyncio
async def test_strategy_detail_not_found_404(client: AsyncClient) -> None:
    """访问不存在（或他人）的策略返回 404。"""
    token = await register(client, "nf_user")
    resp = await client.get(f"{BASE}/strategies/999999", headers=auth_header(token))
    assert resp.status_code == 404
    assert resp.json()["code"] == 404


@pytest.mark.asyncio
async def test_strategy_isolated_between_users(client: AsyncClient) -> None:
    """用户 A 的策略对用户 B 不可见（数据隔离）。"""
    token_a = await register(client, "user_a")
    token_b = await register(client, "user_b")
    result = await generate_strategy(client, token_a)

    resp = await client.get(
        f"{BASE}/strategies/{result['strategy_id']}", headers=auth_header(token_b)
    )
    assert resp.status_code == 404

    resp = await client.get(f"{BASE}/strategies", headers=auth_header(token_b))
    assert resp.json()["data"] == []


@pytest.mark.asyncio
async def test_execute_strategy(client: AsyncClient) -> None:
    """执行模拟投放：返回模拟结果且状态变为 executed。"""
    token = await register(client, "exec_user")
    result = await generate_strategy(client, token)

    resp = await client.post(
        f"{BASE}/strategies/{result['strategy_id']}/execute", headers=auth_header(token)
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["mock_campaign_id"].startswith("mock_")
    assert data["impressions"] > 0
    assert data["clicks"] > 0
    # Pydantic v2 将 Decimal 序列化为字符串，比较前需转换
    assert float(data["cost"]) <= 10000

    resp = await client.get(
        f"{BASE}/strategies/{result['strategy_id']}", headers=auth_header(token)
    )
    assert resp.json()["data"]["status"] == "executed"


@pytest.mark.asyncio
async def test_execute_twice_400(client: AsyncClient) -> None:
    """重复执行返回 400。"""
    token = await register(client, "exec_user2")
    result = await generate_strategy(client, token)

    for _ in range(2):
        resp = await client.post(
            f"{BASE}/strategies/{result['strategy_id']}/execute",
            headers=auth_header(token),
        )
    assert resp.status_code == 400
    assert resp.json()["code"] == 400

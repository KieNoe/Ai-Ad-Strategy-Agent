"""长短期记忆（开发指南 7.1 [3]，位于 core/memory.py）。

- 短期记忆：单次 run() 内的步骤历史（列表，随请求生命周期存在）；
- 长期记忆：Redis 存储用户偏好（`preferences:{user_id}` 列表）。
Redis 不可用时降级为内存字典并记录告警，绝不让 Agent 主循环崩溃。
"""

import logging
from typing import Any

import redis

from app.config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

# Redis 不可用时的内存降级存储（进程级）
_memory_fallback: dict[int, list[str]] = {}
_cache_fallback: dict[str, str] = {}

MAX_PREFERENCES = 20


class Memory:
    """用户长期偏好存储（Redis 优先，失败降级内存）。"""

    def __init__(self, client: redis.Redis | None = None) -> None:
        self._redis: redis.Redis | None = None
        if client is not None:
            self._redis = client
        else:
            try:
                self._redis = redis.Redis.from_url(
                    settings.redis_url, decode_responses=True
                )
                self._redis.ping()
            except redis.RedisError as exc:
                logger.warning("Redis 不可用，长期记忆降级为内存存储：%s", exc)
                self._redis = None

    @staticmethod
    def _key(user_id: int) -> str:
        return f"preferences:{user_id}"

    def save_preference(self, user_id: int, preference: str) -> None:
        """保存一条用户偏好（保留最近 MAX_PREFERENCES 条）。"""
        if self._redis is not None:
            try:
                self._redis.rpush(self._key(user_id), preference)
                self._redis.ltrim(self._key(user_id), -MAX_PREFERENCES, -1)
                return
            except redis.RedisError as exc:
                logger.warning("Redis 写入失败，降级内存：%s", exc)
        _memory_fallback.setdefault(user_id, []).append(preference)
        del _memory_fallback[user_id][:-MAX_PREFERENCES]

    def get_preferences(self, user_id: int, limit: int = 10) -> list[str]:
        """读取用户最近若干条偏好。"""
        if self._redis is not None:
            try:
                return self._redis.lrange(self._key(user_id), -limit, -1)
            except redis.RedisError as exc:
                logger.warning("Redis 读取失败，降级内存：%s", exc)
        return list(_memory_fallback.get(user_id, []))[-limit:]

    def clear(self, user_id: int) -> None:
        """清空用户偏好。"""
        if self._redis is not None:
            try:
                self._redis.delete(self._key(user_id))
                return
            except redis.RedisError as exc:
                logger.warning("Redis 删除失败，降级内存：%s", exc)
        _memory_fallback.pop(user_id, None)

    # ---------- 通用 JSON 缓存（RAG 检索上下文等，见 8.3） ----------

    def get_json(self, key: str) -> str | None:
        """读取 JSON/文本缓存；未命中返回 None。"""
        if self._redis is not None:
            try:
                return self._redis.get(key)
            except redis.RedisError as exc:
                logger.warning("Redis 读取失败，降级为空：%s", exc)
                return None
        return _cache_fallback.get(key)

    def set_json(self, key: str, value: str, ttl: int | None = None) -> None:
        """写入 JSON/文本缓存（带 TTL）。"""
        if self._redis is not None:
            try:
                self._redis.set(key, value, ex=ttl)
                return
            except redis.RedisError as exc:
                logger.warning("Redis 写入失败，降级内存：%s", exc)
        _cache_fallback[key] = value


_memory: Memory | None = None


def get_memory() -> Memory:
    """进程级单例（惰性初始化，避免导入即连接 Redis）。"""
    global _memory
    if _memory is None:
        _memory = Memory()
    return _memory


def build_short_term_history(
    steps: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """构造短期记忆（本会话的步骤 + 结果历史）。"""
    return [{"step": step, "result": step.get("result")} for step in steps]

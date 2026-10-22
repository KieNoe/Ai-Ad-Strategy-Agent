"""SSE 事件格式化：`event: <type>\\ndata: <json>\\n\\n`（前端 utils/sse.ts 按此解析）。"""

import json


def format_sse(event: str, data: dict) -> str:
    """将一个事件序列化为 SSE 协议文本（`ensure_ascii=False` 保证中文可读）。"""
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"

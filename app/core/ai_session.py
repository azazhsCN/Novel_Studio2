"""AI 请求的会话标识（OpenCode Go 的 x-opencode-session 请求头）

OpenCode Go 要求客户端在每次 AI 请求里带上稳定的会话 ID（`x-opencode-session`），
缺失会直接被网关拒绝（HTTP 400 MissingSessionID）；网关用它做路由与提示词缓存。

本应用把「一个小说项目」视为一段持续的会话：同一项目的导入分析、规划、写作、
改稿、审计、补丁生成等所有 AI 请求都共用同一个会话 ID，且该 ID 由 novel_id
稳定派生（UUIDv5，重启后不变、不含明文项目名）。

请求处理期间由 ASGI 中间件把当前会话 ID 写入 ContextVar，api_client 读取后
放进请求头；非小说路径的请求（如 /api/health）不设置，由 api_client 使用
进程级的兜底会话 ID。
"""
import re
import uuid
from contextvars import ContextVar
from urllib.parse import unquote

# 固定命名空间：Novel Studio2 的小说项目会话（改它会让所有项目的会话 ID 变化）
_SESSION_NAMESPACE = uuid.UUID("f6ff64bb-a177-59e9-a508-afb0d4b94388")

_current_session: ContextVar[str] = ContextVar("novel_studio2_ai_session", default="")

# /api/novels/{novel_id} 或 /api/novels/{novel_id}/...
_NOVEL_PATH_RE = re.compile(r"^/api/novels/([^/]+)(?:/|$)")


def novel_session_id(novel_id: str) -> str:
    """把小说项目 ID 映射为稳定的会话 UUID（同一项目永远得到同一个值）"""
    return str(uuid.uuid5(_SESSION_NAMESPACE, str(novel_id)))


def get_current_session_id() -> str:
    """取当前请求上下文的 AI 会话 ID；不在小说请求内时返回空串"""
    return _current_session.get()


def set_current_session_id(session_id: str):
    return _current_session.set(session_id or "")


def reset_current_session_id(token) -> None:
    _current_session.reset(token)


def session_id_from_path(path: str) -> str:
    """从 `/api/novels/{novel_id}/...` 路径解析出该项目的会话 ID；其它路径返回空串"""
    match = _NOVEL_PATH_RE.match(path or "")
    if not match:
        return ""
    return novel_session_id(unquote(match.group(1)))


class AISessionMiddleware:
    """纯 ASGI 中间件：为每个请求设置会话 ContextVar

    必须是纯 ASGI（而不是 BaseHTTPMiddleware）：整个响应体（包括 SSE 流）
    都在 `await self.app(...)` 之内产生，所以流式生成期间 ContextVar 一直有效。
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        token = set_current_session_id(session_id_from_path(scope.get("path", "")))
        try:
            await self.app(scope, receive, send)
        finally:
            reset_current_session_id(token)

"""AI 接口客户端（OpenAI 兼容；可选 OpenCode Go 订阅）

除了收发请求，这里还负责两件事：
1. **连接失败自动重试**：third-party 中转端点偶发 reset/超时（实测报错
   `All connection attempts failed`），对"尚未产出任何内容"的失败按退避重试；
2. **错误信息可读**：把 httpx 的英文连接错误包装成带操作提示的中文异常
   （`ApiConnectionError`），原异常挂在 `__cause__` 上供日志排查。

OpenCode Go 订阅（https://opencode.ai/docs/console/go/）的接入差异：
- OpenAI 兼容 base_url：`https://opencode.ai/inference/go/openai/v1`
- doc 要求客户端**用自己的 User-Agent 表明身份**（不能用 httpx 等 HTTP 库默认名），
  并且**每次会话带稳定的 `x-opencode-session` 头**——现在网关会直接拒绝缺失该头的
  请求（HTTP 400 MissingSessionID）。会话 ID 由 app/core/ai_session.py 提供，
  同一小说项目共用一个（稳定 UUIDv5，重启不变）。
- `thinking` 是 DeepSeek 专有字段：只有 DeepSeek 系列模型才发送；其它模型改用可选的
  `api.reasoning_effort`（默认不发，交给服务端默认）。
- `GET {usage_url}` 可查 5 小时 / 每周 / 每月的限额用量（get_opencode_go_usage）。
"""
import asyncio
import json
import logging
import uuid

import httpx

from app.core.ai_session import get_current_session_id
from app.core.config import load_config, reload_config

logger = logging.getLogger(__name__)

# OpenCode Go 订阅的 OpenAI 兼容端点与用量查询端点（官方文档：opencode.ai/docs/console/go）
OPENCODE_GO_BASE_URL = "https://opencode.ai/inference/go/openai/v1"
OPENCODE_GO_USAGE_URL = "https://opencode.ai/inference/go/v1/usage"

# 可重试的异常：连接类 + 上游 429/5xx（此时尚未产出任何内容，重试安全）
_RETRYABLE_EXCEPTIONS = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.ReadTimeout,
    httpx.WriteTimeout,
    httpx.PoolTimeout,
    httpx.RemoteProtocolError,
    httpx.ReadError,
    httpx.WriteError,
)
_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class ApiConnectionError(RuntimeError):
    """AI 接口连接失败（网络/代理/端点不可达、认证或配额错误），消息面向用户可读"""


def _app_version() -> str:
    """应用版本号（用于 User-Agent）；延迟导入避免循环引用"""
    try:
        from app.main import APP_VERSION
        return str(APP_VERSION)
    except Exception:
        return "dev"


def client_user_agent() -> str:
    """本客户端自己的身份标识（OpenCode Go 要求不要用 HTTP 库默认 UA）"""
    return f"Novel-Studio2/{_app_version()}"


def is_opencode_go_base_url(url: str) -> bool:
    """base_url 是否指向 OpenCode Go 的推理端点（兼容新旧路径）"""
    lowered = (url or "").lower()
    return "opencode.ai/inference/go" in lowered or "opencode.ai/zen/go" in lowered


def _as_bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, _RETRYABLE_EXCEPTIONS):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _RETRYABLE_STATUS
    return False


def _extract_http_error(resp) -> tuple[str, str]:
    """解析 OpenAI / OpenCode Console 风格的错误体，返回 (error.type, error.message)

    常见形态：
    - {"error": {"type": "authentication_error", "message": "Invalid credential"}}
    - {"type": "error", "error": {"type": "EntitlementError", "message": "..."}}
    - {"detail": "..."}（FastAPI 风格）
    """
    try:
        body = resp.json()
    except Exception:
        return "", (getattr(resp, "text", "") or "")[:200]
    if not isinstance(body, dict):
        return "", str(body)[:200]
    err = body.get("error")
    if isinstance(err, dict):
        return str(err.get("type") or ""), str(err.get("message") or "")
    if isinstance(err, str):
        return "", err
    detail = body.get("detail")
    if isinstance(detail, dict):
        return str(detail.get("type") or ""), str(detail.get("message") or "")
    if detail:
        return str(body.get("type") or ""), str(detail)
    return str(body.get("type") or ""), str(body.get("message") or "")[:300]


def _friendly_error(exc: Exception) -> ApiConnectionError:
    """把底层异常包装成可读错误，并保留原始异常链"""
    if isinstance(exc, httpx.HTTPStatusError):
        resp = exc.response
        code = resp.status_code
        err_type, message = _extract_http_error(resp)
        suffix = f"（{err_type}）" if err_type else ""

        # OpenCode Go 已改为强制校验会话头：缺失会直接 400 MissingSessionID
        if err_type == "MissingSessionID":
            return ApiConnectionError(
                "OpenCode Go 拒绝了请求：缺少 x-opencode-session 会话头（400 MissingSessionID）。"
                "这通常是客户端版本过旧——请更新到带会话标识的版本；"
                "当前请求未带上会话 ID，网关无法做路由与提示词缓存。"
            )
        if code == 401:
            return ApiConnectionError(
                f"AI 接口认证失败（401）{suffix}：{message or 'API Key 无效或已过期'}。"
                "请检查 config.yaml 的 api.api_key：使用 OpenCode Go 时请填 OpenCode Console 里"
                "有效的个人 API Key 或服务账号 Key（OpenCode Go 需要订阅 Key，普通余额 Key 不行）。"
            )
        if code == 402:
            return ApiConnectionError(
                f"AI 接口余额不足（402）{suffix}：{message or '需要充值'}。"
                "请到对应的服务商控制台充值，或在 OpenCode Go 页面开启 Use balance。"
            )
        if code == 403:
            hint = ""
            if "entitlement" in err_type.lower() or "subscription" in message.lower():
                hint = ("请确认 OpenCode Go 订阅仍在有效期内，且所选模型 ID 在订阅范围内"
                        "（模型列表：https://opencode.ai/inference/go/v1/models）。")
            return ApiConnectionError(
                f"AI 接口拒绝访问（403）{suffix}：{message or '无权访问该模型'}。{hint}"
            )
        if code == 429:
            retry_after = resp.headers.get("Retry-After") if resp.headers else None
            wait_hint = f"（服务端建议等待 {retry_after} 秒）" if retry_after else ""
            return ApiConnectionError(
                f"AI 接口用量受限（429）{suffix}：{message or '请求过于频繁或已达限额'}{wait_hint}。"
                "若使用 OpenCode Go：5 小时 / 每周 / 每月任一份限额用尽都会返回此错误，"
                "可在页面侧栏查看用量，等额度重置后再试。"
            )
        return ApiConnectionError(f"AI 接口返回 {code}{suffix}：{message or '无详细信息'}")
    if isinstance(exc, _RETRYABLE_EXCEPTIONS):
        return ApiConnectionError(
            f"无法连接 AI 接口（网络或代理问题）：{exc or type(exc).__name__}。"
            "请检查本机网络/代理设置后重试；若持续失败，可更换 config.yaml 的 api.base_url"
        )
    return ApiConnectionError(f"AI 接口调用失败：{exc}")


class APIClient:
    """可配置的AI API客户端，兼容OpenAI接口格式"""

    def __init__(self):
        # 没有请求上下文时的兜底会话 ID（进程级稳定；由中间件覆盖为按小说项目的 ID）
        self._fallback_session_id = str(uuid.uuid4())
        self._reload_config()

    def _reload_config(self):
        cfg = load_config()["api"]
        self.provider = str(cfg.get("provider") or "openai_compatible").strip().lower().replace("-", "_")
        self.base_url = (cfg["base_url"] or "").rstrip("/")
        self.api_key = cfg.get("api_key", "")
        self.model = cfg.get("model", "")
        self.max_tokens = cfg.get("max_tokens", 8192)
        self.temperature = cfg.get("temperature", 0.8)
        self.system_prompt = cfg.get("system_prompt", "")

        # OpenCode Go：显式 provider: opencode_go，或 base_url 指向 Go 推理端点时自动识别
        # （用户只改 base_url 也能用，不必记住两个开关）
        self.opencode_go = (
            self.provider == "opencode_go" or is_opencode_go_base_url(self.base_url)
        )
        # 只在显式指定 opencode_go 且 base_url 仍是示例占位时才套用官方端点；
        # 用户自己填了 base_url 就尊重它（可能是自建网关 / 旧路径）。
        if self.provider == "opencode_go" and (
            not self.base_url or "api.example.com" in self.base_url
        ):
            self.base_url = OPENCODE_GO_BASE_URL

        # 可选：OpenCode Go 的 reasoning_effort（low / medium / high / max；留空=不发送）
        effort = str(cfg.get("reasoning_effort") or "").strip().lower()
        self.reasoning_effort = effort if effort in ("low", "medium", "high", "max") else ""

        # 连接失败重试次数与退避基数（config.yaml: api.max_retries / api.retry_delay_seconds）
        try:
            self.max_retries = max(0, min(int(cfg.get("max_retries", 2)), 5))
        except (TypeError, ValueError):
            self.max_retries = 2
        try:
            self.retry_delay = max(0.0, min(float(cfg.get("retry_delay_seconds", 1.5)), 30.0))
        except (TypeError, ValueError):
            self.retry_delay = 1.5
        # 思考模式开关（config.yaml: api.thinking），默认关闭。
        # 官方文档：DeepSeek-V4.1-Flash 默认开启思考模式（effort=high）；
        # 但思考模式下 temperature 不生效，而本项目正文生成依赖 temperature 控制文风，
        # 且长文本生成越快越好，故默认走非思考模式。
        # 参见 https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/
        # 在 OpenCode Go 下该字段只对 DeepSeek 系列模型发送（其它模型没有这个参数）。
        self.thinking = _as_bool(cfg.get("thinking", False))

    def reload(self):
        """强制重新加载配置"""
        reload_config()
        self._reload_config()

    # ---------- 请求头 ----------
    def _resolve_session_id(self, session_id: str = None) -> str:
        """当前 AI 会话 ID：显式传入 > 请求上下文（按小说项目派生）> 进程级兜底"""
        return session_id or get_current_session_id() or self._fallback_session_id

    def _headers(self, session_id: str = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            # OpenCode Go 要求客户端自己的 User-Agent（而非 HTTP 库默认名）
            "User-Agent": client_user_agent(),
        }
        if self.opencode_go:
            # 缺失该头会被网关拒绝（400 MissingSessionID）；同一小说项目稳定不变
            headers["x-opencode-session"] = self._resolve_session_id(session_id)
        return headers

    def _payload(self, user_message: str, system_prompt: str = None,
                 temperature: float = None, max_tokens: int = None,
                 stream: bool = False) -> dict:
        messages = []
        sys_prompt = system_prompt or self.system_prompt
        if sys_prompt:
            messages.append({"role": "system", "content": sys_prompt})
        messages.append({"role": "user", "content": user_message})

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
            "stream": stream,
        }

        model_lower = (self.model or "").lower()
        if self.opencode_go:
            # OpenCode Go：thinking 是 DeepSeek 专有字段，只有 DeepSeek 系列模型才发；
            # 其它模型发它可能被上游判为未知参数。通用推理强度用 reasoning_effort 表达。
            if model_lower.startswith("deepseek"):
                payload["thinking"] = {"type": "enabled" if self.thinking else "disabled"}
                # DeepSeek 文档：关闭思考时不得同时传 reasoning_effort
                if self.reasoning_effort and self.thinking:
                    payload["reasoning_effort"] = self.reasoning_effort
            elif self.reasoning_effort:
                payload["reasoning_effort"] = self.reasoning_effort
        else:
            # OpenAI 兼容端点（DeepSeek 官方 / 第三方中转）：保持原有行为
            # 思考模式：disabled 关闭 / enabled 开启；关闭时不得同时传 reasoning_effort
            payload["thinking"] = {"type": "enabled" if self.thinking else "disabled"}
            if self.reasoning_effort and self.thinking:
                payload["reasoning_effort"] = self.reasoning_effort
        return payload

    async def chat(self, user_message: str, system_prompt: str = None,
                   temperature: float = None, max_tokens: int = None,
                   stats: dict = None, session_id: str = None) -> str:
        """发送聊天请求，返回AI回复文本（连接失败自动重试）

        stats：可选字典，用于回传 finish_reason / usage（判断是否因长度被截断）
        session_id：可选的 OpenCode Go 会话 ID；不传则从请求上下文 / 进程兜底取
        """
        url = f"{self.base_url}/chat/completions"
        payload = self._payload(user_message, system_prompt, temperature, max_tokens, stream=False)
        headers = self._headers(session_id)

        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=600.0) as client:
                    resp = await client.post(url, json=payload, headers=headers)
                    resp.raise_for_status()
                    data = resp.json()
                if stats is not None:
                    choice = (data.get("choices") or [{}])[0]
                    stats["finish_reason"] = choice.get("finish_reason", "")
                    stats["usage"] = data.get("usage") or {}
                return data["choices"][0]["message"]["content"]
            except Exception as e:
                if attempt < self.max_retries and _is_retryable(e):
                    delay = self.retry_delay * (2 ** attempt)
                    logger.warning(
                        f"AI 接口调用失败（第{attempt + 1}次）：{type(e).__name__}: {e}；"
                        f"{delay:.1f}s 后重试"
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.error(f"AI 接口调用失败（已尝试{attempt + 1}次）：{type(e).__name__}: {e}")
                raise _friendly_error(e) from e

    async def chat_stream(self, user_message: str, system_prompt: str = None,
                          temperature: float = None, max_tokens: int = None,
                          stats: dict = None, session_id: str = None):
        """流式聊天请求，yield每个token（尚未产出内容前失败会自动重试）

        stats：可选字典，用于回传 finish_reason（"length" 表示被输出上限截断）
        注意：一旦已经 yield 过内容就不再重试，否则会在界面上产生重复文本。
        """
        url = f"{self.base_url}/chat/completions"
        payload = self._payload(user_message, system_prompt, temperature, max_tokens, stream=True)
        headers = self._headers(session_id)

        for attempt in range(self.max_retries + 1):
            yielded_any = False
            try:
                async with httpx.AsyncClient(timeout=600.0) as client:
                    async with client.stream("POST", url, json=payload, headers=headers) as resp:
                        # 错误响应要先读出来，才能解析成可读的错误信息
                        if getattr(resp, "status_code", 200) >= 400:
                            await resp.aread()
                        resp.raise_for_status()
                        async for line in resp.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            line = line[6:]
                            if line.strip() == "[DONE]":
                                break
                            try:
                                chunk = json.loads(line)
                                choice = (chunk.get("choices") or [{}])[0]
                                if stats is not None and choice.get("finish_reason"):
                                    stats["finish_reason"] = choice.get("finish_reason")
                                content = choice.get("delta", {}).get("content", "")
                            except (json.JSONDecodeError, KeyError, IndexError):
                                continue
                            if content:
                                yielded_any = True
                                yield content
                return
            except Exception as e:
                if yielded_any or attempt >= self.max_retries or not _is_retryable(e):
                    logger.error(
                        f"AI 流式接口失败（已尝试{attempt + 1}次，已产出内容={yielded_any}）："
                        f"{type(e).__name__}: {e}"
                    )
                    raise _friendly_error(e) from e
                delay = self.retry_delay * (2 ** attempt)
                logger.warning(
                    f"AI 流式接口连接失败（第{attempt + 1}次）：{type(e).__name__}: {e}；"
                    f"{delay:.1f}s 后重试"
                )
                await asyncio.sleep(delay)
                if stats is not None:
                    stats.pop("finish_reason", None)

    # ---------- OpenCode Go 用量查询 ----------
    async def get_opencode_go_usage(self) -> dict:
        """查询 OpenCode Go 订阅的限额用量（5 小时 rolling / 每周 weekly / 每月 monthly）

        返回服务端原始 JSON：{"usage": {"rolling": {"status","percent","resetsAt"}, ...}}
        仅 OpenCode Go 模式可用；认证失败会抛 ApiConnectionError（中文可读）。
        """
        if not self.opencode_go:
            raise ApiConnectionError("当前未使用 OpenCode Go，无法查询其用量限额")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": client_user_agent(),
        }
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(OPENCODE_GO_USAGE_URL, headers=headers)
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            raise _friendly_error(e) from e


# 全局单例
api_client = APIClient()

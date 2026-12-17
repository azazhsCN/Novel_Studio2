"""Novel_Studio2 主应用入口"""
import logging
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request
from pathlib import Path

from app.api import novels, chapters, audit
from app.core.ai_session import AISessionMiddleware

# 版本号单一来源：前端侧边栏、FastAPI 元数据与 /api/health 三处保持一致
APP_VERSION = "26.10.19"

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

app = FastAPI(title="Novel_Studio2", version=APP_VERSION)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# AI 会话上下文：把 /api/novels/{novel_id}/... 的请求映射为稳定的会话 ID，
# 供 OpenCode Go 的 x-opencode-session 请求头使用（必须是纯 ASGI 中间件，流式响应期间才有效）
app.add_middleware(AISessionMiddleware)

# 注册路由
app.include_router(novels.router)
app.include_router(chapters.router)
app.include_router(audit.router)

# 模板
templates_dir = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": APP_VERSION}


@app.get("/api/opencode-go/usage")
async def opencode_go_usage():
    """OpenCode Go 订阅的用量限额（5 小时 / 每周 / 每月）

    仅当 api.provider 为 opencode_go（或 base_url 指向 Go 推理端点）时可用；
    其它配置返回 404，前端据此隐藏用量显示。
    """
    from app.core.api_client import api_client, ApiConnectionError
    if not getattr(api_client, "opencode_go", False):
        raise HTTPException(status_code=404, detail="当前未使用 OpenCode Go")
    try:
        return await api_client.get_opencode_go_usage()
    except ApiConnectionError as e:
        raise HTTPException(status_code=502, detail=str(e))

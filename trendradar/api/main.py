import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from trendradar.api.routes import hotlist, trends, websocket, ai, alerts, article, status
from trendradar.api.state import initialize_storage_manager
from trendradar.api.scheduler import (
    fetch_and_broadcast,
    start_scheduler,
    stop_scheduler,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 前端构建产物目录（trend-fro/dist）。存在则由后端同源托管，
# 否则只提供 API（开发时用 vite dev server）。
PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIST = PROJECT_ROOT / "trend-fro" / "dist"
SINGLE_FILE = PROJECT_ROOT / "黔舆监控-单文件版.html"


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_storage_manager()
    start_scheduler(interval_minutes=3)
    # 云端冷启动 / 容器重启后立即抓一轮，避免首屏打开要等一个抓取周期。
    startup_fetch = asyncio.create_task(fetch_and_broadcast())
    logger.info("TrendRadar API started")
    yield
    startup_fetch.cancel()
    try:
        await startup_fetch
    except asyncio.CancelledError:
        pass
    stop_scheduler()
    logger.info("TrendRadar API shutdown")


app = FastAPI(
    title="TrendRadar API",
    description="实时热点趋势分析 API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(hotlist.router, prefix="/api/hotlist", tags=["hotlist"])
app.include_router(trends.router, prefix="/api/trends", tags=["trends"])
app.include_router(websocket.router, prefix="/ws", tags=["websocket"])
app.include_router(ai.router, prefix="/api/ai", tags=["ai"])
app.include_router(alerts.router, prefix="/api/alerts", tags=["alerts"])
app.include_router(article.router, prefix="/api", tags=["article"])
app.include_router(status.router, prefix="/api/system", tags=["system"])


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


# ------------------------------------------------------------
# 前端托管
#
# 顺序很重要：
#   1. 先注册 /assets 静态目录
#   2. 再注册 SPA 兜底路由（把所有非 API 路径交给 index.html）
# 否则 /assets/xxx.js 会被兜底路由吞掉，页面白屏。
# ------------------------------------------------------------

if (FRONTEND_DIST / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST / "assets")),
        name="assets",
    )


@app.get("/api", include_in_schema=False)
async def api_root():
    return {
        "message": "TrendRadar API",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str):
    """
    前端单页应用兜底路由

    - 命中 dist 里的真实文件直接返回（favicon / logo / logos/*）
    - 其余路径返回 index.html，交给 vue-router 处理
    - 没有任何前端产物时，退化为单文件版下载入口
    """
    # API / WS 路径不该走到这里（已由上面的路由处理），防御性兜底
    if full_path.startswith(("api/", "ws/")):
        raise HTTPException(status_code=404, detail="Not Found")

    if FRONTEND_DIST.is_dir():
        candidate = (FRONTEND_DIST / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
        except ValueError:
            # 路径穿越（../）一律拒绝
            raise HTTPException(status_code=404, detail="Not Found")

        if full_path and candidate.is_file():
            return FileResponse(str(candidate))

        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))

    if not full_path and SINGLE_FILE.is_file():
        return FileResponse(str(SINGLE_FILE), media_type="text/html")

    return JSONResponse(
        status_code=200,
        content={
            "message": "TrendRadar API 运行中，但未找到前端构建产物",
            "hint": "在 trend-fro 目录执行 npm run build 生成 dist，或访问 /docs 查看接口文档",
        },
    )

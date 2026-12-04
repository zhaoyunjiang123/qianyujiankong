# coding=utf-8
"""
系统状态 API

前端的“刷新数据”按钮与顶部状态提示需要知道：
  - 后端是否在线、最近一次抓取是什么时候
  - 定时任务是否在跑、下次什么时候跑
  - 今天/最近有数据的日期

同时提供手动触发一次抓取的入口（后台执行，立即返回）。
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException

from trendradar.api.state import get_storage_manager
from trendradar.core.loader import load_config
from trendradar.utils.time import format_date_folder
from trendradar.alert import store as alert_store

logger = logging.getLogger(__name__)
router = APIRouter()

# 手动刷新任务状态（同一时刻只允许一个抓取在跑）
_refresh_task: Optional[asyncio.Task] = None


@router.get("/status")
async def get_status():
    """
    后端与数据状态总览

    用于前端顶部状态条：后端在线、最后更新、数据是否跨天兜底。
    """
    cfg = {}
    config_error = ""
    try:
        cfg = load_config()
    except Exception as e:
        config_error = str(e)

    today = format_date_folder()

    latest = None
    latest_error = ""
    backend_name = ""
    try:
        storage_manager = get_storage_manager()
        backend = storage_manager.get_backend()
        backend_name = getattr(backend, "backend_name", "")
        latest = backend.get_latest_crawl_data(today)
    except Exception as e:
        latest_error = str(e)

    alert_stats = {}
    try:
        alert_stats = alert_store.statistics(24)
    except Exception:
        alert_stats = {}

    return {
        "success": True,
        "server_time": datetime.now().isoformat(),
        "today": today,
        "backend": backend_name,
        "config_error": config_error,
        "crawler_enabled": bool(cfg.get("ENABLE_CRAWLER", True)),
        "alert_enabled": bool((cfg.get("ALERT", {}) or {}).get("ENABLED", True)),
        "ai_enabled": bool((cfg.get("AI_ANALYSIS", {}) or {}).get("ENABLED", False)),
        "platforms_total": len(cfg.get("PLATFORMS", []) or []),
        "data": {
            "available": latest is not None,
            "date": (getattr(latest, "date", "") if latest else ""),
            "crawl_time": (getattr(latest, "crawl_time", "") if latest else ""),
            "is_fallback": bool(latest and (getattr(latest, "date", today) != today)),
            "items": (
                sum(len(v or []) for v in (getattr(latest, "items", {}) or {}).values())
                if latest else 0
            ),
            "failed_ids": (getattr(latest, "failed_ids", []) if latest else []),
            "error": latest_error,
        },
        "alerts_24h": alert_stats,
        "refresh_running": bool(_refresh_task and not _refresh_task.done()),
    }


@router.post("/refresh")
async def trigger_refresh():
    """
    手动触发一次抓取

    抓取一轮要几十秒到几分钟，接口立即返回，前端通过轮询 /api/status
    或 WebSocket 的 data_update 感知完成。
    """
    global _refresh_task

    if _refresh_task and not _refresh_task.done():
        return {
            "success": True,
            "started": False,
            "message": "已有抓取任务在运行，请等待完成",
        }

    try:
        cfg = load_config()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"读取配置失败：{e}")

    if not cfg.get("ENABLE_CRAWLER", True):
        raise HTTPException(status_code=400, detail="抓取功能已在配置中关闭（ENABLE_CRAWLER=false）")

    from trendradar.api.scheduler import fetch_and_broadcast

    async def _run():
        try:
            await fetch_and_broadcast()
        except Exception as e:
            logger.error(f"手动抓取失败: {e}")

    _refresh_task = asyncio.create_task(_run())
    return {
        "success": True,
        "started": True,
        "message": "已开始抓取，通常 1-3 分钟完成，页面会自动刷新",
        "started_at": datetime.now().isoformat(),
    }

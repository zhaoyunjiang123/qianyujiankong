# coding=utf-8
"""
AI 洞察 API

把当日热榜数据交给大模型做结构化分析。

两个原则：
1. 分析是同步阻塞调用（requests），必须放线程执行，否则会卡住事件循环，
   连带 WebSocket 心跳和所有其他接口一起超时。
2. 未启用 / 无数据 / 调用失败时，如实返回状态与原因，不用假数据冒充分析结果。
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from trendradar.api.state import get_storage_manager
from trendradar.core.loader import load_config
from trendradar.ai.analyzer import AIAnalyzer
from trendradar.api.routes.hotlist import _parse_date

logger = logging.getLogger(__name__)
router = APIRouter()

# 传给模型的最大条目数（太多会撑爆上下文、也拖慢响应）
MAX_ITEMS_FOR_AI = 60


def _collect_items(data):
    """把 NewsData 拉平成按名次排序的条目列表"""
    rows = []
    name_map = getattr(data, "id_to_name", {}) or {}
    for source_id, items in (getattr(data, "items", {}) or {}).items():
        source_name = name_map.get(source_id, source_id)
        for item in items or []:
            row = item.to_dict()
            row["source_name"] = source_name
            rows.append(row)
    rows.sort(key=lambda r: (r.get("rank") or 999, r.get("source_name") or ""))
    return rows


@router.get("/daily")
async def analyze_daily_trends(
    date: Optional[str] = Query(None, description="日期 (YYYY-MM-DD)")
):
    """
    触发 AI 对指定日期的热点数据进行分析
    """
    target_date = _parse_date(date)

    try:
        config = load_config()
        ai_config = config.get("AI_ANALYSIS", {}) or {}

        if not ai_config.get("ENABLED", False):
            return JSONResponse(
                status_code=503,
                content={
                    "success": False,
                    "code": "AI_DISABLED",
                    "error": "AI 分析未启用，请在 config/config.yaml 的 ai_analysis 段开启并配置 API Key",
                },
            )

        if not ai_config.get("API_KEY"):
            return JSONResponse(
                status_code=503,
                content={
                    "success": False,
                    "code": "AI_NO_KEY",
                    "error": "AI 分析缺少 API Key，请配置环境变量 AI_API_KEY 或 config.yaml 的 ai_analysis.api_key",
                },
            )

        storage_manager = get_storage_manager()
        backend = storage_manager.get_backend()
        data = backend.get_latest_crawl_data(target_date)
        if not data:
            raise HTTPException(status_code=404, detail="暂无热榜数据，无法进行 AI 分析")

        all_items = _collect_items(data)
        if not all_items:
            raise HTTPException(status_code=404, detail="当日热榜为空，无法进行 AI 分析")

        # 只取前 N 条，控制 token 消耗
        sliced = all_items[:MAX_ITEMS_FOR_AI]
        hotlist_stats = [{"word": "今日热点", "titles": sliced}]

        analyzer = AIAnalyzer(ai_config, datetime.now)

        # 同步 HTTP 请求必须放线程，避免阻塞事件循环
        result = await asyncio.to_thread(analyzer.analyze, hotlist_stats)

        if not result.success:
            return JSONResponse(
                status_code=502,
                content={
                    "success": False,
                    "code": "AI_CALL_FAILED",
                    "error": f"AI 分析失败：{result.error or '模型返回异常'}",
                },
            )

        return {
            "success": True,
            "is_demo": False,
            "date": data.date or target_date,
            "analyzed_items": len(sliced),
            "summary": result.summary,
            "keyword_analysis": result.keyword_analysis,
            "sentiment": result.sentiment,
            "cross_platform": result.cross_platform,
            "impact": result.impact,
            "signals": result.signals,
            "conclusion": result.conclusion,
            "analyzed_at": datetime.now().isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in AI analysis: {e}")
        raise HTTPException(status_code=500, detail=f"AI 分析异常：{e}")

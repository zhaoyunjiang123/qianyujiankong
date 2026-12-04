# coding=utf-8
"""
热榜 API 路由

统一在这里处理三件事：
1. 日期解析（含跨天兜底后的“真实数据日期”）
2. 平台列表（配置为准，数据库只做名称补充）
3. 榜单查询（全部 / 单平台 / 关键词搜索）
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from datetime import datetime

from trendradar.api.state import get_storage_manager
from trendradar.core.loader import load_config
from trendradar.utils.time import format_date_folder

router = APIRouter()


def _parse_date(date: Optional[str]) -> str:
    """把查询参数里的日期统一成 YYYY-MM-DD 字符串"""
    if not date:
        return format_date_folder()
    try:
        return datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式错误，请使用 YYYY-MM-DD")


def _platform_name_map() -> dict:
    """配置里的平台 ID -> 显示名（配置是权威来源，数据库可能尚未建表）"""
    try:
        cfg = load_config()
    except Exception:
        return {}
    return {
        p.get("id"): p.get("name", p.get("id"))
        for p in cfg.get("PLATFORMS", [])
        if p.get("id")
    }


@router.get("/latest")
async def get_latest_hotlist(
    date: Optional[str] = Query(None, description="日期 (YYYY-MM-DD)")
):
    """
    获取最新的热点榜单数据

    当天还没有抓取结果时，存储层会自动回退到最近有数据的日期；
    这里把“实际数据日期”一并返回，前端才能正确显示日期标签。
    """
    target_date = _parse_date(date)

    try:
        storage_manager = get_storage_manager()
        backend = storage_manager.get_backend()
        data = backend.get_latest_crawl_data(target_date)

        if not data:
            raise HTTPException(status_code=404, detail="暂无热榜数据，请等待首轮抓取完成")

        all_items = []
        platform_counts = {}
        for platform_id, platform_items in data.items.items():
            platform_items = platform_items or []
            platform_counts[platform_id] = len(platform_items)
            all_items.extend(platform_items)

        # 全局排名：按平台顺序 + 平台内名次稳定排序，保证“全部平台”视图顺序固定
        all_items.sort(key=lambda x: (x.source_id, x.rank or 0, x.title))

        name_map = dict(_platform_name_map())
        name_map.update(data.id_to_name or {})

        actual_date = data.date or target_date
        return {
            "date": actual_date,
            "requested_date": target_date,
            "is_fallback": actual_date != target_date,
            "timestamp": data.crawl_time,
            "count": len(all_items),
            "hotlist": all_items,
            "platforms": name_map,
            "platform_counts": platform_counts,
            "failed_ids": data.failed_ids or [],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/platforms")
async def get_platforms():
    """
    获取所有支持的平台列表

    以 config.yaml 的 platforms 段为准：当天还没抓取时数据库表可能为空，
    直接读库会导致平台筛选按钮整排消失。数据库只用于补充缺失的显示名。
    """
    try:
        name_map = _platform_name_map()
        order = list(name_map.keys())

        # 数据库中可能存在配置里没写的平台（历史数据），追加到末尾
        try:
            storage_manager = get_storage_manager()
            backend = storage_manager.get_backend()
            data = backend.get_latest_crawl_data(format_date_folder())
            if data and data.id_to_name:
                for pid, name in data.id_to_name.items():
                    if pid not in name_map:
                        name_map[pid] = name
                        order.append(pid)
        except Exception:
            # 数据库读取失败不影响配置平台返回
            pass

        platforms = [{"id": pid, "name": name_map.get(pid, pid)} for pid in order]
        return {"platforms": platforms, "total": len(platforms)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/platform/{platform_id}")
async def get_platform_hotlist(
    platform_id: str,
    date: Optional[str] = Query(None, description="日期 (YYYY-MM-DD)")
):
    """
    获取指定平台的热点榜单

    平台在快照里没有条目时返回空列表（200），让前端显示“暂无数据”，
    而不是把整页打成 404。
    """
    target_date = _parse_date(date)

    try:
        storage_manager = get_storage_manager()
        backend = storage_manager.get_backend()
        data = backend.get_latest_crawl_data(target_date)

        if not data:
            raise HTTPException(status_code=404, detail="暂无热榜数据，请等待首轮抓取完成")

        name_map = dict(_platform_name_map())
        name_map.update(data.id_to_name or {})
        platform_hotlist = data.items.get(platform_id, [])

        return {
            "platform_id": platform_id,
            "platform_name": name_map.get(platform_id, platform_id),
            "date": data.date or target_date,
            "count": len(platform_hotlist),
            "hotlist": platform_hotlist,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/search")
async def search_hotlist(
    keyword: str = Query(..., description="搜索关键词"),
    date: Optional[str] = Query(None, description="日期 (YYYY-MM-DD)"),
    platform_id: Optional[str] = Query(None, description="限定平台 ID"),
    limit: int = Query(200, ge=1, le=1000, description="最多返回条数"),
):
    """
    根据关键词搜索热点（标题不区分大小写匹配）
    """
    target_date = _parse_date(date)
    keyword = (keyword or "").strip()
    if not keyword:
        raise HTTPException(status_code=400, detail="关键词不能为空")

    try:
        storage_manager = get_storage_manager()
        backend = storage_manager.get_backend()
        data = backend.get_latest_crawl_data(target_date)

        if not data:
            raise HTTPException(status_code=404, detail="暂无热榜数据，请等待首轮抓取完成")

        needle = keyword.lower()
        results = []
        for source_id, items_list in data.items.items():
            if platform_id and source_id != platform_id:
                continue
            for item in items_list:
                if needle in (item.title or "").lower():
                    results.append(item)

        results.sort(key=lambda x: (x.source_id, x.rank or 0, x.title))

        return {
            "keyword": keyword,
            "date": data.date or target_date,
            "platform_id": platform_id,
            "count": len(results),
            "truncated": len(results) > limit,
            "results": results[:limit],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

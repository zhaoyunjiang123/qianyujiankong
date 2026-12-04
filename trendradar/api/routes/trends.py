# coding=utf-8
"""
趋势分析 API 路由

所有接口都只做“读”，不写库、不改全局状态。
历史日期没有数据的，返回 count=0 的空记录，保持曲线连续。
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from datetime import datetime, timedelta

from trendradar.api.state import get_storage_manager
from trendradar.core.loader import load_config
from trendradar.utils.time import format_date_folder
from trendradar.api.routes.hotlist import _platform_name_map, _parse_date

router = APIRouter()


def _iter_items(data):
    """把 NewsData 的 items 拉平成 [(平台ID, 条目)]"""
    if not data or not getattr(data, "items", None):
        return []
    out = []
    for pid, items in data.items.items():
        for item in items or []:
            out.append((pid, item))
    return out


@router.get("/daily")
async def get_daily_trends(
    days: int = Query(7, description="查询天数", ge=1, le=30),
    platform_id: Optional[str] = Query(None, description="平台 ID")
):
    """
    获取最近 N 天的热点数量趋势

    返回按日期正序的数组，同时附带每天的平台上榜数，
    供前端一次画出总量趋势与平台分布，避免重复请求。
    """
    try:
        storage_manager = get_storage_manager()
        backend = storage_manager.get_backend()
        today = datetime.now().date()

        by_date = {}

        # 第一步：按“当日累计去重条目数”统计每个自然日。
        # 全部日期用同一口径，曲线才可比（不能今天取最新快照、历史取全量合并）。
        for i in range(days):
            target = (today - timedelta(days=i)).strftime("%Y-%m-%d")
            data = backend.get_today_all_data(target)

            if not data:
                by_date[target] = {
                    "date": target,
                    "count": 0,
                    "platforms": [],
                    "platform_counts": {},
                    "is_fallback": False,
                }
                continue

            per_platform = {}
            total = 0
            for pid, _item in _iter_items(data):
                if platform_id and pid != platform_id:
                    continue
                per_platform[pid] = per_platform.get(pid, 0) + 1
                total += 1

            by_date[target] = {
                "date": target,
                "count": total,
                "platforms": sorted(per_platform.keys()),
                "platform_counts": per_platform,
                "is_fallback": False,
            }

        # 第二步：今天还没有任何快照时，用最近一天的快照补一个“今天”的点，
        # 明确标记 is_fallback，并且不覆盖那一天本身的统计。
        today_str = today.strftime("%Y-%m-%d")
        if by_date.get(today_str, {}).get("count", 0) == 0:
            latest = backend.get_latest_crawl_data(today_str)
            if latest:
                per_platform = {}
                total = 0
                for pid, _item in _iter_items(latest):
                    if platform_id and pid != platform_id:
                        continue
                    per_platform[pid] = per_platform.get(pid, 0) + 1
                    total += 1
                if total:
                    by_date[today_str] = {
                        "date": today_str,
                        "data_date": getattr(latest, "date", "") or today_str,
                        "count": total,
                        "platforms": sorted(per_platform.keys()),
                        "platform_counts": per_platform,
                        "is_fallback": True,
                    }

        trends = [by_date[d] for d in sorted(by_date.keys())]
        return {
            "days": days,
            "platform_id": platform_id,
            # 兜底点（今天暂无数据、借用昨日快照）不计入总计，避免重复统计
            "total_count": sum(t["count"] for t in trends if not t["is_fallback"]),
            "trends": trends,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/top")
async def get_top_trends(
    limit: int = Query(10, description="返回数量", ge=1, le=100),
    date: Optional[str] = Query(None, description="日期 (YYYY-MM-DD)")
):
    """
    获取热门话题排行

    各平台名次是“平台内名次”，跨平台直接比较没有意义，
    因此按 (平台内名次, 平台名) 排序，并在结果里带上平台显示名。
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

        rows = []
        for pid, item in _iter_items(data):
            rows.append({
                "title": item.title,
                "rank": item.rank,
                "platform_id": pid,
                "platform_name": name_map.get(pid, pid),
                "url": item.url,
                "crawl_time": getattr(item, "crawl_time", ""),
            })
        rows.sort(key=lambda r: (r["rank"] or 999, r["platform_name"]))

        return {
            "date": data.date or target_date,
            "limit": limit,
            "total": len(rows),
            "top_trends": rows[:limit],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/comparison")
async def get_platform_comparison(
    date: Optional[str] = Query(None, description="日期 (YYYY-MM-DD)")
):
    """
    获取各平台数据对比

    返回每个平台的上榜条数、最好名次、榜首标题与抓取失败状态，
    供“平台对比”页面直接渲染，不再依赖前端自己猜。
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
        failed = set(data.failed_ids or [])

        comparison = []
        for pid, items in (data.items or {}).items():
            items = items or []
            best = min(items, key=lambda x: x.rank or 999) if items else None
            comparison.append({
                "platform_id": pid,
                "platform_name": name_map.get(pid, pid),
                "count": len(items),
                "top_rank": (best.rank if best else 0),
                "top_title": (best.title if best else ""),
                "top_url": (best.url if best else ""),
                "failed": pid in failed,
            })

        # 配置里有、但本轮没抓到的平台也列出，避免对比页少一列
        known = {c["platform_id"] for c in comparison}
        for pid, name in name_map.items():
            if pid in known:
                continue
            comparison.append({
                "platform_id": pid,
                "platform_name": name,
                "count": 0,
                "top_rank": 0,
                "top_title": "",
                "top_url": "",
                "failed": pid in failed,
            })

        comparison.sort(key=lambda c: (-c["count"], c["platform_name"]))

        return {
            "date": data.date or target_date,
            "timestamp": data.crawl_time,
            "total": sum(c["count"] for c in comparison),
            "comparison": comparison,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

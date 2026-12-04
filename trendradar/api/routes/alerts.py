# coding=utf-8
"""
预警 API 路由

提供热点爆发预警相关的 RESTful API。

数据来源分层：
  1. output/alerts.db —— 落库历史，重启/跨进程一致，是列表与统计的主数据源
  2. 内存检测器 —— 当前轮次的实时热度、增速、排名变化，用于补充展示
"""

import asyncio
import logging
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from trendradar.alert import HotspotDetector, AlertConfig, AlertLevel
from trendradar.alert.models import TrendAlert, TopicTrend, PlatformTrend
from trendradar.alert import store as alert_store

logger = logging.getLogger(__name__)

# 注意：挂载时已带 /api/alerts 前缀，这里不能再加 prefix，否则路径翻倍 404
router = APIRouter(tags=["热点预警"])

# 预警级别优先级，用于按级别过滤
_LEVEL_PRIORITY = {"low": 1, "medium": 2, "high": 3, "critical": 4}

# 全局检测器实例
_detector: Optional[HotspotDetector] = None


def get_detector() -> HotspotDetector:
    """获取或创建检测器实例；重启后从落库预警恢复监控话题"""
    global _detector
    if _detector is None:
        _detector = HotspotDetector(AlertConfig())
        _seed_from_store(_detector)
    return _detector


def _seed_from_store(detector: HotspotDetector) -> None:
    """用最近 24h 落库预警恢复监控列表，保证重启后页面不空"""
    try:
        latest = alert_store.latest_per_topic(24)
    except Exception:
        return
    for tid, rec in latest.items():
        trend = TopicTrend(topic_id=tid, topic_title=rec["topic_title"])
        trend.overall_heat_score = rec.get("overall_heat_score") or 0
        trend.cross_platform_count = len(rec.get("platforms") or {})
        try:
            trend.alert_level = AlertLevel(rec["alert_level"])
        except ValueError:
            trend.alert_level = AlertLevel.LOW
        for pid, pt in (rec.get("platforms") or {}).items():
            trend.platform_trends[pid] = PlatformTrend(
                platform_id=pid,
                platform_name=pt.get("name", pid),
                current_rank=pt.get("rank", 999),
                rank_change=pt.get("rank_change", 0),
                heat_score=pt.get("heat_score", 0),
            )
        detector._monitored_topics[tid] = trend


@router.get("/topics")
async def get_monitored_topics(
    min_level: str = Query("low", description="最低预警级别 (low/medium/high/critical)"),
    limit: int = Query(50, ge=1, le=200, description="返回数量限制")
):
    """
    获取正在监控的热点话题列表

    以落库预警为主数据源（重启不丢、跨进程一致），内存中的实时趋势
    （热度、增速、排名变化）用于补充。两者按 topic_id 合并。
    """
    detector = get_detector()
    min_pri = _LEVEL_PRIORITY.get(min_level, 1)

    try:
        latest = alert_store.latest_per_topic(24)
    except Exception:
        latest = {}

    try:
        memory_topics = {
            t.topic_id: t for t in detector.get_monitored_topics(AlertLevel.LOW)
        }
    except Exception:
        memory_topics = {}

    data = []
    seen = set()

    for tid, rec in latest.items():
        if _LEVEL_PRIORITY.get(rec.get("alert_level", "low"), 1) < min_pri:
            continue

        platforms = rec.get("platforms") or {}
        heat = rec.get("overall_heat_score") or 0
        growth = 0.0
        updated_at = rec.get("last_updated_at") or rec.get("alert_time")

        # 用内存中的实时数据覆盖热度/增速/排名变化
        mt = memory_topics.get(tid)
        if mt is not None:
            heat = mt.overall_heat_score
            growth = mt.heat_growth_rate
            updated_at = mt.last_updated_at.isoformat()
            platforms = {
                pid: {
                    "name": pt.platform_name,
                    "rank": pt.current_rank,
                    "rank_change": pt.rank_change,
                    "heat_score": round(pt.heat_score, 2),
                }
                for pid, pt in mt.platform_trends.items()
            } or platforms

        data.append({
            "topic_id": tid,
            "topic_title": rec.get("topic_title", ""),
            "keywords": [],
            "overall_heat_score": round(heat or 0, 2),
            "heat_growth_rate": round(growth or 0, 4),
            "heat_acceleration": 0.0,
            "cross_platform_count": len(platforms),
            "status": "stable",
            "alert_level": rec.get("alert_level", "low"),
            "platforms": platforms,
            "alert_reason": rec.get("alert_reason", ""),
            "recommended_action": rec.get("recommended_action", ""),
            "confidence_score": rec.get("confidence_score", 0),
            "first_detected_at": rec.get("first_detected_at") or rec.get("last_updated_at"),
            "last_updated_at": updated_at,
        })
        seen.add(tid)

    # 内存中有、但尚未落库的实时话题（首轮扫描刚触发、冷却期内）也补上
    for tid, mt in memory_topics.items():
        if tid in seen:
            continue
        if _LEVEL_PRIORITY.get(mt.alert_level.value, 1) < min_pri:
            continue
        d = mt.to_dict()
        d.setdefault("alert_reason", "")
        d.setdefault("recommended_action", "")
        d.setdefault("confidence_score", 0)
        data.append(d)

    # 按热度降序，同热度按预警级别降序
    data.sort(key=lambda x: (-(x.get("overall_heat_score") or 0),
                             -_LEVEL_PRIORITY.get(x.get("alert_level", "low"), 1)))
    data = data[:limit]

    return {
        "success": True,
        "data": data,
        "total": len(data),
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/history")
async def get_alert_history(
    hours: int = Query(24, ge=1, le=168, description="查询最近几小时"),
    min_level: str = Query("medium", description="最低预警级别")
):
    """获取预警历史记录（优先读落库历史，重启不丢）"""
    detector = get_detector()
    level_map = {
        "low": AlertLevel.LOW,
        "medium": AlertLevel.MEDIUM,
        "high": AlertLevel.HIGH,
        "critical": AlertLevel.CRITICAL,
    }
    min_alert_level = level_map.get(min_level, AlertLevel.MEDIUM)

    try:
        history = alert_store.history(hours, min_level)
    except Exception as e:
        logger.error(f"读取预警历史失败: {e}")
        history = []
    if not history:
        try:
            history = detector.get_alert_history(hours, min_alert_level)
        except Exception:
            history = []

    return {
        "success": True,
        "data": history,
        "total": len(history),
        "query_params": {"hours": hours, "min_level": min_level},
    }


@router.get("/statistics")
async def get_alert_statistics(hours: int = Query(24, ge=1, le=168)):
    """获取预警统计数据（读落库历史，重启不丢）"""
    get_detector()
    try:
        data = alert_store.statistics(hours)
    except Exception as e:
        logger.error(f"读取预警统计失败: {e}")
        data = {
            "total_alerts": 0,
            "unique_topics": 0,
            "level_distribution": {"critical": 0, "high": 0, "medium": 0, "low": 0},
            "time_range_hours": hours,
        }
    return {"success": True, "data": data}


@router.get("/trend")
async def get_alert_trend(hours: int = Query(24, ge=1, le=168)):
    """最近 N 小时每小时预警数量，供前端趋势图（真实数据）"""
    get_detector()
    try:
        data = alert_store.hourly_trend(hours)
    except Exception as e:
        logger.error(f"读取预警趋势失败: {e}")
        data = []
    return {"success": True, "data": data}


@router.post("/analyze")
async def analyze_hotlist_data(hotlist_data: dict):
    """手动分析热榜数据并返回预警（用于测试或手动触发）"""
    detector = get_detector()
    try:
        alerts = await asyncio.to_thread(detector.process_hotlist_data, hotlist_data)
        return {
            "success": True,
            "data": [alert.to_dict() for alert in alerts],
            "alert_count": len(alerts),
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"手动分析失败: {e}")
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@router.get("/config")
async def get_alert_config():
    """获取当前生效的预警配置（文件配置 + 运行时覆盖 + 检测器）"""
    from trendradar.core.loader import load_config

    detector = get_detector()
    config = detector.config

    try:
        alert_cfg = load_config().get("ALERT", {}) or {}
        file_rules = alert_cfg.get("RULES", {}) or {}
        notify_cfg = alert_cfg.get("NOTIFY", {}) or {}
    except Exception:
        file_rules = {}
        notify_cfg = {}

    return {
        "success": True,
        "data": {
            "slope_threshold_low": config.slope_threshold_low,
            "slope_threshold_medium": config.slope_threshold_medium,
            "slope_threshold_high": config.slope_threshold_high,
            "min_platform_count": file_rules.get("min_platform_count", config.min_platform_count),
            "rank_jump_threshold": file_rules.get("rank_jump_threshold", 5),
            "max_hits_per_cycle": file_rules.get("max_hits_per_cycle", 30),
            "viral_coefficient_threshold": config.viral_coefficient_threshold,
            "analysis_window_minutes": config.analysis_window_minutes,
            "prediction_hours": config.prediction_hours,
            "alert_cooldown_minutes": file_rules.get(
                "cooldown_minutes", config.alert_cooldown_minutes
            ),
            "notify_enabled": notify_cfg.get("enabled", True),
            "notify_min_level": notify_cfg.get("min_level", "medium"),
        },
    }


def _persist_rule_config(updates: dict) -> Optional[str]:
    """
    把规则阈值写入 config/alert_overrides.json。

    不改 config.yaml 本身：配置文件里有大量注释，程序化重写会全部清掉。
    load_config() 读取时会用覆盖文件覆盖 alert.rules 的值。
    写失败返回错误信息，不静默吞掉。
    """
    if not updates:
        return None
    try:
        from trendradar.alert.overrides import save_overrides

        save_overrides(updates)
        return None
    except Exception as e:
        logger.error(f"写入预警阈值覆盖失败: {e}")
        return str(e)


@router.post("/config")
async def update_alert_config(config_update: dict):
    """
    更新预警配置

    关键点：不能重建检测器。重建会丢掉内存里的监控话题，
    页面刷新后预警列表会突然清空。这里原地改配置并持久化到 config.yaml。
    """
    detector = get_detector()
    config = detector.config

    try:
        rule_updates = {}

        if "slope_threshold_low" in config_update:
            config.slope_threshold_low = float(config_update["slope_threshold_low"])
        if "slope_threshold_medium" in config_update:
            config.slope_threshold_medium = float(config_update["slope_threshold_medium"])
        if "slope_threshold_high" in config_update:
            config.slope_threshold_high = float(config_update["slope_threshold_high"])
        if "min_platform_count" in config_update:
            val = int(config_update["min_platform_count"])
            config.min_platform_count = val
            rule_updates["min_platform_count"] = val
        if "alert_cooldown_minutes" in config_update:
            val = int(config_update["alert_cooldown_minutes"])
            config.alert_cooldown_minutes = val
            rule_updates["cooldown_minutes"] = val
        if "rank_jump_threshold" in config_update:
            rule_updates["rank_jump_threshold"] = int(config_update["rank_jump_threshold"])
        if "max_hits_per_cycle" in config_update:
            rule_updates["max_hits_per_cycle"] = int(config_update["max_hits_per_cycle"])

        persist_error = _persist_rule_config(rule_updates) if rule_updates else None

        return {
            "success": True,
            "message": "配置已更新并生效" if not persist_error else "配置已在内存生效，但写入文件失败",
            "persisted": persist_error is None,
            "persist_error": persist_error,
            "data": {
                "min_platform_count": config.min_platform_count,
                "alert_cooldown_minutes": config.alert_cooldown_minutes,
                **rule_updates,
            },
        }
    except Exception as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})


@router.post("/test-notification")
async def test_notification():
    """
    发送一条测试预警到已配置的通知渠道

    用于验证飞书/钉钉等 webhook 配置是否正确。
    测试消息不写入预警库，也不广播到前端，不污染真实预警数据。
    """
    try:
        from trendradar.core.loader import load_config
        from trendradar.alert.notifier import AlertNotifier

        cfg = load_config()
        alert_cfg = cfg.get("ALERT", {})
        notify_cfg = alert_cfg.get("NOTIFY", {})

        notifier = AlertNotifier(cfg)
        channels = notify_cfg.get("channels") or None

        if not notifier.has_configured_channel():
            return {
                "success": False,
                "error": "未配置任何通知渠道，请在 config/config.yaml 的 notification.channels 段填写 webhook 地址",
                "channels": [],
            }

        topic = TopicTrend(
            topic_id="test-notification",
            topic_title="【测试】贵州热点预警推送通道自检",
        )
        topic.overall_heat_score = 88.0
        topic.heat_growth_rate = 1.5
        topic.cross_platform_count = 3
        topic.platform_trends["weibo"] = PlatformTrend(
            platform_id="weibo", platform_name="微博", current_rank=1,
            previous_rank=6, rank_change=5, heat_score=90.0,
        )
        topic.platform_trends["zhihu"] = PlatformTrend(
            platform_id="zhihu", platform_name="知乎", current_rank=3,
            previous_rank=8, rank_change=5, heat_score=82.0,
        )
        topic.platform_trends["baidu"] = PlatformTrend(
            platform_id="baidu", platform_name="百度热搜", current_rank=4,
            previous_rank=9, rank_change=5, heat_score=78.0,
        )

        alert = TrendAlert(
            alert_id="test0001",
            topic_trend=topic,
            alert_level=AlertLevel.HIGH,
            alert_reason="这是一条测试消息，用于验证通知渠道配置是否正确",
            confidence_score=0.95,
            recommended_action="收到此消息说明推送通道配置成功，可忽略本条",
        )

        results = await asyncio.to_thread(
            notifier.send_notification, alert, channels, "low"
        )

        return {
            "success": any(results.values()) if results else False,
            "channels": list(results.keys()) if results else notifier.configured_channels(),
            "results": results,
            "message": "测试消息已发送" if any(results.values()) else "所有渠道发送失败，请检查 webhook 配置",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"测试通知失败: {e}")
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


# ============================================================
# WebSocket 实时预警
# ============================================================

class AlertWebSocketManager:
    """WebSocket 连接管理器"""

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        if websocket not in self.active_connections:
            self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        """广播消息到所有连接，顺带清理已断开的连接"""
        disconnected = []
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        for conn in disconnected:
            self.disconnect(conn)


ws_manager = AlertWebSocketManager()


@router.websocket("/ws")
async def alert_websocket(websocket: WebSocket):
    """
    WebSocket 实时预警推送

    服务端主动每 25 秒发一次心跳：Nginx / Cloudflare 等反代对
    空闲连接有超时（通常 60s），前端不主动发消息时连接会被静默掐断。
    """
    await ws_manager.connect(websocket)

    async def heartbeat():
        try:
            while True:
                await asyncio.sleep(25)
                await websocket.send_json({
                    "type": "ping",
                    "timestamp": datetime.now().isoformat(),
                })
        except Exception:
            return

    hb_task = asyncio.create_task(heartbeat())

    try:
        await websocket.send_json({
            "type": "connected",
            "message": "已连接到热点预警服务",
            "timestamp": datetime.now().isoformat(),
        })

        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({
                    "type": "pong",
                    "timestamp": datetime.now().isoformat(),
                })
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
    finally:
        hb_task.cancel()


def get_websocket_manager():
    """获取 WebSocket 管理器（供检测器使用）"""
    return ws_manager

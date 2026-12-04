from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from trendradar.crawler.fetcher import DataFetcher
from trendradar.api.state import get_storage_manager
from trendradar.core.loader import load_config
from trendradar.api.routes.websocket import broadcast_update
from trendradar.api.routes.alerts import get_detector, get_websocket_manager
from trendradar.alert import rules as alert_rules
from trendradar.alert import store as alert_store
from trendradar.alert.models import TrendAlert, AlertLevel
from trendradar.alert.notifier import AlertNotifier
from datetime import datetime
from pathlib import Path
import asyncio
import logging
import uuid

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()

# 抓取器是全局共享的（内部维护会话与限速状态），避免每轮重复初始化
fetcher = None

# 预警通知器（首次推送时懒加载，持有渠道配置）
_alert_notifier = None

# 上一轮各平台排名 {platform_id: {title: rank}}，用于排名飙升/新上榜判定
_prev_ranks = {}

_LEVEL_PRI = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def reconcile_failed_with_results(results: dict, failed_ids) -> list:
    """
    校正失败平台列表：原生源失败但兜底已补到数据的平台，不应再标记为抓取失败。

    这样前端不会出现「有 N 条数据却标着抓取失败」的矛盾状态。
    返回去重后的、确实无数据的失败平台 ID 列表。
    """
    unique = list(dict.fromkeys(failed_ids or []))
    recovered = [pid for pid in unique if results.get(pid)]
    still_failed = [pid for pid in unique if not results.get(pid)]
    if recovered:
        logger.info(f"Fallback recovered platforms, clear failed flag: {recovered}")
    return still_failed


def _storage():
    """
    统一使用 API 层的存储管理器。

    以前这里自己 new 一个 StorageManager，结果同一进程里存在两套
    SQLite 连接池，抓取写入与接口读取互相抢锁。改成共享单例。
    """
    return get_storage_manager()


def _platform_name_map(config: dict) -> dict:
    """
    构建 平台ID -> 平台显示名 的映射。

    NewsItem.source_name 是运行时字段、数据库不存，从库里读回来的条目没有它，
    所以统一以 config/config.yaml 的 platforms 段为准，避免预警里出现英文 ID。
    """
    return {
        p.get("id"): p.get("name", p.get("id"))
        for p in config.get("PLATFORMS", [])
        if p.get("id")
    }



async def fetch_and_broadcast():
    """
    定时任务：获取数据并广播更新，同时进行热点预警分析
    """
    global fetcher

    try:
        logger.info("Starting scheduled data fetch...")

        config = load_config()

        if fetcher is None:
            fetcher = DataFetcher()

        backend = _storage().get_backend()
        
        platforms = config.get("PLATFORMS", [])

        from trendradar.storage.base import convert_crawl_results_to_news_data
        from trendradar.crawler.extra_sources import (
            EXTRA_FETCHERS,
            GUIZHOU_LOCAL_IDS,
            filter_guizhou,
            normalize_results,
        )
        from trendradar.utils.time import (
            get_configured_time,
            format_date_folder,
            format_time_filename,
        )

        timezone = config.get("TIMEZONE", "Asia/Shanghai")
        crawl_time = format_time_filename(timezone)
        crawl_date = format_date_folder(timezone=timezone)

        # 区分 NewsNow 上游平台与本地抓取平台
        # 快手/抖音/微博/小红书/财联社由本地浏览器采集提供，NewsNow 上游对这些 id
        # 长期返回 500，继续请求只会白等重试并污染失败列表，这里直接跳过。
        from trendradar.crawler.browser_sources import BROWSER_IDS

        browser_ids = set(BROWSER_IDS)
        ids = [
            (p["id"], p.get("name", p["id"]))
            for p in platforms
            if p["id"] not in EXTRA_FETCHERS and p["id"] not in browser_ids
        ]
        extra_platforms = [p for p in platforms if p["id"] in EXTRA_FETCHERS]

        # 浏览器采集平台的展示名仍需登记，供失败兜底与前端显示
        name_cfg = {p["id"]: p.get("name", p["id"]) for p in platforms}

        # 批量抓取 NewsNow 平台（放入线程执行，避免阻塞事件循环）
        results, id_to_name, failed_ids = await asyncio.to_thread(
            fetcher.crawl_websites, ids, 100
        )

        # 抓取自定义数据源平台（快手/小红书/微信公众号等）
        for p in extra_platforms:
            pid, pname = p["id"], p.get("name", p["id"])
            id_to_name[pid] = pname
            try:
                extra_results = await asyncio.to_thread(EXTRA_FETCHERS[pid])
                if extra_results:
                    results[pid] = extra_results
                    logger.info(f"Successfully fetched extra source {pname}: {len(extra_results)} items")
                else:
                    failed_ids.append(pid)
            except Exception as e:
                failed_ids.append(pid)
                logger.error(f"Error fetching extra source {pname}: {e}")

        # 全国平台（含快手/小红书/公众号等自定义源）只保留贵州相关热点；
        # 贵州本地媒体内容天然为贵州口径，不做过滤
        for pid in list(results.keys()):
            if pid not in GUIZHOU_LOCAL_IDS:
                before = len(results[pid])
                results[pid] = filter_guizhou(results[pid])
                logger.info(f"Guizhou filter {pid}: {before} -> {len(results[pid])}")

        # 统一清洗平台后缀、过滤直播/主页/地名占位等弱条目
        results = normalize_results(results)

        # B站：主动抓贵州最火视频（按播放量），替代被动过滤
        try:
            from trendradar.crawler.extra_sources import fetch_bili_guizhou
            bili = await asyncio.to_thread(fetch_bili_guizhou)
            if bili:
                results["bilibili-hot-search"] = bili
                logger.info(f"Bili guizhou hot: {len(bili)} items")
        except Exception as e:
            logger.error(f"Bili guizhou hot failed: {e}")

        # 抖音/快手/微博/小红书/财联社：复用一次性人工验证的登录态抓贵州最火；
        # 未验证或失败时保留上面的全国榜过滤结果
        try:
            from trendradar.crawler.browser_sources import fetch_browser_hot
            # 浏览器采集最多给 90 秒：无桌面/风控环境下 5 个平台顺序抓取会长时间挂起，
            # 超时后放弃本轮浏览器兜底，保留上面的全国榜过滤结果与站内搜索兜底，
            # 避免整轮抓取卡死拖垮后续定时任务。
            browser_results = await asyncio.wait_for(
                asyncio.to_thread(fetch_browser_hot), timeout=90
            )
            for pid, res in browser_results.items():
                if res:
                    results[pid] = res
        except asyncio.TimeoutError:
            logger.warning("Browser hot fetch timed out after 90s; keep fallback results")
        except Exception as e:
            logger.error(f"Browser hot fetch failed: {e}")

        # 浏览器采集平台的展示名注册到映射表，避免前端显示成原始 id
        for pid in browser_ids:
            if pid in name_cfg:
                id_to_name.setdefault(pid, name_cfg[pid])

        # 百度：主动抓贵州资讯（遇安全验证返回空，交由兜底源）
        try:
            from trendradar.crawler.extra_sources import fetch_baidu_guizhou
            bd = await asyncio.to_thread(fetch_baidu_guizhou)
            if bd:
                results["baidu"] = bd
                logger.info(f"Baidu guizhou hot: {len(bd)} items")
        except Exception as e:
            logger.error(f"Baidu guizhou hot failed: {e}")

        # 空榜兜底：360 搜索 site 限定取各平台站内贵州内容，
        # 保证原生抓取被风控或全国榜无贵州话题时平台仍不空榜
        from trendradar.crawler.extra_sources import (
            SITE_FALLBACK_DOMAINS,
            fetch_site_guizhou,
        )
        # 空榜/近空平台：360/Baidu/Bing 站内搜索补充贵州内容，原生条目优先、兜底条目去重追加；
        # 条数不足 10 的平台都尝试补到接近目标，已有充足条数的平台不再重复请求引擎
        FALLBACK_TARGET = 10
        FALLBACK_CAP = 15
        for pid, domain in SITE_FALLBACK_DOMAINS.items():
            if pid in GUIZHOU_LOCAL_IDS:
                continue
            cur = results.get(pid) or {}
            if len(cur) >= FALLBACK_TARGET:
                continue
            try:
                fb = await asyncio.to_thread(fetch_site_guizhou, domain)
                if fb:
                    merged = dict(cur)
                    for title, meta in fb.items():
                        if title not in merged:
                            merged[title] = meta
                    results[pid] = dict(list(merged.items())[:FALLBACK_CAP])
                    logger.info(f"Site fallback {pid}: {len(cur)} -> {len(results[pid])} items")
            except Exception as e:
                logger.error(f"Site fallback {pid} failed: {e}")
            await asyncio.sleep(2)

        # 全源失败的轮次不写空快照，避免遮蔽上一轮有数据的榜单
        if not any(len(v) for v in results.values()):
            logger.warning("All sources empty this cycle; skip saving empty snapshot")
            return

        # 去重，并剔除「原生源失败但兜底已补到数据」的平台，
        # 避免页面上出现「有 20 多条数据却标着抓取失败」的矛盾状态
        failed_ids = reconcile_failed_with_results(results, failed_ids)

        # 转换为 NewsData 并保存到存储后端
        news_data = convert_crawl_results_to_news_data(
            results, id_to_name, failed_ids, crawl_time, crawl_date
        )
        backend.save_news_data(news_data)

        # 收集所有平台的热榜数据用于预警分析，并广播更新
        # 进程首轮从 rank_history 恢复"上一轮排名"，保证排名飙升/新上榜判定立即生效
        global _prev_ranks
        if not _prev_ranks:
            data_dir = config.get("STORAGE", {}).get("LOCAL", {}).get("DATA_DIR", "output")
            db_path = Path(data_dir) / "news" / f"{crawl_date}.db"
            _prev_ranks = alert_rules.load_previous_ranks(db_path, crawl_time)
            logger.info(f"Loaded previous ranks for {len(_prev_ranks)} platforms")

        all_hotlist_data = {}
        for source_id, news_list in news_data.items.items():
            if not news_list:
                continue
            source_name = id_to_name.get(source_id, source_id)

            await broadcast_update("data_update", {
                "platform_id": source_id,
                "platform_name": source_name,
                "count": len(news_list),
                "timestamp": get_configured_time(timezone).isoformat()
            })

            all_hotlist_data[source_id] = [
                {
                    "title": item.title,
                    "rank": item.rank,
                    "url": item.url,
                    "platform_name": source_name,
                    "mention_count": getattr(item, "count", 1) or 1,
                    "previous_rank": (_prev_ranks.get(source_id) or {}).get(item.title),
                }
                for item in news_list
            ]

            logger.info(f"Successfully fetched and saved data for {source_name}")
        
        # 进行热点预警分析
        if all_hotlist_data:
            try:
                await analyze_and_broadcast_alerts(all_hotlist_data)
            except Exception as e:
                logger.error(f"Error analyzing alerts: {e}")
        
        logger.info("Scheduled data fetch completed")
        
    except Exception as e:
        logger.error(f"Error in scheduled task: {e}")


async def scan_alerts_from_db():
    """
    独立预警扫描任务：直接读库里最新快照做预警评估。

    与抓取任务解耦——抓取轮可能因浏览器 CDP 超时长时间挂住，
    预警不能跟着一起卡死，所以单独跑（间隔与抓取一致）。
    """
    global _prev_ranks
    try:
        from trendradar.utils.time import format_date_folder

        cfg = load_config()
        timezone = cfg.get("TIMEZONE", "Asia/Shanghai")

        # 预警总开关（config.yaml 的 alert.enabled）
        if not cfg.get("ALERT", {}).get("ENABLED", True):
            logger.debug("热点预警已通过 alert.enabled 关闭，跳过本轮扫描")
            return

        backend = _storage().get_backend()
        crawl_date = format_date_folder(timezone=timezone)
        news_data = backend.get_latest_crawl_data(crawl_date)
        if not news_data or not getattr(news_data, "items", None):
            logger.debug("No crawl data available for alert scan")
            return

        hotlist_data = {}
        id_to_name = _platform_name_map(cfg)
        for source_id, news_list in news_data.items.items():
            if not news_list:
                continue
            platform_name = (
                getattr(news_list[0], "source_name", "")
                or id_to_name.get(source_id, source_id)
            )
            hotlist_data[source_id] = [
                {
                    "title": item.title,
                    "rank": item.rank,
                    "url": item.url,
                    "platform_name": platform_name,
                    "mention_count": getattr(item, "count", 1) or 1,
                }
                for item in news_list
            ]

        if not hotlist_data:
            return

        if not _prev_ranks:
            data_dir = cfg.get("STORAGE", {}).get("LOCAL", {}).get("DATA_DIR", "output")
            # 用快照实际日期（可能跨天兜底到昨天），否则找不到库
            snapshot_date = getattr(news_data, "date", "") or crawl_date
            db_path = Path(data_dir) / "news" / f"{snapshot_date}.db"
            _prev_ranks = alert_rules.load_previous_ranks(db_path, "")
            logger.info(f"Alert scan loaded previous ranks for {len(_prev_ranks)} platforms")

        await analyze_and_broadcast_alerts(hotlist_data)
    except Exception as e:
        logger.error(f"Error in alert scan job: {e}")


async def _push_alert_to_channels(alert):
    """
    把预警推送到已配置的外部通知渠道。

    级别门槛、渠道开关由 config.yaml 的 alert 段控制：
      - notify.enabled          是否启用外部推送
      - notify.min_level        最低推送级别（低于该级别不推）
      - notify.channels         指定渠道，为空表示全部已配置渠道
    """
    global _alert_notifier
    try:
        cfg = load_config()
        alert_cfg = cfg.get("ALERT", {})
        notify_cfg = alert_cfg.get("NOTIFY", {})

        if not notify_cfg.get("enabled", True):
            return
        if not cfg.get("ENABLE_NOTIFICATION", True):
            return

        min_level = notify_cfg.get("min_level", "medium")
        channels = notify_cfg.get("channels") or None

        if _alert_notifier is None:
            proxy_url = cfg.get("CRAWLER", {}).get("DEFAULT_PROXY", "")
            _alert_notifier = AlertNotifier(cfg, proxy_url=proxy_url)

        if not _alert_notifier.has_configured_channel():
            logger.debug("未配置任何通知渠道，跳过预警外部推送")
            return

        # 同步 IO 放线程执行，避免阻塞事件循环
        results = await asyncio.to_thread(
            _alert_notifier.send_notification,
            alert,
            channels,
            min_level,
        )
        if results:
            logger.info(
                f"Alert notification sent ({alert.alert_level.value}): {results}"
            )
    except Exception as e:
        logger.error(f"_push_alert_to_channels failed: {e}")


async def analyze_and_broadcast_alerts(hotlist_data: dict):
    """
    分析热榜数据并广播预警

    双引擎：
    1. 原有斜率/传播模型（多轮历史后生效）
    2. 贵州舆情规则层（跨平台扩散/敏感词/排名飙升/新上榜高位，首轮即生效）
    预警落库 output/alerts.db，重启不丢；同话题 60 分钟冷却（级别升高除外）。
    """
    global _prev_ranks
    try:
        detector = get_detector()
        ws_manager = get_websocket_manager()

        # 规则阈值（来自 config.yaml 的 alert.rules 段）
        cfg = load_config()
        rules_cfg = cfg.get("ALERT", {}).get("RULES", {})
        cooldown_minutes = rules_cfg.get("cooldown_minutes", 60)

        # 斜率模型预警
        emitted = {}
        try:
            for alert in detector.process_hotlist_data(hotlist_data):
                emitted[alert.topic_trend.topic_id] = alert
        except Exception as e:
            logger.error(f"Slope detector failed: {e}")

        # 规则层预警
        hits = alert_rules.evaluate(hotlist_data, _prev_ranks, rules_cfg)
        for hit in hits:
            tid = detector.analyzer._generate_topic_id(hit["title"])
            if not alert_store.cooldown_ok(tid, hit["level_name"], cooldown_minutes):
                continue
            platform_data = {
                pid: {
                    "platform_name": it.get("platform_name", pid),
                    "rank": it.get("rank", 999),
                    "previous_rank": (_prev_ranks.get(pid) or {}).get(hit["title"]),
                    "url": it.get("url", ""),
                    "mention_count": it.get("mention_count", 1),
                }
                for pid, it in hit["platforms"].items()
            }
            trend = detector.analyzer.analyze_cross_platform(hit["title"], platform_data)
            trend.alert_level = AlertLevel(hit["level_name"])

            old = emitted.get(tid)
            if old and _LEVEL_PRI.get(old.alert_level.value, 0) > _LEVEL_PRI.get(hit["level_name"], 0):
                continue  # 斜率模型已给出更高级别预警

            alert = TrendAlert(
                alert_id=str(uuid.uuid4())[:8],
                topic_trend=trend,
                alert_level=trend.alert_level,
                alert_reason="；".join(hit["reasons"]),
                confidence_score=min(0.9, 0.5 + 0.1 * hit["cross"]),
                recommended_action=alert_rules.recommended_action(hit["level_name"]),
            )
            detector._monitored_topics[tid] = trend
            detector._alert_history[tid] = datetime.now()
            emitted[tid] = alert

        if emitted:
            logger.info(f"Detected {len(emitted)} hotspot alerts")
            for alert in emitted.values():
                alert_store.save_alert(alert.to_dict())
                await ws_manager.broadcast({
                    "type": "hotspot_alert",
                    "data": alert.to_dict(),
                    "timestamp": datetime.now().isoformat()
                })
                logger.info(f"Broadcasted alert: {alert.alert_id} - {alert.topic_trend.topic_title}")

                # 推送外部通知渠道（飞书/钉钉/企微等），失败不影响其他渠道
                try:
                    await _push_alert_to_channels(alert)
                except Exception as e:
                    logger.error(f"Alert notification failed: {e}")
        else:
            logger.debug("No hotspot alerts detected")

        # 记录本轮排名，供下一轮比较
        _prev_ranks = {
            pid: {it["title"]: it["rank"] for it in items}
            for pid, items in hotlist_data.items()
        }

    except Exception as e:
        logger.error(f"Error in analyze_and_broadcast_alerts: {e}")


def start_scheduler(interval_minutes: int = 10):
    """
    启动定时任务调度器
    
    Args:
        interval_minutes: 执行间隔（分钟）
    """
    scheduler.add_job(
        fetch_and_broadcast,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="data_fetch_job",
        name="Fetch and broadcast data updates",
        replace_existing=True
    )

    # 预警扫描独立调度：不依赖抓取轮是否跑完（抓取可能因 CDP 超时长时间挂住）
    scheduler.add_job(
        scan_alerts_from_db,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="alert_scan_job",
        name="Scan hotspot alerts from latest snapshot",
        replace_existing=True,
        max_instances=2,
        coalesce=True,
        next_run_time=datetime.now(),
    )
    
    scheduler.start()
    logger.info(f"Scheduler started with {interval_minutes} minute interval")


def stop_scheduler():
    """
    停止定时任务调度器
    """
    scheduler.shutdown()
    logger.info("Scheduler stopped")

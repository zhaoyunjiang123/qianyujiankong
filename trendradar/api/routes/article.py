# coding=utf-8
"""
文章详情 API

供前端"查看详情"弹窗使用：按链接抓取原文正文。

安全要点：
- 只允许 http/https，且禁止指向内网 / 回环 / 云元数据地址（防 SSRF）
- 同一链接短期内复用结果（抓取一次要几秒，重复点开不该重复打源站）
"""

import asyncio
import threading
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from trendradar.crawler.article import fetch_article, summarize

router = APIRouter(tags=["文章详情"])

# ------------------------------------------------------------
# URL 安全校验
# ------------------------------------------------------------

_BLOCKED_HOST_KEYWORDS = (
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "metadata.google.internal",
    "169.254.169.254",
)


def _is_safe_url(url: str) -> Tuple[bool, str]:
    """校验 URL 是否允许服务端抓取"""
    try:
        parsed = urlparse(url)
    except Exception:
        return False, "链接格式不合法"

    if parsed.scheme not in ("http", "https"):
        return False, "仅支持 http/https 链接"

    host = (parsed.hostname or "").lower()
    if not host:
        return False, "链接缺少域名"

    if any(k in host for k in _BLOCKED_HOST_KEYWORDS):
        return False, "该链接指向本机/内网地址，已拒绝"

    # 私有网段（简单判断，覆盖常见内网前缀）
    if host.startswith(("10.", "192.168.", "172.16.", "172.17.", "172.18.",
                        "172.19.", "172.2", "172.30.", "172.31.")):
        return False, "该链接指向内网地址，已拒绝"

    return True, ""


# ------------------------------------------------------------
# 结果缓存（TTL 30 分钟，最多 200 条）
# ------------------------------------------------------------

_CACHE_TTL = 30 * 60
_CACHE_MAX = 200
_cache: Dict[str, Tuple[float, dict]] = {}
_cache_lock = threading.Lock()


def _cache_get(key: str) -> Optional[dict]:
    with _cache_lock:
        item = _cache.get(key)
        if not item:
            return None
        ts, value = item
        if time.time() - ts > _CACHE_TTL:
            _cache.pop(key, None)
            return None
        return value


def _cache_put(key: str, value: dict) -> None:
    with _cache_lock:
        if len(_cache) >= _CACHE_MAX:
            # 简单淘汰：删掉最旧的 1/4
            oldest = sorted(_cache.items(), key=lambda kv: kv[1][0])[: max(1, _CACHE_MAX // 4)]
            for k, _ in oldest:
                _cache.pop(k, None)
        _cache[key] = (time.time(), value)


@router.get("/article")
async def get_article(
    url: str = Query(..., description="文章链接"),
    title: str = Query("", description="标题（用于摘要与镜像查找）"),
):
    """
    抓取文章正文

    返回抓到的正文、摘要与原始链接。被风控拦截时会尽力回退
    （搜索镜像 / 真实浏览器兜底），仍失败则给出可用的替代入口。
    """
    url = (url or "").strip()
    title = (title or "").strip()

    if not url:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "缺少文章链接"},
        )

    safe, reason = _is_safe_url(url)
    if not safe:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": reason},
        )

    cache_key = f"{url}||{title}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return {"success": True, "cached": True, "data": cached}

    try:
        # 抓取是同步阻塞操作（含浏览器兜底），放线程执行避免卡住事件循环
        result = await asyncio.to_thread(fetch_article, url, title)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": f"抓取失败：{e}"},
        )

    content = result.get("content") or ""
    data = {
        "fetched": bool(result.get("fetched", False)),
        "title": result.get("title") or title,
        "content": content,
        "summary": result.get("summary") or summarize(content, 150),
        "source_url": result.get("source_url") or url,
        "fallback_url": result.get("fallback_url") or "",
        "fallback_reason": result.get("fallback_reason") or "",
        "blocked": bool(result.get("blocked", False)),
        "via_browser": bool(result.get("via_browser", False)),
        "mirror_of": result.get("mirror_of") or "",
        "length": len(content),
    }

    _cache_put(cache_key, data)
    return {"success": True, "cached": False, "data": data}

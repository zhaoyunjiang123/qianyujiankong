# coding=utf-8
"""
浏览器模拟抓取模块

抖音/快手/微博/小红书等平台的搜索接口带签名或登录墙，纯 HTTP 请求拿不到数据。
本模块用 headless Chromium 模拟真实用户搜索“贵州”，拦截搜索接口响应，
按热度（点赞/播放/互动）排序取 Top N，作为这些平台的“贵州最火”榜单。

抓取失败（验证码/接口变更等）时返回空，调度器自动回退到全国榜关键词过滤结果。
"""

import logging
import os
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Dict, List
from urllib.parse import quote

logger = logging.getLogger(__name__)

KEYWORD = "贵州"
TOP_N = 20

# 一次性人工验证后保存的浏览器登录态目录（存在时才启用浏览器抓取）
PROFILE_DIR = Path(__file__).resolve().parents[2] / ".browser_profile"

# 真实 360 浏览器的远程调试端口（受信任会话，用于绕过抖音对自动化浏览器的风控）
CDP_URL = "http://localhost:9222"
_360_EXE = r"C:\Users\123\AppData\Roaming\360se6\Application\360se.exe"


def _ensure_cdp_browser() -> bool:
    """360 若没带调试端口启动，则拉起一个带 9222 调试端口的实例，等待端口就绪。"""
    try:
        urllib.request.urlopen("http://localhost:9222/json/version", timeout=2)
        return True
    except Exception:
        pass
    if not os.path.exists(_360_EXE):
        logger.warning(f"360 browser not found: {_360_EXE}")
        return False
    try:
        subprocess.Popen([_360_EXE, "--remote-debugging-port=9222"])
        for _ in range(15):
            time.sleep(1)
            try:
                urllib.request.urlopen("http://localhost:9222/json/version", timeout=2)
                return True
            except Exception:
                continue
    except Exception as e:
        logger.warning(f"start 360 debug failed: {e}")
    return False


# CDP 探测失败缓存：同一轮里抖音/快手都会尝试连接，端口不通时
# 每次都要等 15 秒拉起浏览器，连续两三次就把整轮抓取拖到分钟级。
_CDP_PROBE_FAILED_AT = 0.0
_CDP_PROBE_COOLDOWN = 180  # 秒


def _reset_cdp_probe_cache() -> None:
    """新一轮抓取开始前清除探测失败缓存，让端口恢复后能立即重新接入。"""
    global _CDP_PROBE_FAILED_AT
    _CDP_PROBE_FAILED_AT = 0.0


def _cdp_ready() -> bool:
    """带缓存的 CDP 可用性判断，避免每轮重复等待拉浏览器。"""
    global _CDP_PROBE_FAILED_AT
    if os.getenv("CLOUD_MODE", "0") == "1":
        return False
    if _CDP_PROBE_FAILED_AT and (time.time() - _CDP_PROBE_FAILED_AT) < _CDP_PROBE_COOLDOWN:
        return False
    if _ensure_cdp_browser():
        _CDP_PROBE_FAILED_AT = 0.0
        return True
    _CDP_PROBE_FAILED_AT = time.time()
    return False

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
)

_STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
window.chrome = window.chrome || {runtime: {}};
"""

# 走浏览器模拟抓取的平台ID
BROWSER_IDS = ["douyin", "kuaishou", "weibo", "xiaohongshu", "cls-hot"]


def _num(v) -> float:
    """热度值解析：支持 123 / '1.2万' 等格式"""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").strip()
    m = re.match(r"([\d.]+)\s*万", s)
    if m:
        return float(m.group(1)) * 10000
    try:
        return float(s)
    except ValueError:
        return 0.0


def _strip_html(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").strip()


def _make_results(items: List[tuple]) -> Dict[str, Dict]:
    """items: (热度, 标题, 链接)，按热度降序排名"""
    items = sorted(items, key=lambda x: x[0], reverse=True)
    results: Dict[str, Dict] = {}
    rank = 0
    for _heat, title, url in items:
        title = (title or "").strip()
        if not title or title in results:
            continue
        rank += 1
        results[title] = {"ranks": [rank], "url": url, "mobileUrl": ""}
        if rank >= TOP_N:
            break
    return results


def _wait_items(page, captured: list, seconds: int = 18) -> None:
    """轮询等待拦截到足够数据（必须用 Playwright 的 wait 驱动事件分发）"""
    for _ in range(seconds * 2):
        if len(captured) >= 10:
            return
        page.wait_for_timeout(500)


def _parse_douyin_card(text: str):
    """从抖音搜索卡片 innerText 解析 (标题, 热度)。
    卡片文本形态：时长 / 播放量 / 文案 / @作者 / 发布时间。"""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    heat = 0.0
    kept: List[str] = []
    for ln in lines:
        if re.match(r"^\d{1,2}:\d{2}$", ln):  # 时长
            continue
        if ln.startswith("@"):  # 作者
            continue
        if re.search(r"(年|月|周|天|小时|分钟|秒)前$", ln) and len(ln) <= 12:  # 相对时间
            continue
        m = re.match(r"^([\d.]+万?)$", ln)  # 热度数字
        if m and heat == 0:
            heat = _num(m.group(1))
            continue
        kept.append(ln)
    title = " ".join(kept)
    title = re.sub(r"@\S+", "", title)  # 行内 @提及
    title = re.sub(r"\s*\d+\s*(年|月|周|天|小时|分钟)前\s*$", "", title)  # 尾部相对时间
    title = re.sub(r"\s+", " ", title).strip()
    title = re.sub(r"^合集\s*", "", title)
    return title[:100], heat


_DY_CARD_JS = """
els => {
  const out = []; const seen = new Set();
  for (const a of els) {
    const m = (a.href || '').match(/\\/video\\/(\\d+)/);
    if (!m || seen.has(m[1])) continue;
    const card = a.closest('li') || a.parentElement;
    out.push({id: m[1], text: card ? card.innerText : a.innerText});
    seen.add(m[1]);
  }
  return out;
}
"""


def _collect_douyin_cards(page) -> List[tuple]:
    """滚动加载并解析当前页面上的抖音作品卡片，返回 (热度, 标题, 链接)"""
    captured: List[tuple] = []
    for _ in range(3):
        page.mouse.wheel(0, 2400)
        page.wait_for_timeout(1200)
    cards = page.eval_on_selector_all("a[href*='/video/']", _DY_CARD_JS)
    for c in cards:
        title, heat = _parse_douyin_card(c.get("text", ""))
        if title:
            captured.append((heat, title, f"https://www.douyin.com/video/{c.get('id', '')}"))
    return captured


def _fetch_douyin(ctx) -> Dict[str, Dict]:
    """持久化配置兜底路线（可能被滑块/风控拦截）"""
    captured: List[tuple] = []
    hot_words: List[dict] = []

    def on_resp(resp):
        try:
            if "/aweme/v1/web/general/search/single/" in resp.url or "/aweme/v1/web/search/item/" in resp.url:
                data = resp.json()
                for aw in data.get("aweme_list") or []:
                    stats = aw.get("statistics") or {}
                    heat = _num(stats.get("digg_count")) or _num(stats.get("play_count"))
                    captured.append((
                        heat,
                        aw.get("desc", ""),
                        f"https://www.douyin.com/video/{aw.get('aweme_id', '')}",
                    ))
            elif "/aweme/v1/web/hot/search/list/" in resp.url:
                data = resp.json()
                hot_words.extend((data.get("data") or {}).get("word_list") or [])
        except Exception:
            pass

    page = ctx.new_page()
    page.on("response", on_resp)
    try:
        page.goto(
            f"https://www.douyin.com/search/{quote(KEYWORD)}?type=video&sort_type=1&publish_time=0",
            wait_until="domcontentloaded", timeout=30000,
        )
        _wait_items(page, captured, seconds=10)
        captured.extend(_collect_douyin_cards(page))
        # 搜索被拦截时，用全国热搜里贵州相关词兜底
        if len(captured) < 10:
            from .extra_sources import is_guizhou_related
            for w in hot_words:
                word = (w.get("word") or "").strip()
                if word and is_guizhou_related(word):
                    captured.append((
                        _num(w.get("hot_value")),
                        word,
                        f"https://www.douyin.com/search/{quote(word)}",
                    ))
    finally:
        page.close()
    return _make_results(captured)


def _fetch_douyin_cdp(p) -> Dict[str, Dict]:
    """主路线：接管已登录、受信任的真实 360 浏览器（CDP），规避自动化风控。
    360 需以 --remote-debugging-port=9222 启动；连不上时返回空。"""
    try:
        browser = p.chromium.connect_over_cdp(CDP_URL)
    except Exception:
        if not _cdp_ready():
            logger.warning("Douyin CDP unavailable: 360 debug browser not reachable")
            return {}
        try:
            browser = p.chromium.connect_over_cdp(CDP_URL)
        except Exception as e:
            logger.warning(f"Douyin CDP connect failed: {e}")
            return {}
    try:
        ctx = browser.contexts[0]
        page = ctx.new_page()
        page.goto(
            f"https://www.douyin.com/search/{quote(KEYWORD)}?type=video&sort_type=1",
            wait_until="domcontentloaded", timeout=30000,
        )
        page.wait_for_timeout(8000)
        captured = _collect_douyin_cards(page)
        page.close()
        return _make_results(captured)
    except Exception as e:
        logger.warning(f"Douyin CDP fetch failed: {e}")
        return {}
    finally:
        try:
            browser.close()  # CDP 下仅断开连接，不关闭远端 360 浏览器
        except Exception:
            pass


def _collect_kuaishou(page) -> list:
    """在快手搜索页拦截 /rest/v/search/feed，收集真实作品链接"""
    captured = []

    def on_resp(resp):
        try:
            if "/rest/v/search/feed" in resp.url:
                data = resp.json()
                for f in data.get("feeds") or []:
                    ph = f.get("photo") or {}
                    caption = (ph.get("caption") or "").strip()
                    if not caption:
                        continue
                    captured.append((
                        _num(ph.get("likeCount")) + _num(ph.get("viewCount")) / 100,
                        caption,
                        f"https://www.kuaishou.com/short-video/{ph.get('id', '')}",
                    ))
        except Exception:
            pass

    page.on("response", on_resp)
    page.goto(
        f"https://www.kuaishou.com/search/video?searchKey={quote(KEYWORD)}",
        wait_until="domcontentloaded", timeout=30000,
    )
    _wait_items(page, captured)
    return captured


def _fetch_kuaishou(ctx) -> Dict[str, Dict]:
    """持久化登录态兜底"""
    page = ctx.new_page()
    try:
        captured = _collect_kuaishou(page)
    finally:
        page.close()
    return _make_results(captured)


def _fetch_kuaishou_cdp(p) -> Dict[str, Dict]:
    """主路线：接管用户已登录的真实 360 浏览器（CDP），
    抓到的作品 id 与用户会话一致，详情页可直接打开视频。"""
    try:
        browser = p.chromium.connect_over_cdp(CDP_URL)
    except Exception:
        if not _cdp_ready():
            logger.warning("Kuaishou CDP unavailable: 360 debug browser not reachable")
            return {}
        try:
            browser = p.chromium.connect_over_cdp(CDP_URL)
        except Exception as e:
            logger.warning(f"Kuaishou CDP connect failed: {e}")
            return {}
    try:
        ctx = browser.contexts[0]
        page = ctx.new_page()
        captured = _collect_kuaishou(page)
        page.close()
        return _make_results(captured)
    except Exception as e:
        logger.warning(f"Kuaishou CDP fetch failed: {e}")
        return {}
    finally:
        try:
            browser.close()  # CDP 下仅断开连接，不关闭远端 360 浏览器
        except Exception:
            pass


def _fetch_weibo(ctx) -> Dict[str, Dict]:
    """微博桌面版搜索（按热度排序），SSR 页面直接解析卡片"""
    page = ctx.new_page()
    try:
        page.goto(
            f"https://s.weibo.com/weibo?q={quote(KEYWORD)}&sort=hot",
            wait_until="domcontentloaded", timeout=30000,
        )
        try:
            page.wait_for_selector("div.card-wrap", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(1500)
        html = page.content()
    finally:
        page.close()

    captured = []
    cards = re.split(r'<div[^>]*class="card-wrap"', html)[1:]
    for card in cards:
        tm = re.search(r'<p[^>]*node-type="feed_list_content_full"[^>]*>(.*?)</p>', card, re.DOTALL)
        if not tm:
            tm = re.search(r'<p[^>]*node-type="feed_list_content"[^>]*>(.*?)</p>', card, re.DOTALL)
        if not tm:
            continue
        title = _strip_html(tm.group(1))
        title = re.sub(r"\s+", " ", title).strip()
        if not title:
            continue
        nums = re.findall(r'(\d+(?:\.\d+)?万?)\s*</span>', card)
        if not nums:
            nums = re.findall(r'(?:转发|评论|赞)\s*([\d.]+万?)', card)
        heat = sum(_num(n) for n in nums[:3])
        um = re.search(r'href="(//weibo\.com/\d+/[^"?]+)', card)
        url = "https:" + um.group(1) if um else f"https://s.weibo.com/weibo?q={quote(KEYWORD)}"
        captured.append((heat, title[:80], url))
    return _make_results(captured)


def _fetch_xiaohongshu(ctx) -> Dict[str, Dict]:
    captured = []

    def on_resp(resp):
        try:
            if "/search/notes" in resp.url:
                data = resp.json()
                for item in (data.get("data") or {}).get("items") or []:
                    nc = item.get("note_card") or {}
                    inter = nc.get("interact_info") or {}
                    captured.append((
                        _num(inter.get("liked_count")),
                        nc.get("display_title", ""),
                        f"https://www.xiaohongshu.com/explore/{item.get('id', '')}",
                    ))
        except Exception:
            pass

    page = ctx.new_page()
    page.on("response", on_resp)
    try:
        page.goto(
            f"https://www.xiaohongshu.com/search_result?keyword={quote(KEYWORD)}&sort=popularity_descending",
            wait_until="domcontentloaded", timeout=30000,
        )
        _wait_items(page, captured)
    finally:
        page.close()
    return _make_results(captured)


def _fetch_cls(ctx) -> Dict[str, Dict]:
    """财联社搜索贵州电报（无需登录），DOM 解析【标题】与详情链接"""
    page = ctx.new_page()
    try:
        page.goto(
            f"https://www.cls.cn/searchPage?keyword={quote(KEYWORD)}&type=telegram",
            wait_until="domcontentloaded", timeout=30000,
        )
        page.wait_for_timeout(6000)
        pairs = page.eval_on_selector_all(
            "a[href*='/detail/']",
            "els => els.map(e => [e.href, e.innerText])",
        )
    finally:
        page.close()
    results: Dict[str, Dict] = {}
    for href, txt in pairs:
        m = re.search(r"【(.+?)】", txt or "")
        if not m:
            continue
        title = re.sub(r"\s+", " ", m.group(1)).strip()
        if not title or title in results:
            continue
        results[title] = {"ranks": [len(results) + 1], "url": href, "mobileUrl": ""}
        if len(results) >= TOP_N:
            break
    return results


_FETCHERS = {
    "douyin": _fetch_douyin,
    "kuaishou": _fetch_kuaishou,
    "weibo": _fetch_weibo,
    "xiaohongshu": _fetch_xiaohongshu,
    "cls-hot": _fetch_cls,
}


# 防止上一轮超时后残留线程与新一轮重复启动，竞争同一持久化目录导致锁冲突
_BROWSER_HOT_LOCK = threading.Lock()


def fetch_browser_hot() -> Dict[str, Dict[str, Dict]]:
    """一次浏览器会话抓取签名墙平台的贵州最火内容。
    抖音优先接管已登录的真实 360 浏览器（CDP），其余平台复用持久化登录态。"""
    # 云端没有用户本机 360 浏览器登录态，直接跳过，避免每轮白等超时。
    if os.getenv("CLOUD_MODE", "0") == "1":
        logger.debug("CLOUD_MODE enabled; skip local browser CDP fetch")
        return {}
    if not PROFILE_DIR.exists():
        return {}

    from playwright.sync_api import sync_playwright

    # 上一轮若仍在后台运行（wait_for 超时不会杀线程），直接跳过本轮，避免累积
    if not _BROWSER_HOT_LOCK.acquire(blocking=False):
        logger.warning("Browser hot fetch still running from previous cycle; skip")
        return {}

    _reset_cdp_probe_cache()
    out: Dict[str, Dict[str, Dict]] = {}
    try:
        with sync_playwright() as p:
            # 抖音：优先走真实 360 浏览器 CDP（受信任会话，规避自动化风控）
            try:
                dy = _fetch_douyin_cdp(p)
                if dy:
                    out["douyin"] = dy
                    logger.info(f"Browser hot douyin: {len(dy)} items (CDP)")
            except Exception as e:
                logger.warning(f"Browser hot douyin CDP failed: {e}")

            # 快手：同样优先走已登录 360（作品 id 与用户会话一致，详情可直接打开）
            try:
                ks = _fetch_kuaishou_cdp(p)
                if ks:
                    out["kuaishou"] = ks
                    logger.info(f"Browser hot kuaishou: {len(ks)} items (CDP)")
            except Exception as e:
                logger.warning(f"Browser hot kuaishou CDP failed: {e}")

            # 其余平台（以及 CDP 不可用时的抖音/快手兜底）走持久化配置
            ctx = p.chromium.launch_persistent_context(
                str(PROFILE_DIR),
                headless=False,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--window-position=-32000,-32000",
                    "--window-size=1366,900",
                ],
                user_agent=_UA,
                locale="zh-CN",
                viewport={"width": 1366, "height": 900},
            )
            try:
                ctx.add_init_script(_STEALTH_JS)
                for pid in BROWSER_IDS:
                    try:
                        if pid == "douyin":
                            if "douyin" in out:
                                continue
                            res = _fetch_douyin(ctx)
                        elif pid == "kuaishou":
                            if "kuaishou" in out:
                                continue
                            res = _fetch_kuaishou(ctx)
                        else:
                            res = _FETCHERS[pid](ctx)
                        if res:
                            out[pid] = res
                            logger.info(f"Browser hot {pid}: {len(res)} items")
                        else:
                            logger.warning(f"Browser hot {pid}: empty (captcha or API change)")
                    except Exception as e:
                        logger.warning(f"Browser hot {pid} failed: {e}")
            finally:
                ctx.close()
    finally:
        _BROWSER_HOT_LOCK.release()
    return out
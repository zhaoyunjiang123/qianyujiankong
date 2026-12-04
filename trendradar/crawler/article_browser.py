# coding=utf-8
"""
浏览器兜底抓取正文

知乎、贴吧这类站点会封禁程序化访问（403 / 安全验证），
纯 HTTP 请求拿不到正文。但本项目已经接管了用户真实浏览器的
登录态（360 + CDP），用那个会话去打开页面就能拿到内容。

只在 HTTP 抓取失败时启用；浏览器不可用时静默降级。
"""

import logging
import re
import threading
from typing import Any, Dict, Optional

from .article import _BLOCK_TAGS, _DROP_TAGS, _normalize

logger = logging.getLogger(__name__)

# 浏览器会话串行锁：同一个浏览器实例不能并发开多个页面，
# 并发调用会互相抢占导致 TimeoutError
_BROWSER_LOCK = threading.Lock()

# 360 浏览器的远程调试端口（与 browser_sources 保持一致）
CDP_URL = "http://localhost:9222"

# 浏览器抓取超时（秒）—— 比 HTTP 宽松些，JS 渲染站点需要时间
BROWSER_TIMEOUT = 20000

# 浏览器兜底的整体时限（秒）—— 浏览器不可用时快速失败，
# 不能让详情接口一直挂着
BROWSER_OVERALL_TIMEOUT = 35

# 正文候选选择器：按顺序尝试，取到足够长的文本就用
CONTENT_SELECTORS = (
    "div.Post-RichText",          # 知乎正文
    "div.d_post_content",         # 贴吧正文
    "div#js_content",             # 贴吧旧版
    "div.news_txt",               # 澎湃
    "div.article-content",
    "div.TRS_Editor",
    "div.detail",
    "article",
    "main",
    "#content",
)

# 页面导航/侧栏/页脚的噪音短语 —— 抽到正文后要剔除
NOISE_PHRASES = (
    "登录探索更多内容", "登录后查看更多", "发贴", "回复", "分享",
    "收藏", "点赞", "评论", "举报", "版权所有", "免责声明",
    "关于我们", "联系我们", "隐私政策", "用户协议", "京ICP",
    "点击查看更多", "展开全文", "阅读全文", "下载客户端",
    "无障碍", "意见反馈", "返回顶部", "关注我们", "微信扫码",
    "上一页", "下一页", "首页", "尾页", "相关推荐", "热门推荐",
    "关注", "取消关注", "人气楷模", "楼主", "楼主大大",
)

# 纯噪音行（整行匹配即丢弃）—— 贴吧这类页面的侧栏元素
NOISE_EXACT = {
    "吧", "登录", "注册", "首页", "消息", "我的", "设置",
    "新帖", "目录", "搜索", "更多", "全部", "热门", "关注",
    "分享", "收藏", "评论", "回复", "举报", "赞",
}


def _extract_after_title(text: str, title: str) -> str:
    """
    以标题为锚点截取正文。

    贴吧等站点的正文紧跟在标题之后，但在 DOM 里没有独立的容器，
    只能按文本位置切。标题做过清洗（去平台后缀），所以做模糊匹配。
    """
    if not text or not title:
        return ""

    # 取标题里较长的连续片段做锚点（前 8 个字通常足够唯一）
    anchor_len = min(10, len(title))
    anchor = title[:anchor_len].strip()
    if len(anchor) < 4:
        anchor = title.strip()[:4]

    idx = text.find(anchor)
    if idx < 0:
        # 逐段降级尝试
        for size in range(len(anchor) - 1, 3, -1):
            for start in range(0, max(1, len(anchor) - size + 1)):
                candidate = anchor[start:start + size]
                idx = text.find(candidate)
                if idx >= 0:
                    anchor = candidate
                    break
            if idx >= 0:
                break

    if idx < 0:
        return ""

    body = text[idx + len(anchor):]
    return _normalize(body)


def _is_error_page(text: str) -> bool:
    """判断抓到的文本是不是风控/错误提示"""
    if not text:
        return True
    head = text[:400].lower()
    markers = (
        "请求存在异常", "暂时限制本次访问", "安全验证", "请输入验证码",
        "访问被拒绝", "403 forbidden", "captcha", "请完成验证",
        "异常，请稍后", "系统繁忙",
    )
    return any(m in head for m in markers)


def _strip_noise(text: str) -> str:
    """
    剔除导航噪音行。

    贴吧这类页面正文容器里混进了侧栏内容（楼层号、吧名、"登录探索更多内容"
    等），逐行过滤掉明显的噪音，只保留成段落的正文。
    """
    if not text:
        return text

    lines = [ln.strip() for ln in text.split("\n")]
    kept: list[str] = []
    for ln in lines:
        if not ln:
            kept.append("")
            continue
        # 纯数字（楼层号）跳过
        if ln.isdigit():
            continue
        # 整行就是导航词
        if ln in NOISE_EXACT:
            continue
        # 命中噪音短语且整行较短 —— 大概率是导航
        if len(ln) <= 30 and any(p in ln for p in NOISE_PHRASES):
            continue
        kept.append(ln)

    out = "\n".join(kept)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def _connect():
    """连接已开调试端口的浏览器，失败返回 None"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None, None

    try:
        pw = sync_playwright().start()
        browser = pw.chromium.connect_over_cdp(CDP_URL, timeout=8000)
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        return pw, ctx
    except Exception as e:
        logger.debug(f"浏览器兜底不可用: {e}")
        try:
            pw.stop()
        except Exception:
            pass
        return None, None


def _extract_from_html(html_text: str) -> str:
    """从渲染后的 HTML 里取正文文本"""
    from .article import _TextExtractor

    parser = _TextExtractor()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        pass
    return _normalize(parser.get_text())


def fetch_with_browser(
    url: str,
    title: str = "",
    timeout: int = BROWSER_TIMEOUT,
) -> Optional[str]:
    """
    用真实浏览器打开页面并提取正文文本

    Args:
        url: 文章链接
        title: 标题 —— 用于在整页文本里定位正文起点
        timeout: 超时毫秒

    Returns:
        正文文本；失败返回 None
    """
    # 同一浏览器不能并发开多页 —— 串行化，避免互相抢占导致超时
    if not _BROWSER_LOCK.acquire(timeout=BROWSER_OVERALL_TIMEOUT):
        logger.debug("浏览器兜底排队超时，跳过")
        return None

    try:
        return _fetch_with_browser_locked(url, title, timeout)
    finally:
        _BROWSER_LOCK.release()


def _fetch_with_browser_locked(
    url: str,
    title: str = "",
    timeout: int = BROWSER_TIMEOUT,
) -> Optional[str]:
    """在锁保护下执行浏览器抓取"""
    pw, ctx = _connect()
    if pw is None:
        return None

    page = None
    try:
        page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=timeout)
        # 等 JS 渲染完成
        page.wait_for_timeout(2500)

        best = ""
        for sel in CONTENT_SELECTORS:
            try:
                nodes = page.query_selector_all(sel)
            except Exception:
                continue
            for node in nodes:
                try:
                    text = _strip_noise(_normalize(node.inner_text()))
                except Exception:
                    continue
                if len(text) > len(best):
                    best = text
            # 找到足够长的正文就停
            if len(best) > 200:
                break

        if len(best) < 120:
            # 退化：整页文本（贴吧等站点的正文不在专用容器里）
            try:
                whole = _strip_noise(_normalize(page.inner_text("body")))
            except Exception:
                whole = ""

            # 用标题定位正文起点 —— 标题后面往往就是正文
            if whole and title:
                anchored = _extract_after_title(whole, title)
                if len(anchored) > len(best):
                    best = anchored
            if len(best) < len(whole):
                best = whole

        # 抽到的其实是风控提示 —— 视为失败
        if _is_error_page(best):
            logger.debug(f"浏览器抓取到的是拦截页: {url}")
            return None

        return best if len(best) >= 80 else None
    except Exception as e:
        logger.debug(f"浏览器抓取失败 {url}: {e}")
        return None
    finally:
        if page is not None:
            try:
                page.close()
            except Exception:
                pass
        try:
            pw.stop()
        except Exception:
            pass

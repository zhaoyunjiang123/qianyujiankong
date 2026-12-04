# coding=utf-8
"""
文章详情抓取

热点榜单条目只有标题和链接，"查看详情"如果直接 window.open 原链，
会遇到各类拦截：
  - 知乎：返回 403 封禁页（JSON 错误文本）
  - 贴吧：跳转百度安全验证
  - 抖音 / 澎湃：JS 渲染 + 自动化风控，goto 超时

本模块用后端请求把正文取回来，由前端在系统内弹窗展示。
只依赖 Python 标准库（html.parser）+ requests，不引入 bs4/lxml
—— 项目已有依赖 peer 冲突，不再增加第三方包。

对被拦截的站点，自动回退到搜索引擎的缓存/快照链接，
保证弹窗里至少能看到标题、摘要和原文入口。
"""

import html
import re
import ssl
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlparse

import requests
from html.parser import HTMLParser

# 请求超时（秒）
FETCH_TIMEOUT = 12

# 桌面端 UA —— 移动端 UA 常被直接拒绝
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# 各站点的正文容器：优先用站点专用选择器，命中不了再退回通用规则
SITE_CONTENT_SELECTORS = {
    "thepaper.cn": ["div.news_txt", "div#paragraph", "div.content", "article"],
    "weibo.com": ["div#pl_feedlist_core", "div.card-wrap", "article"],
    "163.com": ["div.post_body", "div#content", "article"],
    "qq.com": ["div.content-article", "div#ArticleContent", "article"],
    "sina.com.cn": ["div#artibody", "article"],
    "people.com.cn": ["div.rm_txt_con", "div.text_c", "article"],
    "chinanews.com": ["div.left_zw", "div.content_desc", "article"],
    "gov.cn": ["div.TRS_Editor", "div.article", "div.content", "article"],
    "news.cn": ["div.detail", "div.article", "article"],
    "xinhuanet.com": ["div.main-aticle", "article"],
    "bilibili.com": ["div.video-info-container", "article"],
    "baijiahao.baidu.com": ["div.article-content", "article"],
    "baidu.com": ["div.article-content", "div.c-abstract", "article"],
    "zhihu.com": ["div.Post-RichText", "article"],
    "tieba.baidu.com": ["div.d_post_content", "article"],
    "douyin.com": ["div.video-info", "article"],
    "kuaishou.com": ["div.caption", "article"],
    "xiaohongshu.com": ["div.note-content", "article"],
    "cls.cn": ["div.article-content", "article"],
    "toutiao.com": ["article", "div.article-content"],
    "toutiao.com.cn": ["article", "div.article-content"],
}

# 站点级请求头补充：有些站必须带 Refer 才给正文
SITE_HEADERS = {
    "zhihu.com": {"Referer": "https://www.zhihu.com/"},
    "tieba.baidu.com": {"Referer": "https://tieba.baidu.com/"},
    "douyin.com": {"Referer": "https://www.douyin.com/"},
    "xiaohongshu.com": {"Referer": "https://www.xiaohongshu.com/"},
    "weibo.com": {"Referer": "https://weibo.com/"},
    "bilibili.com": {"Referer": "https://www.bilibili.com/"},
    "baijiahao.baidu.com": {"Referer": "https://baijiahao.baidu.com/"},
}

# 明显是导航/列表/话题页的链接 —— 打开也看不到正文
NON_ARTICLE_PATTERNS = (
    re.compile(r"/search/"),
    re.compile(r"/hashtag/"),
    re.compile(r"/tag/"),
    re.compile(r"/hot\b"),
    re.compile(r"^https?://[^/]+/?$"),
)

# 这些站点已知会封禁程序化访问，命中就走回退
BLOCKED_HOSTS = ("zhihu.com", "zhuanlan.zhihu.com", "tieba.baidu.com")

# 导航/栏目的常见词 —— 正文里出现这些行，多半是没抽到真正的正文容器
NAV_WORDS = (
    "首页", "要闻", "时政", "地方", "观点", "理论", "党建", "人事",
    "纪检", "部门", "地方频道", "专题", "视频", "图片", "评论",
    "登录", "注册", "客户端", "网站地图", "联系我们", "版权",
    "扫一扫", "分享到", "字号", "打印", "分享", "收藏",
)

# 站点正文容器（比通用规则更准）—— 按 host 匹配
SITE_CONTENT_HINTS = {
    "gz.people.com.cn": "div.rm_txt_con",
    "m.people.cn": "div.rm_txt_con",
    "people.com.cn": "div.rm_txt_con",
    "gz.news.cn": "div.detail",
    "news.cn": "div.detail",
    "xinhuanet.com": "div.main-aticle",
    "gz.chinanews.com": "div.left_zw",
    "chinanews.com": "div.left_zw",
    "guizhou.gov.cn": "div.TRS_Editor",
    "gov.cn": "div.TRS_Editor",
    "thepaper.cn": "div.news_txt",
    "cls.cn": "div.article-content",
    "baijiahao.baidu.com": "div.article-content",
    "sohu.com": "article",
    "163.com": "div.post_body",
    "qq.com": "div.content-article",
    "sina.com.cn": "div#artibody",
}

# 从 HTML 里抠出 <title>
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
# meta description
_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']', re.I | re.S
)
_DESC_RE2 = re.compile(
    r'<meta[^>]+content=["\'](.*?)["\'][^>]+name=["\']description["\']', re.I | re.S
)

# 脚本/样式/注释，先剥掉再抽正文
_STRIP_RE = re.compile(
    r"<(script|style|noscript|iframe|svg|canvas)\b[^>]*>.*?</\1>", re.I | re.S
)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)

# 标签之间的纯文本里，这些是要丢掉的
_DROP_TAGS = {"script", "style", "noscript", "svg", "canvas", "iframe", "form", "button"}

# 段落级标签，正文抽取时保留换行
_BLOCK_TAGS = {
    "p", "div", "section", "article", "br", "li", "tr", "h1", "h2", "h3",
    "h4", "h5", "h6", "blockquote", "pre", "td",
}


class _TextExtractor(HTMLParser):
    """从 HTML 中抽取可见文本（保留段落换行）"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: List[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _DROP_TAGS:
            self._skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _DROP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title_parts.append(data)
        if self._skip_depth > 0:
            return
        text = data.strip()
        if text:
            self.parts.append(text)

    def get_text(self) -> str:
        raw = "".join(self.parts)
        # 压缩多余空行
        raw = re.sub(r"[ \t\xa0]+", " ", raw)
        raw = re.sub(r"\n\s*\n+", "\n", raw)
        return raw.strip()


def _host(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return ""


def _is_non_article(url: str) -> bool:
    """判断链接是否指向非文章页（导航/话题/搜索）"""
    for pat in NON_ARTICLE_PATTERNS:
        if pat.search(url):
            return True
    return False


def _build_search_fallback(url: str, title: str) -> Dict[str, Any]:
    """构造回退方案：用搜索引擎找同一篇文章的可用入口"""
    query = title or url
    search_url = f"https://www.bing.com/search?q={quote(query)}"
    return {
        "fetched": False,
        "title": title,
        "content": "",
        "summary": "该页面限制了程序化访问，可通过下方入口查看原文。",
        "source_url": url,
        "fallback_url": search_url,
        "fallback_reason": "原站限制了直接访问（风控/需验证）",
        "blocked": True,
    }


def find_mirror(title: str, exclude_url: str = "") -> List[str]:
    """
    用搜索引擎找同标题/关键词的可访问镜像链接。

    原站被封禁时（知乎、贴吧），搜索结果里往往有新闻站转载版，
    那类页面通常可以正常抓取。

    Args:
        title: 原始标题
        exclude_url: 原链接 —— 与它完全相同的候选会被排除

    Returns:
        候选链接列表（按可抓取概率排序，最多 3 条）
    """
    query = (title or "").strip()
    if len(query) < 4:
        return []

    # 去掉话题标签、书名号等噪声，保留实词
    query = re.sub(r"[#【】\[\]<>《》“”\"'｜|]+", " ", query).strip()
    query = re.sub(r"\s+", " ", query)
    if len(query) < 4:
        return []

    headers = {
        "User-Agent": DESKTOP_UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    try:
        resp = requests.get(
            f"https://www.bing.com/search?q={quote(query)}",
            headers=headers,
            timeout=10,
            verify=False,
        )
        if resp.status_code != 200:
            return []
        resp.encoding = resp.apparent_encoding or "utf-8"
        text = resp.text
    except Exception:
        return []

    # 提取结果链接
    candidates = re.findall(r'href="(https?://[^"]{15,150})"', text)
    # 过滤搜索引擎自身与聚合页
    skip = ("bing.com", "microsoft", "msn.com", "go.microsoft", "w3.org", "bing.net")

    # 百科/词典/文库类页面永远不是原文，直接排除
    wiki_like = ("baike.baidu.com", "baike.com", "wiki", "wikipedia",
                 "zhidao.baidu", "wenku.baidu", "doc88", "docin", "360百科")

    # 按优先级排序：新闻站转载版最容易正常抓取
    preferred = ("news.qq.com", "163.com", "sohu.com", "sina.com.cn",
                 "ifeng.com", "thepaper.cn", "people.com.cn", "chinanews.com",
                 "xinhuanet.com", "gov.cn", "news.cn", "baijiahao.baidu.com",
                 "toutiao.com", "huanqiu.com", "cnr.cn", "china.com.cn")

    scored: List[tuple] = []
    seen = set()
    for link in candidates:
        if any(s in link for s in skip):
            continue
        if any(s in link for s in wiki_like):
            continue
        if link.rstrip("/") == (exclude_url or "").rstrip("/"):
            continue
        host = _host(link)
        if not host or host in seen:
            continue
        # 只接受像文章页的链接
        if not re.search(r"\.(html?|shtml)$|/detail/|/article|/news/|/p/\d|/video/", link):
            continue
        seen.add(host)
        # 已知会封禁程序化访问的站点，镜像没意义
        if any(b in host for b in BLOCKED_HOSTS):
            continue
        score = 0
        for i, pref in enumerate(preferred):
            if pref in host:
                score = len(preferred) - i
                break
        scored.append((score, link))

    if not scored:
        return []
    scored.sort(key=lambda x: -x[0])
    # 返回多个候选，交给调用方逐个尝试（第一个可能同样被封）
    return [link for _, link in scored[:3]]


def _normalize(text: str) -> str:
    """文本规整"""
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_meta(html_text: str) -> Dict[str, str]:
    """提取 title 与 description"""
    out = {"title": "", "description": ""}
    m = _TITLE_RE.search(html_text)
    if m:
        out["title"] = _normalize(m.group(1))
    for rx in (_DESC_RE, _DESC_RE2):
        m = rx.search(html_text)
        if m:
            out["description"] = _normalize(m.group(1))
            break
    return out


def _extract_balanced_block(html_text: str, start_pat, tag: str) -> str:
    """
    按标签配对提取完整块内容。

    正则的 "(.*?)</div>" 会在第一个 </div> 处停下，而正文容器里通常
    还有嵌套 div（非贪婪匹配拿不到真正的正文）。这里手工数标签深度。
    """
    m = start_pat.search(html_text)
    if not m:
        return ""

    start = m.end()
    depth = 1
    pos = start
    tag_re = re.compile(rf"<{tag}\b[^>]*>|</{tag}\s*>", re.I)

    while pos < len(html_text):
        tm = tag_re.search(html_text, pos)
        if not tm:
            break
        if tm.group(0).startswith("</"):
            depth -= 1
            if depth == 0:
                return html_text[start:tm.start()]
        else:
            depth += 1
        pos = tm.end()

    # 没配平（HTML 不完整）—— 退到下一个同名结束标签
    end = html_text.lower().find(f"</{tag}", start)
    if end > 0:
        return html_text[start:end]
    return ""


def _pick_content_block(html_text: str, host: str) -> str:
    """
    优先取站点专用正文容器，取不到再退回整页抽取

    选择器支持三种写法：
      div.xxx   —— class 名包含 xxx 即可（人民网是 "rm_txt_con cf"，精确匹配会漏）
      div#xxx   —— id 精确匹配
      div       —— 标签名精确匹配
    """
    # 站点专用容器优先级最高
    hint = SITE_CONTENT_HINTS.get(host)
    selectors: List[str] = []
    if hint:
        selectors.append(hint)
    selectors.extend(SITE_CONTENT_SELECTORS.get(host, []))
    selectors.append("__all__")  # 兜底标记：整页抽取

    for sel in selectors:
        if sel == "__all__":
            return html_text

        m = re.match(r"^([a-zA-Z][\w-]*)?(?:#([\w-]+)|\.([\w-]+))?$", sel)
        if not m:
            continue
        tag = m.group(1) or "[a-z]+"
        pid = m.group(2)
        cls = m.group(3)

        if pid:
            pattern = re.compile(
                rf"<{tag}\b[^>]*id=\"{re.escape(pid)}\"[^>]*>(.*?)</{tag}>",
                re.I | re.S,
            )
        elif cls:
            # class 名包含匹配（class="rm_txt_con cf" 也能命中 rm_txt_con）
            start_pat = re.compile(
                rf"<{tag}\b[^>]*class=\"[^\"]*\b{re.escape(cls)}\b[^\"]*\"[^>]*>",
                re.I,
            )
            block = _extract_balanced_block(html_text, start_pat, tag)
            if block and len(re.sub(r"<[^>]+>", "", block).strip()) > 80:
                return block
            continue
        else:
            pattern = re.compile(rf"<{tag}\b[^>]*>(.*?)</{tag}>", re.I | re.S)

        found = pattern.search(html_text)
        if found:
            block = found.group(1)
            # 容器太短说明没命中真正的正文
            if len(re.sub(r"<[^>]+>", "", block).strip()) > 80:
                return block
    return html_text


def _strip_nav_lines(text: str) -> str:
    """
    剔除正文里混入的导航行。

    没抽到正文容器时，整页文本里会混着"首页/要闻/时政/党网·时政"这类栏目名，
    它们是导航不是文章内容。

    判据：短行（≤12 字）且不含句读 —— 完整句子一定有标点，而导航项没有。
    含较多数字的短行保留（可能是带编号的小标题）。
    """
    if not text:
        return text

    lines = text.split("\n")
    kept: List[str] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            kept.append(ln)
            continue

        if len(s) <= 12:
            # 有句读 -> 是句子，留
            if any(p in s for p in "。！？!?，,；;：:"):
                kept.append(ln)
                continue
            # 纯导航词 -> 丢
            if s in NAV_WORDS:
                continue
            # 含较多数字 -> 可能是编号小标题，留
            if sum(c.isdigit() for c in s) >= 3:
                kept.append(ln)
                continue
            # 其它短行：一律当导航丢掉
            continue

        kept.append(ln)

    out = "\n".join(kept)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def fetch_article(url: str, title: str = "") -> Dict[str, Any]:
    """
    抓取文章正文

    Args:
        url: 文章链接
        title: 标题（用于回退方案与摘要）

    Returns:
        {
            fetched: 是否成功取到正文,
            title, content, summary, source_url,
            fallback_url, fallback_reason, blocked
        }
    """
    url = (url or "").strip()
    if not url:
        return {
            "fetched": False,
            "title": title,
            "content": "",
            "summary": "该条目没有可用的原文链接。",
            "source_url": "",
            "fallback_url": "",
            "fallback_reason": "无链接",
            "blocked": False,
        }

    # 明确指向非文章页 —— 直接给回退，不浪费一次请求
    if _is_non_article(url):
        result = _build_search_fallback(url, title)
        result["fallback_reason"] = "该链接指向话题/搜索页，不是具体文章"
        return result

    host = _host(url)
    headers = {
        "User-Agent": DESKTOP_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
    }
    headers.update(SITE_HEADERS.get(host, {}))

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    try:
        resp = requests.get(url, headers=headers, timeout=FETCH_TIMEOUT, verify=False)
        resp.encoding = resp.apparent_encoding or resp.encoding or "utf-8"
        html_text = resp.text
        status = resp.status_code
    except requests.exceptions.Timeout:
        return _build_search_fallback(url, title)
    except Exception as e:
        result = _build_search_fallback(url, title)
        result["fallback_reason"] = f"抓取失败：{type(e).__name__}"
        return result

    # 状态码异常，或返回的是 JSON 错误页 / 验证页
    meta = _extract_meta(html_text)
    if status != 200 or _looks_blocked(html_text, meta):
        return _blocked_result(url, title, status, meta)

    # 抽取正文
    block = _pick_content_block(html_text, host)
    parser = _TextExtractor()
    try:
        parser.feed(block)
        parser.close()
    except Exception:
        pass

    content = _normalize(parser.get_text())
    content = _strip_nav_lines(content)
    page_title = meta.get("title") or title

    # 正文太短 —— 多半是 JS 渲染的壳页面
    if len(content) < 120:
        return _js_rendered_result(url, title, page_title, content)

    # 内容像导航/列表页而不是正文 —— 短行占比过高就是特征
    if _looks_like_navigation(content):
        return _navigation_result(url, title, page_title)

    # 没抽到正文容器时，用标题锚点切出正文（标题后面往往就是正文）
    # 优先用页面标题（更准确），传入的榜单标题可能带平台后缀
    for anchor_title in (page_title, title):
        if not anchor_title:
            continue
        anchored = _extract_after_title(content, anchor_title)
        if len(anchored) >= 120 and len(anchored) < len(content):
            content = anchored
            break

    # 超长说明抓到的是整页列表 —— 截断到合理长度
    if len(content) > 30000:
        content = content[:30000] + "\n\n（内容较长，已截断）"

    # 标题里常带 "_平台名" 之类的后缀，去掉
    if page_title:
        page_title = re.split(r"[_|]\s*\S{2,8}$", page_title)[0].strip()

    return {
        "fetched": True,
        "title": page_title or title,
        "content": content,
        "summary": meta.get("description") or content[:120],
        "source_url": url,
        "fallback_url": "",
        "fallback_reason": "",
        "blocked": False,
    }


def _extract_after_title(text: str, title: str) -> str:
    """
    以标题为锚点截取正文。

    有些页面没有独立的正文容器，正文紧跟在标题之后，
    只能按文本位置切。标题做过清洗（去平台后缀），所以做模糊匹配。
    """
    if not text or not title:
        return ""

    # 取标题里较长的连续片段做锚点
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

    # 标题在页面里通常出现多次（标题栏 + 正文前的小标题）。
    # 若第一次出现后面紧跟的内容很短，说明那不是正文起点，
    # 继续找下一次出现的位置。
    while idx >= 0:
        rest = text[idx + len(anchor):].lstrip()
        if len(rest) >= 120:
            break
        nxt = text.find(anchor, idx + len(anchor))
        if nxt < 0:
            break
        idx = nxt

    return _normalize(text[idx + len(anchor):])


def _looks_like_navigation(content: str) -> bool:
    """
    判断抽到的内容是不是导航/列表页而不是正文。

    判据不是行长分布（文章页常被导航区稀释，分布和列表页很像），
    而是"有没有成段的长文本"：
      - 正文页：存在若干超过 80 字的连续段落
      - 列表页：全是短条目，没有任何长段落
    """
    lines = [ln.strip() for ln in content.split("\n") if ln.strip()]
    if not lines:
        return False

    long_lines = [ln for ln in lines if len(ln) >= 80]
    # 完全没有长段落 —— 是列表/导航
    if not long_lines:
        return True

    # 长段落很少，且总长度占比也很小 —— 主体仍是列表
    long_chars = sum(len(ln) for ln in long_lines)
    if long_chars < 200 and len(long_lines) <= 2:
        return True

    return False


def _navigation_result(url: str, title: str, page_title: str) -> Dict[str, Any]:
    """链接指向频道/列表页：给出替代入口"""
    result = _build_search_fallback(url, title)
    result["title"] = page_title or title
    result["fallback_reason"] = "该链接指向栏目/列表页，未指向具体文章"

    for mirror in find_mirror(title or page_title, exclude_url=url):
        mirrored = fetch_article(mirror, title)
        if mirrored["fetched"] and _mirror_matches_title(mirrored["content"], title):
            mirrored["fallback_reason"] = result["fallback_reason"]
            mirrored["mirror_of"] = url
            return mirrored
        result["fallback_url"] = mirror

    browser_result = _browser_fallback(url, title, result["fallback_reason"])
    if browser_result:
        return browser_result

    return result


def _mirror_matches_title(content: str, title: str) -> bool:
    """镜像内容是否与标题相关（防止选到百科/导航这类无关页面）"""
    if not content or not title:
        return False

    # 取标题里的实词（去掉标点和标签）
    words = re.split(r"[\s#【】\[\]<>《》“”\"'｜|,，。、:：;；!！?？()（）\-—_]+", title)
    words = [w for w in words if len(w) >= 2]
    if not words:
        return True

    head = content[:3000]
    hit = sum(1 for w in words if w in head)
    # 至少一半的关键词要出现
    return hit >= max(1, len(words) // 2)


def _blocked_result(
    url: str, title: str, status: int, meta: Dict[str, str]
) -> Dict[str, Any]:
    """被风控拦截时的结果：先试镜像，再试浏览器兜底"""
    result = _build_search_fallback(url, title)
    if status == 403:
        result["fallback_reason"] = "原站封禁了程序化访问（403）"
    elif status in (301, 302, 307, 308):
        result["fallback_reason"] = "原站发生重定向，无法直接抓取"
    elif status >= 400:
        result["fallback_reason"] = f"原站返回 {status}"
    else:
        result["fallback_reason"] = "原站返回了验证/拦截页面"

    # 换标题再找镜像（原标题可能带了平台后缀）
    for mirror in find_mirror(title, exclude_url=url):
        mirrored = fetch_article(mirror, title)
        if mirrored["fetched"] and _mirror_matches_title(mirrored["content"], title):
            mirrored["fallback_reason"] = result["fallback_reason"]
            mirrored["mirror_of"] = url
            return mirrored
        result["fallback_url"] = mirror

    # 镜像也不行 —— 用真实浏览器（已登录态）再试一次
    browser_result = _browser_fallback(url, title, result["fallback_reason"])
    if browser_result:
        return browser_result

    return result


def _browser_fallback(url: str, title: str, reason: str) -> Optional[Dict[str, Any]]:
    """
    用真实浏览器（项目已接管的登录态）抓正文。

    知乎/贴吧这类站点会封禁程序化请求，但用户自己浏览器里是能正常看的。
    浏览器不可用时静默返回 None，不影响其它路径。
    """
    try:
        from .article_browser import fetch_with_browser
    except Exception:
        return None

    try:
        content = fetch_with_browser(url, title)
    except Exception:
        return None

    if not content:
        return None

    from .article import summarize as _summarize

    return {
        "fetched": True,
        "title": title,
        "content": content,
        "summary": _summarize(content, 150),
        "source_url": url,
        "fallback_url": "",
        "fallback_reason": "",
        "blocked": False,
        "via_browser": True,
    }


def _js_rendered_result(
    url: str, title: str, page_title: str, content: str
) -> Dict[str, Any]:
    """正文由 JS 渲染时的结果：同样尝试找镜像"""
    result = _build_search_fallback(url, title)
    result["title"] = page_title or title
    result["fallback_reason"] = (
        "原站正文由 JS 动态渲染，直接抓取不到内容"
        if content
        else "原站未返回可提取的正文"
    )

    for mirror in find_mirror(title or page_title, exclude_url=url):
        mirrored = fetch_article(mirror, title)
        if mirrored["fetched"] and _mirror_matches_title(mirrored["content"], title):
            mirrored["fallback_reason"] = result["fallback_reason"]
            mirrored["mirror_of"] = url
            return mirrored
        result["fallback_url"] = mirror

    # 镜像也不行 —— 用真实浏览器（已登录态）再试一次
    browser_result = _browser_fallback(url, title, result["fallback_reason"])
    if browser_result:
        return browser_result

    return result


def _looks_blocked(html_text: str, meta: Dict[str, str]) -> bool:
    """
    判断返回内容是否为风控/验证/错误页
    """
    head = html_text[:3000].lower()

    # JSON 错误响应
    if head.lstrip().startswith("{") and '"error"' in head[:500]:
        return True

    blocked_markers = (
        "安全验证",
        "百度安全验证",
        "请输入验证码",
        "验证码",
        "访问异常",
        "请求存在异常",
        "访问被拒绝",
        "403 forbidden",
        "访问受限",
        "human verification",
        "captcha",
        "enable javascript",
    )
    for marker in blocked_markers:
        if marker in head:
            return True

    # 页面几乎没有正文
    stripped = re.sub(r"<[^>]+>", " ", html_text)
    if len(stripped.strip()) < 200:
        return True

    return False


def summarize(content: str, limit: int = 200) -> str:
    """从正文生成摘要"""
    text = _normalize(content)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # 尽量在句号处断开
    for sep in ("。", "！", "？", ". ", "! ", "? "):
        idx = cut.rfind(sep)
        if idx > limit * 0.5:
            return cut[: idx + len(sep)].strip()
    return cut.strip() + "…"

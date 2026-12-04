# coding=utf-8
"""
自定义数据源模块

为 NewsNow 上游不支持（或公共实例禁用）的平台提供抓取实现：
- kuaishou    快手热榜（快手官网首页内嵌 APOLLO_STATE 数据）
- xiaohongshu 小红书热搜榜（清和API 免费接口）
- wechat-mp   微信公众号 24h 热文榜（今日热榜 tophub.today 页面）

每个抓取函数返回与 DataFetcher.crawl_websites 单平台一致的结果格式：
    {title: {"ranks": [排名], "url": 链接, "mobileUrl": ""}}
抓取失败时抛出异常，由调度器统一记录并计入 failed_ids。
"""

import html as html_lib
import json
import re
from typing import Dict
from urllib.parse import quote

import requests

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

_TIMEOUT = 20


def _make_results(items) -> Dict[str, Dict]:
    """把 (rank, title, url) 列表转换为爬虫结果格式"""
    results: Dict[str, Dict] = {}
    for rank, title, url in items:
        title = str(title).strip()
        if not title:
            continue
        if title in results:
            results[title]["ranks"].append(rank)
        else:
            results[title] = {"ranks": [rank], "url": url, "mobileUrl": ""}
    return results


def fetch_kuaishou() -> Dict[str, Dict]:
    """快手热榜：解析官网首页 window.__APOLLO_STATE__ 中的 visionHotRank"""
    resp = requests.get(
        "https://www.kuaishou.com/?isHome=1", headers=_HEADERS, timeout=_TIMEOUT
    )
    resp.raise_for_status()
    match = re.search(
        r"window\.__APOLLO_STATE__\s*=\s*(\{.+?\});", resp.text, re.DOTALL
    )
    if not match:
        raise ValueError("快手首页未匹配到 APOLLO_STATE 数据")

    state = json.loads(match.group(1))
    client = state["defaultClient"]
    rank_key = 'visionHotRank({"page":"home"})'
    rank_id = client["ROOT_QUERY"][rank_key]["id"]
    items = client[rank_id]["items"]

    parsed = []
    rank = 0
    for item in items:
        detail = client.get(item["id"], {})
        if detail.get("tagType") == "置顶":
            continue
        name = detail.get("name")
        if not name:
            continue
        rank += 1
        url = f"https://www.kuaishou.com/search/video?searchKey={quote(name)}"
        parsed.append((rank, name, url))

    if not parsed:
        raise ValueError("快手热榜解析结果为空")
    return _make_results(parsed)


def fetch_xiaohongshu() -> Dict[str, Dict]:
    """小红书热搜榜：清和API 免费接口"""
    resp = requests.get(
        "https://api.qhsou.com/api/xhs.php", headers=_HEADERS, timeout=_TIMEOUT
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise ValueError(f"小红书接口返回异常: {data.get('message', data)}")

    parsed = []
    for i, item in enumerate(data.get("data", []), 1):
        title = item.get("title")
        if not title:
            continue
        rank = item.get("index", i)
        parsed.append((rank, title, item.get("url", "")))

    if not parsed:
        raise ValueError("小红书热榜解析结果为空")
    return _make_results(parsed)


def fetch_wechat_mp() -> Dict[str, Dict]:
    """微信公众号 24h 热文榜：今日热榜（tophub.today）微信节点页面"""
    resp = requests.get(
        "https://tophub.today/n/WnBe01o371", headers=_HEADERS, timeout=_TIMEOUT
    )
    resp.raise_for_status()
    rows = re.findall(
        r'<td align="center">(\d+)\.</td>\s*'
        r'<td><a href="(https://mp\.weixin\.qq\.com[^"]+)"[^>]*>([^<]+)</a></td>',
        resp.text,
    )

    parsed = []
    for rank, url, title in rows:
        parsed.append(
            (int(rank), html_lib.unescape(title).strip(), html_lib.unescape(url))
        )

    if not parsed:
        raise ValueError("微信公众号热文榜解析结果为空")
    return _make_results(parsed)


# ===============================================================
# 贵州本地媒体源（服务端渲染页面，直接解析文章列表）
# ===============================================================

def _fetch_list(url: str, pattern: str, base: str = "", limit: int = 30) -> Dict[str, Dict]:
    """通用列表页抓取：按正则提取 (链接, 标题)，按链接去重后按出现顺序排名"""
    import time
    from urllib.parse import urljoin

    resp = None
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT)
            resp.raise_for_status()
            break
        except requests.exceptions.SSLError:
            # 个别政府站边缘节点证书密钥过弱，降级校验重试（仅抓取公开新闻列表）
            try:
                import urllib3
                urllib3.disable_warnings()
                resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT, verify=False)
                resp.raise_for_status()
                break
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(2)
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2)
    # 部分站点不声明 charset，requests 默认按 Latin-1 解码会产生乱码
    if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
        resp.encoding = resp.apparent_encoding or "utf-8"
    rows = re.findall(pattern, resp.text)

    parsed = []
    seen = set()
    for href, title in rows:
        title = html_lib.unescape(title).strip()
        link = urljoin(base or url, html_lib.unescape(href))
        # 去掉空白填充的导航/栏目短链接
        if not title or len(title) < 10 or link in seen:
            continue
        seen.add(link)
        parsed.append((len(parsed) + 1, title, link))
        if len(parsed) >= limit:
            break

    if not parsed:
        raise ValueError(f"{url} 列表解析结果为空")
    return _make_results(parsed)


def fetch_gzgov() -> Dict[str, Dict]:
    """贵州省人民政府网：首页要闻/贵州新闻列表"""
    return _fetch_list(
        "https://www.guizhou.gov.cn/",
        r'<a[^>]*href="([^"]*home/[^"]+?t\d{8}_\d+\.html)"[^>]*>([^<]{10,60})</a>',
        base="https://www.guizhou.gov.cn/",
    )


def fetch_gzchinanews() -> Dict[str, Dict]:
    """中新网贵州：首页本地新闻列表"""
    return _fetch_list(
        "https://www.gz.chinanews.com.cn/",
        r'<a[^>]*href="([^"]*doc-[a-z0-9]+\.shtml)"[^>]*>([^<]{10,60})</a>',
    )


def fetch_gzpeople() -> Dict[str, Dict]:
    """人民网贵州频道：首页新闻列表"""
    return _fetch_list(
        "http://gz.people.com.cn/",
        r'<a[^>]*href="(/(?:GB|n2)/[^"]+\.html)"[^>]*>([^<]{10,60})</a>',
        base="http://gz.people.com.cn/",
    )


def fetch_gzxinhua() -> Dict[str, Dict]:
    """新华网贵州频道：首页新闻列表"""
    return _fetch_list(
        "http://gz.xinhuanet.com/",
        r'<a[^>]*href="((?:http://gz\.news\.cn/)?\d{8}/[0-9a-f]{32}/c\.html)"[^>]*>([^<]{10,60})</a>',
        base="http://gz.news.cn/",
    )


def fetch_bili_guizhou() -> Dict[str, Dict]:
    """B站贵州最火视频：搜索接口按播放量排序（无需登录，仅需首页 cookie；偶发风控重试一次）"""
    import time
    data = None
    for attempt in range(2):
        s = requests.Session()
        s.headers.update(_HEADERS)
        try:
            s.get("https://www.bilibili.com/", timeout=10)
        except requests.RequestException:
            pass
        resp = s.get(
            "https://api.bilibili.com/x/web-interface/search/type",
            params={"search_type": "video", "keyword": "贵州", "order": "click"},
            timeout=_TIMEOUT,
        )
        if resp.status_code == 200:
            try:
                data = resp.json()
                if data.get("code") == 0:
                    break
            except ValueError:
                data = None
        time.sleep(2)
    if not data:
        raise ValueError("B站搜索接口多次请求异常")
    if data.get("code") != 0:
        raise ValueError(f"B站搜索接口返回异常: {data.get('message')}")
    items = data.get("data", {}).get("result") or []

    parsed = []
    for i, it in enumerate(items[:30], 1):
        title = re.sub(r"<[^>]+>", "", it.get("title", "")).strip()
        if not title:
            continue
        parsed.append((i, title, f"https://www.bilibili.com/video/{it.get('bvid', '')}"))
    # 搜索引擎会带出无关视频，按贵州关键词校验后重新排名
    kept = [p for p in parsed if is_guizhou_related(p[1])]
    parsed = [(i, t, u) for i, (_r, t, u) in enumerate(kept, 1)]
    if not parsed:
        raise ValueError("B站贵州搜索结果为空")
    return _make_results(parsed)


# 贵州本地媒体平台ID（内容天然为贵州口径，不做关键词过滤）
GUIZHOU_LOCAL_IDS = {"gzgov", "gzchinanews", "gzpeople", "gzxinhua"}

# 贵州相关关键词（用于过滤全国平台热榜，只保留贵州相关热点）
# 含省名、9市州、区县名及贵州专属品牌/景区/现象词；
# 易与其他地区混淆的词（如汇川/钟山/水城/台江/天柱/江口/大方/沿河）带行政区后缀或省略
GUIZHOU_KEYWORDS = [
    "贵州", "贵阳", "遵义", "六盘水", "安顺", "毕节", "铜仁",
    "黔东南", "黔南", "黔西南", "黔",
    "茅台", "仁怀", "赤水", "黄果树", "梵净山", "荔波", "千户苗寨",
    "西江苗寨", "镇远", "凯里", "都匀", "兴义", "盘州", "清镇",
    "贵安", "花溪", "观山湖", "乌当", "南明", "云岩", "青岩",
    "甲秀楼", "黔灵山", "孔学堂", "修文", "息烽", "开阳",
    "中国天眼", "平塘", "村超", "村BA", "榕江县", "黎平", "从江",
    "雷山", "丹寨", "麻江", "黄平", "施秉", "岑巩", "天柱县",
    "锦屏", "剑河", "三穗", "台江县", "瓮安", "福泉", "龙里",
    "惠水", "长顺", "罗甸", "独山", "三都", "习水", "桐梓",
    "湄潭", "凤冈", "余庆", "正安", "道真", "绥阳", "播州",
    "红花岗", "新蒲", "六枝", "平坝", "普定", "镇宁", "关岭",
    "紫云", "西秀", "织金", "纳雍", "威宁", "赫章", "七星关",
    "德江", "玉屏", "松桃", "石阡", "思南", "印江", "碧江",
    "江口县", "大方县", "钟山区", "汇川区", "水城区", "沿河县",
    "遵义会议", "四渡赤水", "娄山关", "海龙屯", "织金洞",
    "百里杜鹃", "乌蒙山", "韭菜坪", "马岭河", "万峰林",
    "肇兴侗寨", "加榜梯田", "镇远古城", "下司古镇",
]


def is_guizhou_related(title: str) -> bool:
    """判断标题是否与贵州相关"""
    return any(kw in title for kw in GUIZHOU_KEYWORDS)


def filter_guizhou(results: Dict[str, Dict]) -> Dict[str, Dict]:
    """过滤单平台结果，只保留贵州相关热点（保留原平台排名）"""
    return {
        title: data
        for title, data in results.items()
        if is_guizhou_related(title)
    }


# 平台ID -> 抓取函数（config.yaml 中配置了这些 id 的平台会走对应实现）
EXTRA_FETCHERS = {
    "xiaohongshu": fetch_xiaohongshu,
    "gzgov": fetch_gzgov,
    "gzchinanews": fetch_gzchinanews,
    "gzpeople": fetch_gzpeople,
    "gzxinhua": fetch_gzxinhua,
}


_PLATFORM_MARKER = (
    r"(?:百度贴吧|贴吧|澎湃号\S*|澎湃新闻|凤凰网|凤凰|哔哩哔哩|B站|"
    r"抖音|快手|知乎|今日头条|头条|小红书|微博|财联社|百度百科|"
    r"微信公众号|华尔街见闻|wallstreetcn|The Paper)"
)
# 平台标记在标题中间（如“贵州大学吧-百度贴吧--明德至善…”）：从标记起整段切掉
_MARKER_CUT = re.compile(r"[-_]{1,3}" + _PLATFORM_MARKER + r".*$")
# 平台标记在标题末尾：直接去掉
_MARKER_TAIL = re.compile(r"[\s\-_·]*" + _PLATFORM_MARKER + r"(?:-[^\s]*)?$")

_WEAK_SUBSTR = ("直播", "个人主页", "主页-", "主页-快手", "短视频App", "拥抱每一种生活", "App】", "主页 |",
                "服务商平台", "甜品店", "的抖音", "的快手", "的小红书")


def _weak_raw(raw: str) -> bool:
    """原始标题含直播间/个人主页/应用推广等弱信号，直接拦截"""
    return any(w in raw for w in _WEAK_SUBSTR)


def _is_shell_url(href: str) -> bool:
    """AI 助手壳页 / 搜索结果页 / 裸跳转链接：点开不是原文，直接丢弃。
    保留带 m= token 的 so.com/link 真实跳转。"""
    if not href:
        return True
    if "ai.so.com/search" in href:
        return True
    if re.search(r"so\.com/link(?:\?|$)", href) and "m=" not in href:
        return True
    if re.search(r"(so\.com/s|baidu\.com/s|cn\.bing\.com/search|bing\.com/search)", href):
        return True
    return False


_SO_REDIRECT_CACHE: Dict[str, str] = {}


def _resolve_so_redirect(url: str) -> str:
    """把 360 中转 so.com/link?m= 解析成最终原文链接；解析失败保留原链接。"""
    if "so.com/link" not in url or "m=" not in url:
        return url
    if url in _SO_REDIRECT_CACHE:
        return _SO_REDIRECT_CACHE[url]
    real = ""
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=8, allow_redirects=False)
        body = resp.text
        m = re.search(r'window\.location\.replace\("([^"]+)"\)', body)
        if not m:
            m = re.search(r'url=([^"\s>]+)', body)
        if m:
            real = requests.utils.unquote(m.group(1))
    except requests.RequestException:
        real = ""
    if real.startswith("http"):
        _SO_REDIRECT_CACHE[url] = real
        return real
    _SO_REDIRECT_CACHE[url] = url
    return url


def _clean_fallback_title(title: str) -> str:
    """去掉兜底搜索结果里的平台名后缀和噪声标签"""
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", title)).strip()
    for _ in range(2):
        t = _MARKER_CUT.sub("", t).strip(" -_·")
    t = _MARKER_TAIL.sub("", t).strip(" -_·")
    t = re.sub(r"[_\-]The Paper$", "", t).strip(" -_·")
    return t


def _is_weak_title(t: str) -> bool:
    """过短或纯地名占位页（如“贵州毕节”）不作为热点上榜"""
    if len(t) < 8:
        return True
    if re.fullmatch(r"贵州[\u4e00-\u9fa5·]{2,10}", t):
        return True
    return False


def normalize_results(results: Dict[str, Dict]) -> Dict[str, Dict]:
    """统一清洗各源标题并过滤弱条目，返回去重后的结果字典"""
    out: Dict[str, Dict] = {}
    for pid, res in results.items():
        cleaned: Dict[str, Dict] = {}
        for raw_title, meta in res.items():
            if _weak_raw(raw_title):
                continue
            t = _clean_fallback_title(raw_title)
            if _is_weak_title(t) or t in cleaned:
                continue
            cleaned[t] = meta
        if cleaned:
            out[pid] = cleaned
    return out


def _parse_h3(html_text: str, limit: int = 20) -> Dict[str, Dict]:
    """通用 SSR 搜索结果解析（h3>a 结构，百度/360 等）"""
    parsed = []
    seen = set()
    for href, raw in re.findall(
        r'<h3[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html_text, re.DOTALL
    ):
        if _weak_raw(raw) or _is_shell_url(href):
            continue
        href = _resolve_so_redirect(href)
        title = _clean_fallback_title(raw)
        if _is_weak_title(title) or title in seen:
            continue
        seen.add(title)
        parsed.append((len(parsed) + 1, title, href))
        if len(parsed) >= limit:
            break
    return _make_results(parsed)


def fetch_baidu_guizhou() -> Dict[str, Dict]:
    """百度资讯搜索贵州（遇到安全验证时返回空，交由兜底源）"""
    s = requests.Session()
    s.headers.update(_HEADERS)
    try:
        s.get("https://www.baidu.com/", timeout=10)
    except requests.RequestException:
        pass
    resp = s.get(
        "https://www.baidu.com/s",
        params={"wd": "贵州", "tn": "news", "rtt": "4", "bsst": "1", "medium": "0"},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    if "百度安全验证" in resp.text:
        return {}
    return _parse_h3(resp.text)


# 原生主动抓取不可用时的兜底：360 搜索 site 限定，取该平台域名下的贵州内容
SITE_FALLBACK_DOMAINS = {
    "baidu": "baijiahao.baidu.com",
    "toutiao": "toutiao.com",
    "thepaper": "thepaper.cn",
    "tieba": "tieba.baidu.com",
    "zhihu": "zhihu.com",
    "douyin": "douyin.com",
    "kuaishou": "kuaishou.com",
    "cls-hot": "cls.cn",
    "weibo": "weibo.com",
    "xiaohongshu": "xiaohongshu.com",
    "bilibili-hot-search": "bilibili.com",
}


FALLBACK_QUERIES = [
    "贵州", "贵阳", "遵义", "毕节", "铜仁", "安顺", "六盘水",
    "凯里", "都匀", "兴义", "黔东南", "黔南", "黔西南",
    "荔波", "榕江", "仁怀", "赤水", "盘州", "威宁", "从江",
]
# 第一轮先用省名 + 主要市州，命中接近目标条数就不再发第二批长尾词，避免密集查询触发验证码
FALLBACK_CORE_QUERIES = FALLBACK_QUERIES[:6]
_FALLBACK_CAP = 15


def fetch_site_guizhou(domain: str) -> Dict[str, Dict]:
    """360/Baidu/Bing 按贵州各市州关键词 site 限定取站内内容；命中足够即提前收口"""
    import time
    merged: Dict[str, Dict] = {}

    def _merge(res: Dict[str, Dict]) -> None:
        for title, meta in res.items():
            merged.setdefault(title, meta)

    def _round(queries):
        for q in queries:
            if len(merged) >= _FALLBACK_CAP:
                return
            try:
                resp = requests.get(
                    "https://www.so.com/s",
                    params={"q": f"{q} site:{domain}"},
                    headers=_HEADERS,
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
                _merge(_parse_h3(resp.text, limit=15))
            except requests.RequestException:
                pass
            time.sleep(0.8)

    _round(FALLBACK_CORE_QUERIES)
    if len(merged) < 10:
        _round(FALLBACK_QUERIES[6:])

    if len(merged) < 10:
        for q in FALLBACK_CORE_QUERIES:
            if len(merged) >= _FALLBACK_CAP:
                break
            try:
                _merge(_fetch_baidu_site(domain, q))
            except requests.RequestException:
                pass
            time.sleep(0.8)

    if not merged:
        for q in FALLBACK_QUERIES:
            try:
                _merge(_fetch_bing_site(domain, q))
            except requests.RequestException:
                pass
            time.sleep(0.8)

    return dict(list(merged.items())[:_FALLBACK_CAP])


def _fetch_baidu_site(domain: str, query: str = "贵州") -> Dict[str, Dict]:
    """百度站内兜底：解析 h3>a；遇安全验证页返回空"""
    resp = requests.get(
        "https://www.baidu.com/s",
        params={"wd": f"{query} site:{domain}"},
        headers=_HEADERS,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    if "百度安全验证" in resp.text:
        return {}
    return _parse_h3(resp.text, limit=15)


def _bing_real_url(href: str) -> str:
    """还原 Bing /ck/a 跳转链接中的真实 URL"""
    if "/ck/a" in href:
        m = re.search(r"[?&]u=a1([^&]+)", href)
        if m:
            import base64
            from urllib.parse import unquote
            s = unquote(m.group(1))
            s += "=" * (-len(s) % 4)
            try:
                return base64.urlsafe_b64decode(s).decode("utf-8", "ignore")
            except Exception:
                return href
    return href


def _fetch_bing_site(domain: str, query: str = "贵州") -> Dict[str, Dict]:
    """Bing 兜底：site 限定可能不严格，按真实 URL 域名过滤确保站内内容"""
    resp = requests.get(
        "https://cn.bing.com/search",
        params={"q": f"{query} site:{domain}", "count": "30"},
        headers=_HEADERS,
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    parsed = []
    seen = set()
    for href, raw in re.findall(
        r'<li class="b_algo".*?<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        resp.text, re.DOTALL,
    ):
        url = _bing_real_url(href)
        if domain not in url:
            continue
        if _weak_raw(raw) or _is_shell_url(url):
            continue
        title = _clean_fallback_title(raw)
        if _is_weak_title(title) or title in seen:
            continue
        seen.add(title)
        parsed.append((len(parsed) + 1, title, url))
        if len(parsed) >= 20:
            break
    return _make_results(parsed)
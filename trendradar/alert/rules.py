# coding=utf-8
"""
贵州舆情预警规则引擎

斜率模型需要多轮历史才有输出；本规则层保证第一轮就能产出
对贵州舆情有意义的预警：
  R1 跨平台扩散：同一标题同时上多个平台榜
  R2 敏感舆情词：事故/灾害/负面事件类关键词
  R3 排名飙升：相对上一轮排名大幅上升
  R4 新上榜即高位：本轮新出现且名次靠前
"""

import sqlite3
from pathlib import Path
from typing import Any, Dict, List

LEVEL_NAME = {2: "medium", 3: "high", 4: "critical"}

# 强敏感词：突发/灾害/违法，单独命中即高级预警
STRONG_WORDS = (
    "事故", "遇难", "身亡", "死亡", "溺亡", "坠湖", "坠河", "坠楼", "坠亡",
    "翻车", "车祸", "火灾", "起火", "爆炸", "坍塌", "塌方", "滑坡",
    "泥石流", "洪水", "倾覆", "沉船", "矿难", "泄露", "泄漏",
    "中毒", "失联", "失踪", "疫情", "暴发",
    "诈骗", "拐卖", "人贩子", "欺凌", "虐待", "性侵",
    "贪污", "腐败", "落马", "被查", "双开", "违纪违法", "违法违纪",
    "停产", "停业", "闭园", "关停", "跑路", "裁员",
)

# 弱敏感词：常见于常规政务表述，需跨平台扩散才升级
WEAK_WORDS = (
    "通报", "举报", "曝光", "投诉", "维权", "整改", "问责", "处罚",
    "解聘", "辞退", "欠薪", "拖欠", "纠纷", "争议", "质疑", "污染",
    "食品安全", "处罚决定",
)

MAX_HITS_PER_CYCLE = 30

# 默认阈值（可被 config.yaml 的 alert.rules 段覆盖）
DEFAULT_MIN_PLATFORM_COUNT = 2
DEFAULT_RANK_JUMP_THRESHOLD = 5

# 政务常规语境词：标题属于例行公开信息时，弱敏感词不计入预警（避免"通报/举报"刷屏）
ROUTINE_WORDS = (
    "公告", "公示", "通知", "抽查", "督查", "督察", "会议", "会见", "拜会",
    "调研", "座谈", "表彰", "评选", "招聘", "方案", "规划", "解读", "访谈",
    "转发", "印发", "部署", "学习", "宣讲", "讲座", "培训",
)


def load_previous_ranks(db_path: Path, crawl_time: str) -> Dict[str, Dict[str, int]]:
    """
    从 rank_history 取每个条目在上一轮的排名。

    crawl_time 为空时，自动以库里最新一轮为基准，取其前一快照（供独立扫描任务用）。
    """
    prev: Dict[str, Dict[str, int]] = {}
    if not Path(db_path).exists():
        return prev
    if crawl_time:
        sql = """
            SELECT n.platform_id, n.title, r.rank
            FROM news_items n JOIN rank_history r ON r.news_item_id = n.id
            WHERE r.crawl_time = (
                SELECT MAX(r2.crawl_time) FROM rank_history r2
                WHERE r2.news_item_id = n.id AND r2.crawl_time < ?
            )
        """
        params = (crawl_time,)
    else:
        sql = """
            SELECT n.platform_id, n.title, r.rank
            FROM news_items n JOIN rank_history r ON r.news_item_id = n.id
            WHERE r.crawl_time = (
                SELECT MAX(r2.crawl_time) FROM rank_history r2
                WHERE r2.news_item_id = n.id
                  AND r2.crawl_time < (SELECT MAX(crawl_time) FROM rank_history)
            )
        """
        params = ()
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        rows = con.execute(sql, params).fetchall()
        con.close()
    except sqlite3.Error:
        return prev
    for pid, title, rank in rows:
        prev.setdefault(pid, {})[title] = rank
    return prev


def evaluate(
    current: Dict[str, List[Dict[str, Any]]],
    previous: Dict[str, Dict[str, int]],
    options: Dict[str, Any] = None,
) -> List[Dict[str, Any]]:
    """
    对本轮热榜做规则评估，返回预警命中列表（按级别降序）

    Args:
        current: 本轮各平台热榜 {platform_id: [{title, rank, platform_name, ...}]}
        previous: 上一轮各平台排名 {platform_id: {title: rank}}
        options: 阈值覆盖 {"min_platform_count", "rank_jump_threshold", "max_hits_per_cycle"}
    """
    options = options or {}
    min_platform_count = options.get("min_platform_count", DEFAULT_MIN_PLATFORM_COUNT)
    rank_jump_threshold = options.get("rank_jump_threshold", DEFAULT_RANK_JUMP_THRESHOLD)
    max_hits = options.get("max_hits_per_cycle", MAX_HITS_PER_CYCLE)

    topics: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for pid, items in current.items():
        for item in items:
            title = (item.get("title") or "").strip()
            if not title:
                continue
            topics.setdefault(title, {})[pid] = item

    hits: List[Dict[str, Any]] = []
    for title, plats in topics.items():
        reasons: List[str] = []
        level = 0
        cross = len(plats)
        names = "、".join(p.get("platform_name", pid) for pid, p in list(plats.items())[:4])

        # R1 跨平台扩散（例行政务信息（会见/公告等）两平台上榜属正常，不计预警）
        is_routine = any(w in title for w in ROUTINE_WORDS)
        if cross >= 4:
            level = max(level, 4)
            reasons.append(f"已在 {cross} 个平台同时上榜（{names}）")
        elif cross >= 3:
            level = max(level, 3)
            reasons.append(f"已在 {cross} 个平台同时上榜（{names}）")
        elif cross >= min_platform_count and not is_routine:
            level = max(level, 2)
            reasons.append(f"已在 {cross} 个平台上榜（{names}）")

        # R2 敏感舆情词（强词直接高级，弱词需跨平台才升级）
        strong = [w for w in STRONG_WORDS if w in title]
        weak = [w for w in WEAK_WORDS if w in title]
        routine = [w for w in ROUTINE_WORDS if w in title]
        # 例行公开信息（公告/抽查通报/会见等）不因弱敏感词报警
        if weak and not strong and routine:
            weak = []
        if strong:
            level = max(level, 3)
            reasons.append(f"命中突发敏感词「{'、'.join(strong[:3])}」")
            if cross >= 2:
                level = 4
                reasons.append("突发敏感事件多平台扩散")
        elif weak:
            level = max(level, 2)
            reasons.append(f"命中敏感词「{'、'.join(weak[:3])}」")
            if cross >= 2:
                level = max(level, 3)
                reasons.append("敏感话题跨平台出现")

        # R3 排名飙升 / R4 新上榜即高位
        best_jump = 0
        jump_desc = ""
        new_top = 0
        new_desc = ""
        for pid, item in plats.items():
            rank = item.get("rank", 999)
            pname = item.get("platform_name", pid)
            pr = (previous.get(pid) or {}).get(title)
            if pr is not None:
                jump = pr - rank
                if jump > best_jump:
                    best_jump = jump
                    jump_desc = f"{pname}排名上升 {jump} 位（{pr}→{rank}）"
            elif rank <= 8:
                if rank < new_top or new_top == 0:
                    new_top = rank
                    new_desc = f"新上榜即居{pname}第 {rank} 位"
        # 例行公开信息的排名位移多由新增条目整体下移造成，不计入预警
        jump_noise = is_routine and not strong and not weak
        # 阈值可配：达到 rank_jump_threshold 记中危，达到其两倍记高危
        if best_jump >= rank_jump_threshold * 2 and not jump_noise:
            level = max(level, 3)
            reasons.append(jump_desc)
        elif best_jump >= rank_jump_threshold and not jump_noise:
            level = max(level, 2)
            reasons.append(jump_desc)
        if new_top and cross >= 2:
            # 单平台榜单轮换快，"新上榜"噪声大；只有多平台同时新上榜才具备预警价值
            level = max(level, 3 if new_top <= 3 else 2)
            reasons.append(new_desc)

        if level >= 2:
            hits.append({
                "title": title,
                "level": level,
                "level_name": LEVEL_NAME[level],
                "reasons": reasons,
                "platforms": plats,
                "cross": cross,
            })

    hits.sort(key=lambda h: (-h["level"], -h["cross"]))
    return hits[:max_hits]


def recommended_action(level_name: str) -> str:
    return {
        "critical": "建议立即关注并核实信源，准备回应/跟进内容，事件已多平台扩散",
        "high": "建议尽快关注核实，评估舆情走向并准备跟进",
        "medium": "建议持续关注，观察是否进一步扩散",
    }.get(level_name, "保持观察")

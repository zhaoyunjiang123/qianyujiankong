# -*- coding: utf-8 -*-
"""离线验证规则引擎：直接用今日库里最新一轮数据算预警"""
import sqlite3, sys
from pathlib import Path
sys.path.insert(0, ".")
from trendradar.alert import rules

db = Path("output/news/2026-12-01.db")
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

# 每个平台最近一轮 crawl_time 的条目
rows = con.execute("""
    SELECT n.platform_id, n.title, n.rank, n.url
    FROM news_items n
    JOIN (SELECT platform_id, MAX(last_crawl_time) AS t FROM news_items GROUP BY platform_id) m
      ON n.platform_id = m.platform_id AND n.last_crawl_time = m.t
""").fetchall()
names = {"baidu":"百度热搜","bilibili-hot-search":"bilibili 热搜","cls-hot":"财联社热门",
         "douyin":"抖音","gzchinanews":"中新网贵州","gzgov":"贵州省政府网","gzpeople":"人民网贵州",
         "gzxinhua":"新华网贵州","kuaishou":"快手","thepaper":"澎湃新闻","tieba":"贴吧",
         "toutiao":"今日头条","weibo":"微博","xiaohongshu":"小红书","zhihu":"知乎"}
cur = {}
for r in rows:
    cur.setdefault(r["platform_id"], []).append({
        "title": r["title"], "rank": r["rank"], "url": r["url"],
        "platform_name": names.get(r["platform_id"], r["platform_id"]), "mention_count": 1,
    })
print("platforms:", len(cur), "items:", sum(len(v) for v in cur.values()))

prev = rules.load_previous_ranks(db, "")
print("prev platforms:", len(prev), "prev items:", sum(len(v) for v in prev.values()))

hits = rules.evaluate(cur, prev)
print("HITS:", len(hits))
for h in hits[:12]:
    print(" ", h["level_name"], "|", h["title"][:32], "|", "；".join(h["reasons"])[:80])
con.close()

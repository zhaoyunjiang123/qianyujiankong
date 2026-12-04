# coding=utf-8
"""
预警持久化存储

独立 SQLite 库 output/alerts.db，跨天保留预警历史，
重启后仍可恢复监控话题与统计。
"""

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parents[2] / "output" / "alerts.db"

LEVEL_PRIORITY = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH), timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("""
        CREATE TABLE IF NOT EXISTS alert_records (
            alert_id TEXT PRIMARY KEY,
            topic_id TEXT NOT NULL,
            title TEXT NOT NULL,
            level TEXT NOT NULL,
            reason TEXT DEFAULT '',
            action TEXT DEFAULT '',
            confidence REAL DEFAULT 0,
            heat REAL DEFAULT 0,
            platforms_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_alert_time ON alert_records(created_at)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_alert_topic ON alert_records(topic_id)")
    return con


def save_alert(alert_dict: Dict[str, Any]) -> None:
    """保存一条预警（TrendAlert.to_dict() 结构）"""
    topic = alert_dict.get("topic") or {}
    with _conn() as con:
        con.execute("""
            INSERT OR REPLACE INTO alert_records
            (alert_id, topic_id, title, level, reason, action, confidence, heat,
             platforms_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            alert_dict.get("alert_id"),
            topic.get("topic_id"),
            topic.get("topic_title"),
            alert_dict.get("alert_level"),
            alert_dict.get("alert_reason", ""),
            alert_dict.get("recommended_action", ""),
            alert_dict.get("confidence_score", 0),
            topic.get("overall_heat_score", 0),
            json.dumps(topic.get("platforms") or {}, ensure_ascii=False),
            alert_dict.get("created_at") or datetime.now().isoformat(),
        ))


def cooldown_ok(topic_id: str, level: str, minutes: int = 60) -> bool:
    """冷却期内同话题不重复预警；级别升高时允许再次预警"""
    with _conn() as con:
        row = con.execute("""
            SELECT level, created_at FROM alert_records
            WHERE topic_id = ? ORDER BY created_at DESC LIMIT 1
        """, (topic_id,)).fetchone()
    if not row:
        return True
    try:
        last = datetime.fromisoformat(row["created_at"])
    except ValueError:
        return True
    if datetime.now() - last < timedelta(minutes=minutes):
        return LEVEL_PRIORITY.get(level, 0) > LEVEL_PRIORITY.get(row["level"], 0)
    return True


def history(hours: int = 24, min_level: str = "low") -> List[Dict[str, Any]]:
    cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()
    min_pri = LEVEL_PRIORITY.get(min_level, 1)
    with _conn() as con:
        rows = con.execute("""
            SELECT * FROM alert_records WHERE created_at >= ?
            ORDER BY created_at DESC
        """, (cutoff,)).fetchall()
    out = []
    for r in rows:
        if LEVEL_PRIORITY.get(r["level"], 0) < min_pri:
            continue
        out.append({
            "alert_id": r["alert_id"],
            "topic_id": r["topic_id"],
            "topic_title": r["title"],
            "alert_level": r["level"],
            "alert_reason": r["reason"],
            "recommended_action": r["action"],
            "alert_time": r["created_at"],
            "heat_score": r["heat"],
        })
    return out


def latest_per_topic(hours: int = 24) -> Dict[str, Dict[str, Any]]:
    """每个话题最近一条预警，用于恢复监控列表与补充原因"""
    cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()
    with _conn() as con:
        rows = con.execute("""
            SELECT * FROM alert_records WHERE created_at >= ?
            ORDER BY created_at DESC
        """, (cutoff,)).fetchall()
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        if r["topic_id"] in out:
            continue
        out[r["topic_id"]] = {
            "topic_id": r["topic_id"],
            "topic_title": r["title"],
            "alert_level": r["level"],
            "alert_reason": r["reason"],
            "recommended_action": r["action"],
            "confidence_score": r["confidence"],
            "overall_heat_score": r["heat"],
            "platforms": json.loads(r["platforms_json"] or "{}"),
            "last_updated_at": r["created_at"],
        }
    return out


def statistics(hours: int = 24) -> Dict[str, Any]:
    rows = history(hours, "low")
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for r in rows:
        if r["alert_level"] in counts:
            counts[r["alert_level"]] += 1
    return {
        "total_alerts": len(rows),
        "unique_topics": len({r["topic_id"] for r in rows}),
        "level_distribution": counts,
        "time_range_hours": hours,
    }


def hourly_trend(hours: int = 24) -> List[Dict[str, Any]]:
    """最近 N 小时每小时的预警数量（真实数据，供趋势图）"""
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    buckets = [(now - timedelta(hours=hours - 1 - i)) for i in range(hours)]
    counts = {b.strftime("%Y-%m-%d %H"): 0 for b in buckets}
    cutoff = buckets[0].isoformat()
    with _conn() as con:
        rows = con.execute("""
            SELECT created_at FROM alert_records WHERE created_at >= ?
        """, (cutoff,)).fetchall()
    for r in rows:
        try:
            ts = datetime.fromisoformat(r["created_at"])
        except ValueError:
            continue
        key = ts.strftime("%Y-%m-%d %H")
        if key in counts:
            counts[key] += 1
    return [
        {"hour": b.strftime("%H:00"), "count": counts[b.strftime("%Y-%m-%d %H")]}
        for b in buckets
    ]

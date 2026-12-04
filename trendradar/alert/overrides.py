# coding=utf-8
"""
预警规则阈值覆盖文件

为什么不直接改 config.yaml：
  配置文件里有大段注释与说明，程序化重写（yaml.safe_dump）会把注释
  全部清掉，属于不可逆的信息损失。

做法：把运行时修改的阈值单独存到 config/alert_overrides.json，
load_config() 读取时覆盖到 alert.rules 上。配置文件保持原样。
"""

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)

ALLOWED_KEYS = (
    "min_platform_count",
    "rank_jump_threshold",
    "cooldown_minutes",
    "max_hits_per_cycle",
)


def overrides_path() -> Path:
    """覆盖文件路径（与 config.yaml 同目录）"""
    config_path = Path(os.environ.get("CONFIG_PATH", "config/config.yaml"))
    return config_path.parent / "alert_overrides.json"


def load_overrides() -> Dict[str, Any]:
    """读取阈值覆盖；文件不存在或损坏时返回空字典"""
    path = overrides_path()
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if k in ALLOWED_KEYS}
    except Exception as e:
        logger.warning(f"读取预警阈值覆盖失败，忽略：{e}")
        return {}


def save_overrides(updates: Dict[str, Any]) -> None:
    """合并写入阈值覆盖（只保留允许的键）"""
    merged = load_overrides()
    for k, v in updates.items():
        if k in ALLOWED_KEYS:
            merged[k] = v

    path = overrides_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def clear_overrides() -> None:
    """清除覆盖，恢复 config.yaml 原始阈值"""
    path = overrides_path()
    if path.exists():
        path.unlink()

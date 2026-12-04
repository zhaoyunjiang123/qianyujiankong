# coding=utf-8
"""
热点爆发预警模块

提供热点爆发预警功能，包括：
- 热度增长速度监测（斜率检测）
- 跨平台热度聚合分析
- 社交媒体传播模型
- 预警触发和通知
"""

from .detector import HotspotDetector, TrendAlert
from .models import (
    TopicTrend, PlatformTrend, AlertConfig, AlertLevel,
    TrendStatus, HeatSlopeMetrics
)
from .viral_model import ViralMetrics
from .analyzer import TrendAnalyzer

__all__ = [
    "HotspotDetector",
    "TrendAlert",
    "TopicTrend",
    "PlatformTrend",
    "AlertConfig",
    "AlertLevel",
    "TrendStatus",
    "HeatSlopeMetrics",
    "ViralMetrics",
    "TrendAnalyzer",
]

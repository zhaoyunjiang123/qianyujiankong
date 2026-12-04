# coding=utf-8
"""
热点预警数据模型

定义预警系统所需的数据结构和模型
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Any
from enum import Enum


class AlertLevel(Enum):
    """预警级别"""
    LOW = "low"           # 低 - 值得关注
    MEDIUM = "medium"     # 中 - 可能爆发
    HIGH = "high"         # 高 - 即将爆发
    CRITICAL = "critical" # 紧急 - 已经爆发


class TrendStatus(Enum):
    """趋势状态"""
    STABLE = "stable"         # 稳定
    RISING = "rising"         # 上升
    RAPIDLY_RISING = "rapidly_rising"  # 快速上升
    PEAKING = "peaking"       # 达到峰值
    DECLINING = "declining"   # 下降


@dataclass
class PlatformTrend:
    """单个平台的热度趋势数据"""
    platform_id: str                          # 平台ID
    platform_name: str                        # 平台名称
    current_rank: int                         # 当前排名
    previous_rank: Optional[int] = None       # 上次排名
    rank_change: int = 0                      # 排名变化（正数表示上升）
    heat_score: float = 0.0                   # 热度分数 (0-100)
    heat_change_rate: float = 0.0             # 热度变化率
    mention_count: int = 0                    # 提及次数
    timestamp: datetime = field(default_factory=datetime.now)
    
    def calculate_rank_change(self) -> int:
        """计算排名变化"""
        if self.previous_rank is None:
            return 0
        # 排名数字越小越好，所以用 previous - current
        return self.previous_rank - self.current_rank


@dataclass
class TopicTrend:
    """话题/热点的趋势数据"""
    topic_id: str                             # 话题唯一ID
    topic_title: str                          # 话题标题
    keywords: List[str] = field(default_factory=list)  # 关键词
    
    # 跨平台数据
    platform_trends: Dict[str, PlatformTrend] = field(default_factory=dict)
    
    # 综合指标
    overall_heat_score: float = 0.0           # 综合热度分数
    heat_growth_rate: float = 0.0             # 热度增长率
    heat_acceleration: float = 0.0            # 热度加速度（二阶导数）
    cross_platform_count: int = 0             # 覆盖平台数
    
    # 时间序列数据（用于趋势分析）
    heat_history: List[Dict[str, Any]] = field(default_factory=list)
    
    # 状态
    status: TrendStatus = TrendStatus.STABLE
    alert_level: AlertLevel = AlertLevel.LOW
    
    # 元数据
    first_detected_at: datetime = field(default_factory=datetime.now)
    last_updated_at: datetime = field(default_factory=datetime.now)
    
    def calculate_overall_score(self) -> float:
        """计算综合热度分数"""
        if not self.platform_trends:
            return 0.0
        
        # 基于多平台数据计算综合分数
        total_score = sum(pt.heat_score for pt in self.platform_trends.values())
        platform_bonus = min(self.cross_platform_count * 5, 20)  # 跨平台加成
        
        self.overall_heat_score = min((total_score / len(self.platform_trends)) + platform_bonus, 100)
        return self.overall_heat_score
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "topic_id": self.topic_id,
            "topic_title": self.topic_title,
            "keywords": self.keywords,
            "overall_heat_score": round(self.overall_heat_score, 2),
            "heat_growth_rate": round(self.heat_growth_rate, 4),
            "heat_acceleration": round(self.heat_acceleration, 4),
            "cross_platform_count": self.cross_platform_count,
            "status": self.status.value,
            "alert_level": self.alert_level.value,
            "platforms": {
                pid: {
                    "name": pt.platform_name,
                    "rank": pt.current_rank,
                    "rank_change": pt.rank_change,
                    "heat_score": round(pt.heat_score, 2),
                }
                for pid, pt in self.platform_trends.items()
            },
            "first_detected_at": self.first_detected_at.isoformat(),
            "last_updated_at": self.last_updated_at.isoformat(),
        }


@dataclass
class AlertConfig:
    """预警配置"""
    # 斜率检测阈值
    slope_threshold_low: float = 0.3          # 低预警斜率阈值
    slope_threshold_medium: float = 0.6       # 中预警斜率阈值
    slope_threshold_high: float = 1.0         # 高预警斜率阈值
    
    # 跨平台阈值
    min_platform_count: int = 2               # 最少平台数才触发预警
    cross_platform_bonus: float = 1.2         # 跨平台热度加成系数
    
    # 传播模型参数
    viral_coefficient_threshold: float = 1.5  # 病毒传播系数阈值
    acceleration_threshold: float = 0.2       # 加速度阈值
    
    # 时间窗口配置
    analysis_window_minutes: int = 30         # 分析时间窗口（分钟）
    prediction_hours: int = 3                 # 预测未来几小时
    
    # 冷却时间（避免重复预警）
    alert_cooldown_minutes: int = 60          # 同一话题预警冷却时间
    
    # 权重配置
    rank_weight: float = 0.4                  # 排名权重
    growth_weight: float = 0.35               # 增长速度权重
    cross_platform_weight: float = 0.25       # 跨平台权重


@dataclass
class TrendAlert:
    """趋势预警记录"""
    alert_id: str
    topic_trend: TopicTrend
    alert_level: AlertLevel
    alert_reason: str                         # 预警原因
    predicted_peak_time: Optional[datetime] = None  # 预测峰值时间
    confidence_score: float = 0.0             # 置信度 (0-1)
    recommended_action: str = ""              # 建议行动
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "alert_id": self.alert_id,
            "alert_level": self.alert_level.value,
            "alert_reason": self.alert_reason,
            "confidence_score": round(self.confidence_score, 2),
            "predicted_peak_time": self.predicted_peak_time.isoformat() if self.predicted_peak_time else None,
            "recommended_action": self.recommended_action,
            "topic": self.topic_trend.to_dict(),
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class HeatSlopeMetrics:
    """热度斜率指标"""
    topic_id: str
    current_slope: float                      # 当前斜率（一阶导数）
    acceleration: float                       # 加速度（二阶导数）
    avg_slope_5min: float                     # 5分钟平均斜率
    avg_slope_15min: float                    # 15分钟平均斜率
    avg_slope_30min: float                    # 30分钟平均斜率
    trend_direction: str                      # 趋势方向
    volatility: float                         # 波动率
    
    def is_rapidly_rising(self, threshold: float = 0.5) -> bool:
        """判断是否快速上升"""
        return self.current_slope > threshold and self.acceleration > 0
    
    def is_peak_approaching(self) -> bool:
        """判断是否接近峰值（斜率仍正但加速度为负）"""
        return self.current_slope > 0 and self.acceleration < -0.1

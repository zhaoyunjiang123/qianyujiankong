# coding=utf-8
"""
趋势分析器

实现热度增长速度监测（斜率检测）和跨平台热度聚合分析
"""

import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from collections import deque
import numpy as np

from .models import (
    TopicTrend, PlatformTrend, HeatSlopeMetrics,
    TrendStatus, AlertLevel, AlertConfig
)


class TrendAnalyzer:
    """趋势分析器"""
    
    def __init__(self, config: AlertConfig = None):
        """
        初始化趋势分析器
        
        Args:
            config: 预警配置
        """
        self.config = config or AlertConfig()
        # 存储历史数据用于斜率计算 {topic_id: [(timestamp, heat_score), ...]}
        self._heat_history: Dict[str, deque] = {}
        self._max_history_size = 100  # 最多保存100个历史点
    
    def update_heat_history(self, topic_id: str, timestamp: datetime, heat_score: float):
        """更新热度历史数据"""
        if topic_id not in self._heat_history:
            self._heat_history[topic_id] = deque(maxlen=self._max_history_size)
        
        self._heat_history[topic_id].append((timestamp, heat_score))
    
    def calculate_slope_metrics(self, topic_id: str) -> Optional[HeatSlopeMetrics]:
        """
        计算热度斜率指标（核心算法）
        
        使用最小二乘法拟合趋势线，计算斜率和加速度
        
        Args:
            topic_id: 话题ID
            
        Returns:
            HeatSlopeMetrics 斜率指标，数据不足返回 None
        """
        history = self._heat_history.get(topic_id, [])
        if len(history) < 3:
            return None
        
        # 转换数据为数组
        times = []
        scores = []
        base_time = history[0][0]
        
        for ts, score in history:
            # 将时间转换为分钟数（相对于基准时间）
            minutes = (ts - base_time).total_seconds() / 60
            times.append(minutes)
            scores.append(score)
        
        times = np.array(times)
        scores = np.array(scores)
        
        # 计算一阶导数（斜率）- 使用线性回归
        if len(times) >= 2:
            slope = self._calculate_linear_slope(times, scores)
        else:
            slope = 0.0
        
        # 计算二阶导数（加速度）- 使用斜率的变化率
        acceleration = self._calculate_acceleration(times, scores)
        
        # 计算不同时间窗口的平均斜率
        avg_slope_5min = self._calculate_window_slope(history, 5)
        avg_slope_15min = self._calculate_window_slope(history, 15)
        avg_slope_30min = self._calculate_window_slope(history, 30)
        
        # 计算波动率（标准差）
        volatility = np.std(scores) if len(scores) > 1 else 0.0
        
        # 判断趋势方向
        trend_direction = self._determine_trend_direction(slope, acceleration)
        
        return HeatSlopeMetrics(
            topic_id=topic_id,
            current_slope=slope,
            acceleration=acceleration,
            avg_slope_5min=avg_slope_5min,
            avg_slope_15min=avg_slope_15min,
            avg_slope_30min=avg_slope_30min,
            trend_direction=trend_direction,
            volatility=volatility
        )
    
    def _calculate_linear_slope(self, x: np.ndarray, y: np.ndarray) -> float:
        """
        使用最小二乘法计算线性斜率
        
        公式: slope = Σ[(xi - x_mean)(yi - y_mean)] / Σ[(xi - x_mean)²]
        """
        if len(x) < 2:
            return 0.0
        
        x_mean = np.mean(x)
        y_mean = np.mean(y)
        
        numerator = np.sum((x - x_mean) * (y - y_mean))
        denominator = np.sum((x - x_mean) ** 2)
        
        if denominator == 0:
            return 0.0
        
        return numerator / denominator
    
    def _calculate_acceleration(self, x: np.ndarray, y: np.ndarray) -> float:
        """
        计算加速度（二阶导数）
        
        通过拟合二次曲线 y = ax² + bx + c，加速度为 2a
        """
        if len(x) < 3:
            return 0.0
        
        try:
            # 使用二次多项式拟合
            coeffs = np.polyfit(x, y, 2)
            # 二次项系数是加速度的一半
            acceleration = 2 * coeffs[0]
            return acceleration
        except np.linalg.LinAlgError:
            return 0.0
    
    def _calculate_window_slope(self, history: deque, window_minutes: int) -> float:
        """计算指定时间窗口内的平均斜率"""
        if not history:
            return 0.0
        
        now = history[-1][0]
        cutoff = now - timedelta(minutes=window_minutes)
        
        window_data = [(ts, score) for ts, score in history if ts >= cutoff]
        
        if len(window_data) < 2:
            return 0.0
        
        times = []
        scores = []
        base_time = window_data[0][0]
        
        for ts, score in window_data:
            minutes = (ts - base_time).total_seconds() / 60
            times.append(minutes)
            scores.append(score)
        
        return self._calculate_linear_slope(np.array(times), np.array(scores))
    
    def _determine_trend_direction(self, slope: float, acceleration: float) -> str:
        """根据斜率和加速度判断趋势方向"""
        if slope > 0.5 and acceleration > 0:
            return "rapidly_rising"
        elif slope > 0.3:
            return "rising"
        elif slope > 0 and acceleration < -0.05:
            return "peaking"
        elif slope < -0.1:
            return "declining"
        else:
            return "stable"
    
    def analyze_cross_platform(
        self,
        topic_title: str,
        platform_data: Dict[str, Dict[str, Any]]
    ) -> TopicTrend:
        """
        跨平台热度聚合分析
        
        Args:
            topic_title: 话题标题
            platform_data: 各平台数据 {platform_id: {rank, heat_score, ...}}
            
        Returns:
            TopicTrend 聚合后的趋势数据
        """
        topic_id = self._generate_topic_id(topic_title)
        now = datetime.now()
        
        topic_trend = TopicTrend(
            topic_id=topic_id,
            topic_title=topic_title,
            keywords=self._extract_keywords(topic_title),
            last_updated_at=now
        )
        
        total_heat = 0.0
        platform_count = 0
        
        for platform_id, data in platform_data.items():
            rank = data.get("rank", 999)
            previous_rank = data.get("previous_rank")
            mention_count = data.get("mention_count", 1)
            
            # 计算平台热度分数（排名越靠前分数越高）
            heat_score = self._calculate_platform_heat_score(
                rank, mention_count, previous_rank
            )
            
            platform_trend = PlatformTrend(
                platform_id=platform_id,
                platform_name=data.get("platform_name", platform_id),
                current_rank=rank,
                previous_rank=previous_rank,
                heat_score=heat_score,
                mention_count=mention_count,
                timestamp=now
            )
            platform_trend.rank_change = platform_trend.calculate_rank_change()
            
            topic_trend.platform_trends[platform_id] = platform_trend
            total_heat += heat_score
            platform_count += 1
        
        # 计算跨平台指标
        topic_trend.cross_platform_count = platform_count
        topic_trend.overall_heat_score = total_heat / platform_count if platform_count > 0 else 0
        
        # 跨平台加成
        if platform_count >= self.config.min_platform_count:
            bonus = (platform_count - 1) * self.config.cross_platform_bonus
            topic_trend.overall_heat_score = min(topic_trend.overall_heat_score * bonus, 100)
        
        # 更新历史数据
        self.update_heat_history(topic_id, now, topic_trend.overall_heat_score)
        
        # 计算斜率指标
        slope_metrics = self.calculate_slope_metrics(topic_id)
        if slope_metrics:
            topic_trend.heat_growth_rate = slope_metrics.current_slope
            topic_trend.heat_acceleration = slope_metrics.acceleration
            topic_trend.status = TrendStatus(slope_metrics.trend_direction)
        
        return topic_trend
    
    def _calculate_platform_heat_score(
        self,
        rank: int,
        mention_count: int,
        previous_rank: Optional[int] = None
    ) -> float:
        """
        计算单个平台的热度分数
        
        算法:
        - 基础分数: (11 - min(rank, 10)) * 10，排名越靠前分数越高
        - 频次加成: mention_count * 2
        - 上升加成: 如果排名上升，额外加分
        """
        # 基础分数 (0-100)
        base_score = max(0, (11 - min(rank, 10))) * 10
        
        # 频次加成
        frequency_bonus = min(mention_count * 2, 20)
        
        # 排名上升加成
        rank_bonus = 0
        if previous_rank and previous_rank > rank:
            rank_improvement = previous_rank - rank
            rank_bonus = min(rank_improvement * 5, 30)
        
        total_score = base_score + frequency_bonus + rank_bonus
        return min(total_score, 100)
    
    def _generate_topic_id(self, title: str) -> str:
        """生成话题ID"""
        import hashlib
        return hashlib.md5(title.encode("utf-8")).hexdigest()[:16]
    
    def _extract_keywords(self, title: str) -> List[str]:
        """从标题提取关键词（简单实现，可接入NLP）"""
        # 这里可以接入jieba分词或AI提取
        # 简单实现：按空格和标点分割
        import re
        words = re.findall(r'\b[\u4e00-\u9fa5a-zA-Z0-9]{2,}\b', title)
        return words[:5]  # 最多返回5个关键词
    
    def predict_peak_time(
        self,
        topic_trend: TopicTrend,
        slope_metrics: HeatSlopeMetrics
    ) -> Optional[datetime]:
        """
        预测热点达到峰值的时间
        
        基于当前斜率和加速度，使用物理运动学公式预测
        假设热度变化符合抛物线模型
        
        Args:
            topic_trend: 话题趋势数据
            slope_metrics: 斜率指标
            
        Returns:
            预测的峰值时间，无法预测返回 None
        """
        if slope_metrics.acceleration >= 0:
            # 加速度为正或零，还在加速上升，无法预测峰值
            return None
        
        if slope_metrics.current_slope <= 0:
            # 已经在下降
            return None
        
        # 使用公式: v = v0 + at，当 v = 0 时达到峰值
        # t = -v0 / a
        time_to_peak = -slope_metrics.current_slope / slope_metrics.acceleration
        
        # 转换为小时
        hours_to_peak = time_to_peak
        
        if hours_to_peak > self.config.prediction_hours:
            # 预测时间太远，不可靠
            return None
        
        predicted_time = datetime.now() + timedelta(hours=hours_to_peak)
        return predicted_time
    
    def calculate_confidence_score(
        self,
        topic_trend: TopicTrend,
        slope_metrics: HeatSlopeMetrics
    ) -> float:
        """
        计算预警置信度
        
        基于以下因素:
        - 数据点数量（历史数据越多越可靠）
        - 斜率一致性（不同时间窗口斜率是否一致）
        - 跨平台覆盖度
        - 波动率（波动越小越可靠）
        """
        history = self._heat_history.get(topic_trend.topic_id, [])
        
        # 数据量因子 (0-0.3)
        data_count_factor = min(len(history) / 20, 1.0) * 0.3
        
        # 斜率一致性因子 (0-0.3)
        slopes = [
            slope_metrics.avg_slope_5min,
            slope_metrics.avg_slope_15min,
            slope_metrics.avg_slope_30min
        ]
        if all(s > 0 for s in slopes):
            consistency = 1.0 - (max(slopes) - min(slopes)) / (max(slopes) + 0.001)
            consistency_factor = consistency * 0.3
        else:
            consistency_factor = 0.0
        
        # 跨平台因子 (0-0.2)
        platform_factor = min(topic_trend.cross_platform_count / 5, 1.0) * 0.2
        
        # 稳定性因子 (0-0.2)
        stability_factor = max(0, 1.0 - slope_metrics.volatility / 50) * 0.2
        
        return data_count_factor + consistency_factor + platform_factor + stability_factor

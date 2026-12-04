# coding=utf-8
"""
热点爆发检测器

整合斜率检测、跨平台分析和传播模型，实现热点爆发预警
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
import threading

from .models import (
    TopicTrend, TrendAlert, AlertConfig, AlertLevel,
    TrendStatus, HeatSlopeMetrics
)
from .analyzer import TrendAnalyzer
from .viral_model import SocialPropagationModel, ViralMetrics


class HotspotDetector:
    """
    热点爆发检测器
    
    核心功能:
    1. 实时监测热点趋势
    2. 基于多维度指标判断爆发风险
    3. 生成预警并触发通知
    """
    
    def __init__(
        self,
        config: AlertConfig = None,
        notification_callback: Callable[[TrendAlert], None] = None
    ):
        """
        初始化检测器
        
        Args:
            config: 预警配置
            notification_callback: 预警通知回调函数
        """
        self.config = config or AlertConfig()
        self.analyzer = TrendAnalyzer(self.config)
        self.viral_model = SocialPropagationModel()
        self.notification_callback = notification_callback
        
        # 预警记录 {topic_id: last_alert_time}
        self._alert_history: Dict[str, datetime] = {}
        
        # 正在监控的话题 {topic_id: TopicTrend}
        self._monitored_topics: Dict[str, TopicTrend] = {}
        
        # 锁
        self._lock = threading.Lock()
    
    def process_hotlist_data(
        self,
        hotlist_data: Dict[str, List[Dict[str, Any]]]
    ) -> List[TrendAlert]:
        """
        处理热榜数据，检测潜在爆发热点
        
        Args:
            hotlist_data: 各平台热榜数据 {platform_id: [{title, rank, url}, ...]}
            
        Returns:
            生成的预警列表
        """
        alerts = []
        
        # 1. 聚合跨平台数据（按话题分组）
        topic_platform_data = self._aggregate_by_topic(hotlist_data)
        
        # 2. 分析每个话题
        for topic_title, platform_data in topic_platform_data.items():
            topic_trend = self.analyzer.analyze_cross_platform(
                topic_title, platform_data
            )
            
            # 3. 计算斜率指标
            slope_metrics = self.analyzer.calculate_slope_metrics(
                topic_trend.topic_id
            )
            
            if slope_metrics is None:
                continue
            
            # 4. 应用传播模型
            viral_metrics = self._calculate_viral_metrics(
                topic_trend, slope_metrics
            )
            
            # 5. 评估预警级别
            alert_level = self._evaluate_alert_level(
                topic_trend, slope_metrics, viral_metrics
            )
            
            # 6. 更新话题状态
            topic_trend.alert_level = alert_level
            self._monitored_topics[topic_trend.topic_id] = topic_trend
            
            # 7. 生成预警（如果需要）
            if alert_level.value in ["medium", "high", "critical"]:
                alert = self._create_alert(
                    topic_trend, slope_metrics, viral_metrics, alert_level
                )
                if alert:
                    alerts.append(alert)
                    
                    # 触发通知
                    if self.notification_callback:
                        self.notification_callback(alert)
        
        return alerts
    
    def _aggregate_by_topic(
        self,
        hotlist_data: Dict[str, List[Dict[str, Any]]]
    ) -> Dict[str, Dict[str, Dict[str, Any]]]:
        """
        按话题聚合跨平台数据
        
        Args:
            hotlist_data: 各平台热榜数据
            
        Returns:
            {topic_title: {platform_id: {rank, url, ...}}}
        """
        topic_data = {}
        
        for platform_id, items in hotlist_data.items():
            for item in items:
                title = item.get("title", "").strip()
                if not title:
                    continue
                
                # 标准化话题标题（去除多余空格，统一格式）
                normalized_title = self._normalize_topic_title(title)
                
                if normalized_title not in topic_data:
                    topic_data[normalized_title] = {}
                
                topic_data[normalized_title][platform_id] = {
                    "platform_name": item.get("platform_name", platform_id),
                    "rank": item.get("rank", 999),
                    "previous_rank": item.get("previous_rank"),
                    "url": item.get("url", ""),
                    "mention_count": item.get("mention_count", 1),
                }
        
        return topic_data
    
    def _normalize_topic_title(self, title: str) -> str:
        """标准化话题标题"""
        # 去除多余空格
        normalized = " ".join(title.split())
        # 可以添加更多标准化规则，如繁简转换、同义词合并等
        return normalized
    
    def _calculate_viral_metrics(
        self,
        topic_trend: TopicTrend,
        slope_metrics: HeatSlopeMetrics
    ) -> ViralMetrics:
        """计算病毒传播指标"""
        # 构建提及历史
        mention_history = []
        for point in topic_trend.heat_history:
            mention_history.append((
                point.get("timestamp", datetime.now()),
                int(point.get("heat_score", 0))
            ))
        
        # 计算病毒系数
        viral_coefficient = self.viral_model.calculate_viral_coefficient(
            mention_history
        )
        
        # 计算传播速度
        propagation_speed = self.viral_model.calculate_propagation_speed(
            {
                pid: {"new_mentions": pt.mention_count}
                for pid, pt in topic_trend.platform_trends.items()
            }
        )
        
        # 计算饱和度
        platform_potential = {
            pid: 10000 for pid in topic_trend.platform_trends.keys()
        }
        current_mentions = sum(pt.mention_count for pt in topic_trend.platform_trends.values())
        saturation_level = self.viral_model.estimate_saturation_level(
            current_mentions, platform_potential
        )
        
        # 预测生命周期阶段
        lifecycle_stage = self.viral_model.predict_lifecycle_stage(
            viral_coefficient,
            saturation_level,
            slope_metrics.acceleration
        )
        
        return ViralMetrics(
            viral_coefficient=viral_coefficient,
            propagation_speed=propagation_speed,
            network_penetration=topic_trend.cross_platform_count / 10,
            saturation_level=saturation_level,
            lifecycle_stage=lifecycle_stage
        )
    
    def _evaluate_alert_level(
        self,
        topic_trend: TopicTrend,
        slope_metrics: HeatSlopeMetrics,
        viral_metrics: ViralMetrics
    ) -> AlertLevel:
        """
        评估预警级别
        
        综合以下因素:
        1. 热度增长速度（斜率）
        2. 跨平台覆盖度
        3. 病毒传播系数
        4. 生命周期阶段
        """
        # 基础分数
        score = 0.0
        
        # 1. 斜率评分 (0-40分)
        if slope_metrics.current_slope >= self.config.slope_threshold_high:
            score += 40
        elif slope_metrics.current_slope >= self.config.slope_threshold_medium:
            score += 30
        elif slope_metrics.current_slope >= self.config.slope_threshold_low:
            score += 15
        
        # 2. 加速度加成 (0-15分)
        if slope_metrics.acceleration > 0.3:
            score += 15
        elif slope_metrics.acceleration > 0.1:
            score += 8
        
        # 3. 跨平台评分 (0-20分)
        if topic_trend.cross_platform_count >= 5:
            score += 20
        elif topic_trend.cross_platform_count >= 3:
            score += 15
        elif topic_trend.cross_platform_count >= 2:
            score += 10
        
        # 4. 病毒系数评分 (0-25分)
        if viral_metrics.viral_coefficient >= 2.0:
            score += 25
        elif viral_metrics.viral_coefficient >= 1.5:
            score += 20
        elif viral_metrics.viral_coefficient >= 1.0:
            score += 10
        
        # 确定预警级别
        if score >= 80:
            return AlertLevel.CRITICAL
        elif score >= 60:
            return AlertLevel.HIGH
        elif score >= 40:
            return AlertLevel.MEDIUM
        else:
            return AlertLevel.LOW
    
    def _create_alert(
        self,
        topic_trend: TopicTrend,
        slope_metrics: HeatSlopeMetrics,
        viral_metrics: ViralMetrics,
        alert_level: AlertLevel
    ) -> Optional[TrendAlert]:
        """
        创建预警记录
        
        检查冷却时间，避免重复预警
        """
        topic_id = topic_trend.topic_id
        now = datetime.now()
        
        with self._lock:
            # 检查冷却时间
            last_alert_time = self._alert_history.get(topic_id)
            if last_alert_time:
                cooldown = timedelta(minutes=self.config.alert_cooldown_minutes)
                if now - last_alert_time < cooldown:
                    return None  # 冷却期内，不生成新预警
            
            # 更新预警历史
            self._alert_history[topic_id] = now
        
        # 生成预警原因
        alert_reason = self._generate_alert_reason(
            slope_metrics, viral_metrics, topic_trend
        )
        
        # 预测峰值时间
        predicted_peak = self.analyzer.predict_peak_time(topic_trend, slope_metrics)
        
        # 计算置信度
        confidence = self.analyzer.calculate_confidence_score(topic_trend, slope_metrics)
        
        # 生成建议行动
        recommended_action = self._generate_recommended_action(
            alert_level, viral_metrics
        )
        
        alert = TrendAlert(
            alert_id=str(uuid.uuid4())[:8],
            topic_trend=topic_trend,
            alert_level=alert_level,
            alert_reason=alert_reason,
            predicted_peak_time=predicted_peak,
            confidence_score=confidence,
            recommended_action=recommended_action,
            created_at=now
        )
        
        return alert
    
    def _generate_alert_reason(
        self,
        slope_metrics: HeatSlopeMetrics,
        viral_metrics: ViralMetrics,
        topic_trend: TopicTrend
    ) -> str:
        """生成预警原因描述"""
        reasons = []
        
        # 斜率原因
        if slope_metrics.current_slope >= self.config.slope_threshold_high:
            reasons.append(f"热度快速上升（斜率: {slope_metrics.current_slope:.2f}）")
        elif slope_metrics.current_slope >= self.config.slope_threshold_medium:
            reasons.append(f"热度明显上升（斜率: {slope_metrics.current_slope:.2f}）")
        
        # 加速度原因
        if slope_metrics.acceleration > 0.2:
            reasons.append(f"增长速度正在加快（加速度: {slope_metrics.acceleration:.3f}）")
        
        # 跨平台原因
        if topic_trend.cross_platform_count >= 3:
            reasons.append(f"已在 {topic_trend.cross_platform_count} 个平台出现")
        
        # 病毒传播原因
        if viral_metrics.viral_coefficient >= 1.5:
            reasons.append(f"传播系数高（R0={viral_metrics.viral_coefficient:.2f}）")
        
        # 生命周期原因
        if viral_metrics.lifecycle_stage == "growth":
            reasons.append("处于快速传播期")
        
        return "；".join(reasons) if reasons else "综合指标显示有爆发潜力"
    
    def _generate_recommended_action(
        self,
        alert_level: AlertLevel,
        viral_metrics: ViralMetrics
    ) -> str:
        """生成建议行动"""
        if alert_level == AlertLevel.CRITICAL:
            return "建议立即关注并准备相关内容，热点已处于爆发临界点"
        elif alert_level == AlertLevel.HIGH:
            if viral_metrics.hours_to_burst:
                return f"建议在 {viral_metrics.hours_to_burst} 小时内布局相关内容"
            return "建议尽快关注，热点可能在几小时内爆发"
        elif alert_level == AlertLevel.MEDIUM:
            return "建议持续关注，评估是否需要跟进"
        else:
            return "保持观察"
    
    def get_monitored_topics(
        self,
        min_alert_level: AlertLevel = AlertLevel.LOW
    ) -> List[TopicTrend]:
        """
        获取正在监控的话题列表
        
        Args:
            min_alert_level: 最低预警级别过滤
            
        Returns:
            话题趋势列表（按热度排序）
        """
        topics = [
            topic for topic in self._monitored_topics.values()
            if self._alert_level_priority(topic.alert_level) >= self._alert_level_priority(min_alert_level)
        ]
        
        # 按热度排序
        topics.sort(key=lambda t: t.overall_heat_score, reverse=True)
        return topics
    
    def _alert_level_priority(self, level: AlertLevel) -> int:
        """获取预警级别优先级数值"""
        priorities = {
            AlertLevel.LOW: 1,
            AlertLevel.MEDIUM: 2,
            AlertLevel.HIGH: 3,
            AlertLevel.CRITICAL: 4
        }
        return priorities.get(level, 0)
    
    def get_alert_history(
        self,
        hours: int = 24,
        min_level: AlertLevel = AlertLevel.LOW
    ) -> List[Dict[str, Any]]:
        """
        获取预警历史
        
        Args:
            hours: 查询最近几小时
            min_level: 最低预警级别
            
        Returns:
            预警历史列表
        """
        cutoff = datetime.now() - timedelta(hours=hours)
        
        history = []
        for topic_id, alert_time in self._alert_history.items():
            if alert_time >= cutoff:
                topic = self._monitored_topics.get(topic_id)
                if topic and self._alert_level_priority(topic.alert_level) >= self._alert_level_priority(min_level):
                    history.append({
                        "topic_id": topic_id,
                        "topic_title": topic.topic_title,
                        "alert_level": topic.alert_level.value,
                        "alert_time": alert_time.isoformat(),
                        "heat_score": topic.overall_heat_score
                    })
        
        history.sort(key=lambda x: x["alert_time"], reverse=True)
        return history
    
    def clear_old_data(self, hours: int = 48):
        """清理旧数据"""
        cutoff = datetime.now() - timedelta(hours=hours)
        
        with self._lock:
            # 清理预警历史
            self._alert_history = {
                k: v for k, v in self._alert_history.items()
                if v >= cutoff
            }
            
            # 清理监控话题
            self._monitored_topics = {
                k: v for k, v in self._monitored_topics.items()
                if v.last_updated_at >= cutoff
            }

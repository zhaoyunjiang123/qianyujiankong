# coding=utf-8
"""
社交媒体传播模型

模拟热点在社交媒体中的传播规律，用于预测爆发潜力
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import numpy as np


@dataclass
class ViralMetrics:
    """病毒传播指标"""
    viral_coefficient: float      # 病毒系数 (R0) - 平均每个用户带来多少新用户
    propagation_speed: float      # 传播速度（每小时新增提及数）
    network_penetration: float    # 网络渗透率 (0-1)
    saturation_level: float       # 饱和度 (0-1)
    lifecycle_stage: str          # 生命周期阶段
    
    
class SocialPropagationModel:
    """
    社交媒体传播模型
    
    基于传染病模型(SIR)和改进的Bass扩散模型
    模拟热点在社交媒体中的传播过程
    """
    
    def __init__(self):
        # 模型参数
        self.infection_rate = 0.3      # 感染率（看到热点后参与传播的概率）
        self.recovery_rate = 0.1       # 恢复率（失去兴趣的概率）
        self.max_saturation = 0.8      # 最大市场饱和度
        
    def calculate_viral_coefficient(
        self,
        mention_history: List[Tuple[datetime, int]]
    ) -> float:
        """
        计算病毒传播系数 (R0)
        
        R0 > 1: 会爆发传播
        R0 = 1: 稳定传播
        R0 < 1: 传播衰减
        
        Args:
            mention_history: [(时间, 提及数), ...]
            
        Returns:
            病毒系数 R0
        """
        if len(mention_history) < 2:
            return 0.0
        
        # 计算每小时的传播增长率
        growth_rates = []
        for i in range(1, len(mention_history)):
            prev_time, prev_count = mention_history[i - 1]
            curr_time, curr_count = mention_history[i]
            
            time_diff = (curr_time - prev_time).total_seconds() / 3600  # 小时
            if time_diff > 0 and prev_count > 0:
                growth_rate = (curr_count - prev_count) / prev_count / time_diff
                growth_rates.append(growth_rate)
        
        if not growth_rates:
            return 0.0
        
        # R0 近似于平均增长率 / 恢复率
        avg_growth_rate = np.mean(growth_rates)
        r0 = 1 + avg_growth_rate / self.recovery_rate
        
        return max(0, r0)
    
    def calculate_propagation_speed(
        self,
        platform_data: Dict[str, Dict],
        time_window_hours: int = 1
    ) -> float:
        """
        计算传播速度
        
        Args:
            platform_data: 各平台数据
            time_window_hours: 时间窗口（小时）
            
        Returns:
            传播速度（每小时新增提及数）
        """
        total_new_mentions = 0
        
        for platform_id, data in platform_data.items():
            new_mentions = data.get("new_mentions", 0)
            total_new_mentions += new_mentions
        
        speed = total_new_mentions / time_window_hours if time_window_hours > 0 else 0
        return speed
    
    def estimate_saturation_level(
        self,
        current_mentions: int,
        platform_potential: Dict[str, int]
    ) -> float:
        """
        估计市场饱和度
        
        Args:
            current_mentions: 当前总提及数
            platform_potential: 各平台的潜在受众数 {platform_id: potential_users}
            
        Returns:
            饱和度 (0-1)
        """
        total_potential = sum(platform_potential.values())
        
        if total_potential == 0:
            return 0.0
        
        saturation = current_mentions / total_potential
        return min(saturation, 1.0)
    
    def predict_lifecycle_stage(
        self,
        viral_coefficient: float,
        saturation_level: float,
        growth_acceleration: float
    ) -> str:
        """
        预测热点生命周期阶段
        
        阶段:
        - emergence: 萌芽期 (R0 < 1, 低饱和度)
        - growth: 成长期 (R0 > 1, 加速增长)
        - peak: 高峰期 (R0 ≈ 1, 高饱和度或减速)
        - decline: 衰退期 (R0 < 1, 高饱和度)
        
        Args:
            viral_coefficient: 病毒系数
            saturation_level: 饱和度
            growth_acceleration: 增长加速度
            
        Returns:
            生命周期阶段
        """
        if saturation_level > 0.7:
            if viral_coefficient < 1:
                return "decline"
            else:
                return "peak"
        
        if viral_coefficient > 1.5 and growth_acceleration > 0:
            return "growth"
        
        if viral_coefficient > 1 and growth_acceleration < 0:
            return "peak"
        
        return "emergence"
    
    def simulate_propagation(
        self,
        initial_mentions: int,
        viral_coefficient: float,
        hours: int = 24
    ) -> List[Tuple[int, int]]:
        """
        模拟未来传播趋势
        
        使用简化的SIR模型:
        - S (Susceptible): 潜在受众
        - I (Infected): 当前参与传播的人数
        - R (Recovered): 已失去兴趣的人数
        
        Args:
            initial_mentions: 初始提及数
            viral_coefficient: 病毒系数
            hours: 模拟时长（小时）
            
        Returns:
            [(小时, 预测提及数), ...]
        """
        # 假设潜在受众为初始的100倍
        N = initial_mentions * 100
        I = initial_mentions
        R = 0
        S = N - I
        
        results = [(0, int(I))]
        
        beta = self.infection_rate * viral_coefficient / N  # 有效接触率
        gamma = self.recovery_rate
        
        for hour in range(1, hours + 1):
            # SIR 微分方程的离散形式
            new_infected = beta * S * I
            new_recovered = gamma * I
            
            S = max(0, S - new_infected)
            I = max(0, I + new_infected - new_recovered)
            R = min(N, R + new_recovered)
            
            results.append((hour, int(I)))
            
            # 如果传播结束，提前终止
            if I < 1:
                break
        
        return results
    
    def calculate_network_effects(
        self,
        cross_platform_data: Dict[str, Dict]
    ) -> Dict[str, float]:
        """
        计算跨平台网络效应
        
        分析不同平台间的相互促进作用
        
        Args:
            cross_platform_data: 跨平台数据
            
        Returns:
            网络效应指标
        """
        platform_count = len(cross_platform_data)
        
        if platform_count < 2:
            return {"network_effect": 0.0, "synergy_score": 0.0}
        
        # 计算平台间热度相关性
        heat_scores = []
        growth_rates = []
        
        for platform_id, data in cross_platform_data.items():
            heat_scores.append(data.get("heat_score", 0))
            growth_rates.append(data.get("growth_rate", 0))
        
        # 网络效应：平台越多，协同效应越强
        base_network_effect = math.log(platform_count + 1) / math.log(6)  # 归一化到5个平台
        
        # 协同分数：各平台增长方向是否一致
        positive_growth = sum(1 for g in growth_rates if g > 0)
        synergy_score = positive_growth / platform_count if platform_count > 0 else 0
        
        # 综合网络效应
        network_effect = base_network_effect * (0.5 + 0.5 * synergy_score)
        
        return {
            "network_effect": min(network_effect, 1.0),
            "synergy_score": synergy_score,
            "platform_coverage": platform_count / 10  # 假设10个平台为全覆盖
        }
    
    def assess_burst_potential(
        self,
        viral_coefficient: float,
        propagation_speed: float,
        saturation_level: float,
        network_effect: float
    ) -> Dict[str, any]:
        """
        评估爆发潜力
        
        Args:
            viral_coefficient: 病毒系数
            propagation_speed: 传播速度
            saturation_level: 饱和度
            network_effect: 网络效应
            
        Returns:
            爆发潜力评估结果
        """
        # 爆发潜力分数 (0-100)
        potential_score = 0.0
        
        # 病毒系数贡献 (0-40分)
        if viral_coefficient > 2:
            potential_score += 40
        elif viral_coefficient > 1.5:
            potential_score += 30
        elif viral_coefficient > 1:
            potential_score += 20
        elif viral_coefficient > 0.5:
            potential_score += 10
        
        # 传播速度贡献 (0-30分)
        speed_score = min(propagation_speed / 100 * 30, 30)
        potential_score += speed_score
        
        # 饱和度贡献 (0-20分) - 饱和度越低潜力越大
        saturation_score = (1 - saturation_level) * 20
        potential_score += saturation_score
        
        # 网络效应贡献 (0-10分)
        network_score = network_effect * 10
        potential_score += network_score
        
        # 判断是否会爆发
        will_burst = (
            viral_coefficient > 1.5 and
            saturation_level < 0.5 and
            potential_score > 60
        )
        
        # 预计爆发时间
        if will_burst and viral_coefficient > 1:
            # 简化的爆发时间估算
            hours_to_burst = max(1, int(6 / (viral_coefficient - 1)))
        else:
            hours_to_burst = None
        
        return {
            "potential_score": round(potential_score, 2),
            "will_burst": will_burst,
            "hours_to_burst": hours_to_burst,
            "confidence": "high" if potential_score > 80 else "medium" if potential_score > 50 else "low"
        }

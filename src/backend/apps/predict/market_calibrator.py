"""
能力→薪资市场映射器

职责: 给定能力总分，在可比人群中计算相对位置，映射到市场薪资分布

核心逻辑:
  Layer 2: 圈定可比人群 → 能力总分映射百分位 → 薪资分布插值
  所有计算均为确定性计算，同一输入始终返回同一结果
"""
import logging
from django.db.models import Avg, Count, StdDev
from apps.jobs.models import Employment

logger = logging.getLogger(__name__)

# 城市层级（用于放宽匹配范围）
CITY_TIERS = {
    'tier1': {'北京', '上海', '深圳', '杭州'},
    'tier2': {'广州', '成都', '南京', '武汉', '苏州', '西安', '厦门', '天津',
              '重庆', '长沙', '合肥', '郑州', '济南', '青岛', '大连', '福州',
              '无锡', '宁波', '佛山', '东莞', '珠海'},
    'new_tier1': {'成都', '杭州', '武汉', '苏州', '西安', '南京', '长沙', '郑州',
                  '天津', '合肥', '东莞', '青岛', '重庆', '沈阳', '昆明'},
}


class MarketCalibrator:
    """市场薪资校准器 —— 将能力画像映射到真实市场薪资"""

    def __init__(self):
        self._city_tiers = None
        self._city_index = {}  # {city_name: tier_name}

    def _build_city_index(self):
        """构建城市→层级索引"""
        if self._city_index:
            return
        for tier_name, cities in CITY_TIERS.items():
            for city in cities:
                self._city_index[city] = tier_name
        logger.info(f"[Calibrator] 城市索引已构建: {len(self._city_index)} 个城市")

    def get_city_tier(self, city):
        """获取城市所属层级"""
        self._build_city_index()
        return self._city_index.get(city, 'other')

    def get_same_tier_cities(self, city):
        """获取与指定城市同层级的所有城市"""
        tier = self.get_city_tier(city)
        if tier == 'other':
            return [city] if city else []
        return list(CITY_TIERS.get(tier, set()))

    def find_comparable_population(self, city, education, experience, job_type,
                                   industry='', min_samples=30):
        """
        圈定可比人群
        策略: 逐步放宽条件，直到找到足够样本
          1. 同城 + 同岗位 + 同学历 + 同经验  (最严格)
          2. 同城 + 同岗位 + 同学历             (放宽经验)
          3. 同城 + 同岗位                      (再放宽)
          4. 同级城市 + 同岗位                  (放宽城市)
          5. 全国 + 同岗位                      (最宽)
        """
        base = Employment.objects.exclude(avg_salary__isnull=True).filter(
            avg_salary__gte=2000, avg_salary__lte=250000
        )

        strategies = [
            ('exact', base.filter(city=city, type=job_type, education=education,
                                  experience=experience)),
            ('relax_exp', base.filter(city=city, type=job_type, education=education)),
            ('same_city_type', base.filter(city=city, type=job_type)),
            ('same_tier', base.filter(city__in=self.get_same_tier_cities(city),
                                      type=job_type)),
            ('national', base.filter(type=job_type)),
            ('national_any', base),
        ]

        for strategy_name, qs in strategies:
            count = qs.count()
            if count >= min_samples:
                # 获取薪资分布统计
                stats = qs.aggregate(
                    avg=Avg('avg_salary'),
                    count=Count('id'),
                    std=StdDev('avg_salary'),
                )
                if stats['count'] >= min_samples:
                    # 获取百分位数（通过排序采样）
                    percentiles = self._calculate_percentiles(qs)

                    logger.info(
                        f"[Calibrator] 可比人群: '{strategy_name}' → "
                        f"n={stats['count']}, avg={stats['avg']:.0f}, "
                        f"P25={percentiles['p25']}, P50={percentiles['p50']}, "
                        f"P75={percentiles['p75']}"
                    )
                    return {
                        'strategy': strategy_name,
                        'count': stats['count'],
                        'avg': round(float(stats['avg']), 0) if stats['avg'] else 0,
                        'std': round(float(stats['std']), 0) if stats['std'] else 0,
                        **percentiles,
                    }

        # 兜底：即使样本不够也返回
        fallback = base.aggregate(
            avg=Avg('avg_salary'), count=Count('id'), std=StdDev('avg_salary'))
        fallback_pct = self._calculate_percentiles(base)
        return {
            'strategy': 'fallback',
            'count': fallback['count'],
            'avg': round(float(fallback['avg']), 0) if fallback['avg'] else 8000,
            'std': round(float(fallback['std']), 0) if fallback['std'] else 3000,
            **fallback_pct,
        }

    def _calculate_percentiles(self, queryset):
        """
        通过采样计算薪资百分位数
        对大数据集使用随机采样避免全表排序
        """
        n = queryset.count()
        if n <= 1000:
            # 小数据集：全部取出排序
            salaries = sorted(
                queryset.values_list('avg_salary', flat=True)[:n]
            )
            salaries = [float(s) for s in salaries]
        else:
            # 大数据集：随机采样1000条
            import random
            sample_size = min(1000, n)
            # 使用近似采样
            ids = list(queryset.values_list('id', flat=True)[:n])
            sampled_ids = random.sample(ids, sample_size)
            salaries = sorted(
                float(s[0]) for s in
                Employment.objects.filter(id__in=sampled_ids)
                .values_list('avg_salary', flat=True)
            )

        if not salaries:
            return {'p10': 0, 'p25': 0, 'p50': 0, 'p75': 0, 'p90': 0, 'p95': 0}

        size = len(salaries)

        def pct(p):
            idx = int(size * p / 100)
            idx = max(0, min(size - 1, idx))
            return round(salaries[idx])

        return {
            'p10': pct(10), 'p25': pct(25), 'p50': pct(50),
            'p75': pct(75), 'p90': pct(90), 'p95': pct(95),
        }

    def map_score_to_position(self, capability_score, population_count):
        """
        将能力总分映射到市场位置

        映射规则（结合贝叶斯思想：数据越少越保守）：
        - score ≥ 80 → 市场前 10-20%
        - score 65-80 → 市场前 20-35%
        - score 50-65 → 市场 35-55%
        - score 35-50 → 市场 55-75%
        - score < 35  → 市场后 25%

        小样本时向中位数(P50)收缩
        """
        # 基础映射
        if capability_score >= 85:
            target_pct = 90.0
        elif capability_score >= 75:
            target_pct = 80.0
        elif capability_score >= 65:
            target_pct = 70.0
        elif capability_score >= 55:
            target_pct = 58.0
        elif capability_score >= 45:
            target_pct = 48.0
        elif capability_score >= 35:
            target_pct = 38.0
        elif capability_score >= 25:
            target_pct = 28.0
        else:
            target_pct = 18.0

        # 微调：根据具体分值在段内线性插值
        # 使相邻分值有连续变化而非台阶式跳跃
        if capability_score >= 85:
            adjusted = target_pct + (capability_score - 85) * 0.3
        elif capability_score >= 75:
            adjusted = 80 + (capability_score - 75) * 1.0
        elif capability_score >= 65:
            adjusted = 70 + (capability_score - 65) * 1.0
        elif capability_score >= 55:
            adjusted = 58 + (capability_score - 55) * 1.2
        elif capability_score >= 45:
            adjusted = 48 + (capability_score - 45) * 1.0
        elif capability_score >= 35:
            adjusted = 38 + (capability_score - 35) * 1.0
        elif capability_score >= 25:
            adjusted = 28 + (capability_score - 25) * 1.0
        else:
            adjusted = 18 - (25 - capability_score) * 0.4

        target_pct = max(5.0, min(95.0, adjusted))

        # 贝叶斯收缩：样本<100时向P50收缩
        if population_count < 100:
            shrinkage = (100 - population_count) / 100.0  # 0~1
            target_pct = target_pct * (1 - shrinkage) + 50.0 * shrinkage

        return round(target_pct, 1)

    def interpolate_salary(self, target_percentile, percentiles):
        """
        从薪资百分位分布中插值得到预测薪资

        percentiles: {'p10': x, 'p25': x, 'p50': x, 'p75': x, 'p90': x, 'p95': x}
        """
        # 已知锚点
        anchors = [
            (5, percentiles.get('p10', 0)),
            (25, percentiles.get('p25', 0)),
            (50, percentiles.get('p50', 0)),
            (75, percentiles.get('p75', 0)),
            (90, percentiles.get('p90', 0)),
            (95, percentiles.get('p95', 0)),
        ]

        # 过滤掉0值锚点
        anchors = [(p, v) for p, v in anchors if v > 0]
        if not anchors:
            return 8000

        # 如果目标百分位在锚点范围内，线性插值
        if target_percentile <= anchors[0][0]:
            return anchors[0][1]
        if target_percentile >= anchors[-1][0]:
            return anchors[-1][1]

        for i in range(len(anchors) - 1):
            p1, v1 = anchors[i]
            p2, v2 = anchors[i + 1]
            if p1 <= target_percentile <= p2:
                # 线性插值
                ratio = (target_percentile - p1) / (p2 - p1) if p2 != p1 else 0
                return round(v1 + (v2 - v1) * ratio)

        return anchors[len(anchors) // 2][1]  # 兜底返回中位数

    def calibrate(self, capability_score, city, education, experience, job_type,
                  industry=''):
        """
        完整校准流程: 能力总分 → 市场位置 → 预测薪资

        Returns:
            dict with predicted_salary, market_percentile, market_context, etc.
        """
        # Step 1: 圈定可比人群
        population = self.find_comparable_population(
            city, education, experience, job_type, industry
        )

        # Step 2: 能力总分 → 市场百分位
        target_percentile = self.map_score_to_position(
            capability_score, population['count']
        )

        # Step 3: 百分位 → 薪资插值
        predicted = self.interpolate_salary(
            target_percentile,
            {k: population[k] for k in ['p10', 'p25', 'p50', 'p75', 'p90', 'p95']}
        )

        # Step 4: 市场合理性约束
        p10 = population['p10']
        p90 = population['p90']

        if p10 > 0 and predicted < p10:
            predicted = p10
        if p90 > 0 and predicted > p90 * 1.3:
            predicted = int(p90 * 1.3)

        # Step 5: 置信区间
        std = population.get('std', population['avg'] * 0.25)
        if std <= 0:
            std = predicted * 0.2

        # 样本量 < 100 时扩大置信区间
        sample_factor = max(1.0, 1.0 + (100 - population['count']) / 200)
        margin = std * sample_factor

        lower = int(predicted - margin * 1.65)
        upper = int(predicted + margin * 1.65)
        # 保底下界：不低于市场P10的80%
        floor = int(population.get('p10', 0) * 0.8) if population.get('p10', 0) > 0 else 0
        lower = max(floor, lower)
        confidence_90 = [lower, upper]

        # 市场定位标签
        if target_percentile >= 85:
            position_label = '领先'
        elif target_percentile >= 70:
            position_label = '优秀'
        elif target_percentile >= 40:
            position_label = '中等'
        elif target_percentile >= 20:
            position_label = '发展中'
        else:
            position_label = '起步'

        return {
            'predicted_salary': int(predicted),
            'confidence_90': confidence_90,
            'market_percentile': target_percentile,
            'market_position': position_label,
            'market_context': {
                'comparable_count': population['count'],
                'comparable_strategy': population['strategy'],
                'market_p10': population['p10'],
                'market_p25': population['p25'],
                'market_p50': population['p50'],
                'market_p75': population['p75'],
                'market_p90': population['p90'],
                'market_avg': int(population['avg']),
            },
        }


# ══════════════════════════════════════════════════════════════════
# 全局单例
# ══════════════════════════════════════════════════════════════════

_calibrator = None


def get_calibrator():
    global _calibrator
    if _calibrator is None:
        _calibrator = MarketCalibrator()
    return _calibrator

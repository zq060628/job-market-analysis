"""
多维相似岗位检索器
在DB中多维度匹配最相似的真实岗位，用于薪资参考
核心理念：多层次检索 + 智能降级 — 不做exact string matching的奴隶
"""
import logging
from decimal import Decimal
from django.db.models import Avg, Count, Q
from apps.jobs.models import Employment

logger = logging.getLogger(__name__)

EDUCATION_LEVELS = ['学历不限', '大专', '本科', '硕士', '博士']
EXPERIENCE_LEVELS = ['在校/应届', '1年以内', '1-3年', '3-5年', '5-10年', '10年以上']
SCALE_LEVELS = ['0-20', '20-99', '100-499', '500-999', '1000-9999', '10000+']


class SimilarJobFinder:
    """多维相似岗位检索器"""

    def __init__(self):
        self._city_stats = None

    def _get_city_tiers(self):
        """按薪资水平对城市分层"""
        if self._city_stats is not None:
            return self._city_stats

        overall = Employment.objects.exclude(avg_salary__isnull=True).aggregate(
            avg=Avg('avg_salary'))['avg']
        overall_avg = float(overall or 7860)

        city_data = Employment.objects.exclude(avg_salary__isnull=True).values(
            'city').annotate(avg=Avg('avg_salary'), cnt=Count('id')).filter(cnt__gte=20)

        tiers = {'high': set(), 'mid': set(), 'low': set()}
        for s in city_data:
            ratio = float(s['avg']) / overall_avg
            if ratio > 1.2:
                tiers['high'].add(s['city'])
            elif ratio > 0.85:
                tiers['mid'].add(s['city'])
            else:
                tiers['low'].add(s['city'])

        self._city_stats = {'tiers': tiers, 'overall_avg': overall_avg,
                             'by_city': {s['city']: float(s['avg']) for s in city_data}}
        return self._city_stats

    def find_similar(self, city, education, experience, job_type, industry='',
                     scale='', skill='', job_name='', top_k=10):
        """
        多维度智能检索最相似的真实岗位
        策略：
          1. 精确匹配 → 2. 岗位类型必保+宽松城市/行业 → 3. 全国同岗位+同学历
        始终优先学历/经验接近的岗位
        """
        base = Employment.objects.exclude(avg_salary__isnull=True).filter(
            avg_salary__gte=2000, avg_salary__lte=250000
        )
        fields = ('id', 'name', 'city', 'company', 'scale', 'education', 'experience',
                   'type', 'industry_category', 'skill', 'avg_salary', 'min_salary', 'max_salary')

        fetched_ids = set()
        candidates = []

        # ═══ 策略1: 同城 + 同岗位类型（最核心的匹配） ═══
        if city and job_type:
            qs = base.filter(city=city, type=job_type)
            # 优先学历/经验匹配的
            edu_exp_match = list(qs.filter(
                Q(education=education) | Q(experience=experience)
            ).values(*fields)[:top_k * 3])
            for j in edu_exp_match:
                if j['id'] not in fetched_ids:
                    fetched_ids.add(j['id'])
                    candidates.append(('exact', j))
            # 补充其他
            for j in qs.exclude(id__in=fetched_ids).values(*fields)[:top_k * 2]:
                if j['id'] not in fetched_ids:
                    fetched_ids.add(j['id'])
                    candidates.append(('exact_type', j))

        # ═══ 策略2: 同岗位类型 + 同行业（城市放宽到同级别城市） ═══
        if job_type:
            if industry:
                qs = base.filter(type=job_type, industry_category=industry).exclude(
                    id__in=fetched_ids)
            else:
                qs = base.filter(type=job_type).exclude(id__in=fetched_ids)

            # 优先匹配学历和经验接近的
            matched = list(qs.filter(
                Q(education=education) | Q(experience=experience)
            ).values(*fields)[:top_k * 2])
            for j in matched:
                if j['id'] not in fetched_ids:
                    fetched_ids.add(j['id'])
                    candidates.append(('type_industry', j))

            # 补充
            for j in qs.exclude(id__in=fetched_ids).values(*fields)[:top_k]:
                if j['id'] not in fetched_ids:
                    fetched_ids.add(j['id'])
                    candidates.append(('type_only', j))

        # ═══ 策略3: 同城 + 同学历 + 同经验（岗位放宽） ═══
        if len(candidates) < top_k * 2 and city:
            qs = base.filter(city=city, education=education).exclude(id__in=fetched_ids)
            for j in qs.values(*fields)[:top_k]:
                if j['id'] not in fetched_ids:
                    fetched_ids.add(j['id'])
                    candidates.append(('city_edu', j))

        # ═══ 策略4: 全国同岗位类型 + 同学历 ═══
        if len(candidates) < top_k and job_type:
            qs = base.filter(type=job_type, education=education).exclude(
                id__in=fetched_ids)
            for j in qs.values(*fields)[:top_k]:
                if j['id'] not in fetched_ids:
                    fetched_ids.add(j['id'])
                    candidates.append(('national_type_edu', j))

        # ═══ 策略5: 兜底 — 全国同岗位 ═══
        if len(candidates) < top_k and job_type:
            qs = base.filter(type=job_type).exclude(id__in=fetched_ids)
            for j in qs.values(*fields)[:top_k]:
                if j['id'] not in fetched_ids:
                    fetched_ids.add(j['id'])
                    candidates.append(('national_type', j))

        # ──── 综合评分 ────
        scored = []
        for strategy, job in candidates:
            score = self._compute_score(job, strategy, city, education, experience,
                                         job_type, industry, scale, skill, job_name)
            scored.append((score, job))

        scored.sort(key=lambda x: x[0], reverse=True)
        top_matches = scored[:top_k]

        # ──── 构建结果 ────
        match_details = []
        for score, job in top_matches:
            match_details.append({
                'id': job['id'],
                'name': job['name'] or '',
                'city': job['city'] or '',
                'company': job['company'] or '',
                'scale': job['scale'] or '',
                'education': job['education'] or '',
                'experience': job['experience'] or '',
                'type': job['type'] or '',
                'industry': job['industry_category'] or '',
                'skill': job['skill'] or '',
                'avg_salary': int(float(job['avg_salary'])),
                'min_salary': int(float(job['min_salary'] or 0)),
                'max_salary': int(float(job['max_salary'] or 0)),
                'match_score': round(float(score), 1),
            })

        # ──── 统计 ────
        salaries = [m['avg_salary'] for m in match_details if m['avg_salary'] > 0]
        if salaries:
            s = sorted(salaries)
            n = len(s)
            market_median = s[n // 2]
            market_mean = int(sum(s) / n)
            market_p25 = s[max(0, n // 4)]
            market_p75 = s[min(n - 1, 3 * n // 4)]
        else:
            market_median = market_mean = market_p25 = market_p75 = 0

        return {
            'matched_jobs': match_details,
            'match_count': len(match_details),
            'market_median': market_median,
            'market_mean': market_mean,
            'market_p25': market_p25,
            'market_p75': market_p75,
            'salary_range': [market_p25, market_p75],
        }

    def _compute_score(self, job, strategy, city, education, experience,
                        job_type, industry, scale, skill, job_name):
        """多维匹配评分"""
        score = 0.0

        # 城市: 同城 > 同级城市 > 其他
        if job['city'] == city:
            score += 5.0
        else:
            tiers = self._get_city_tiers().get('tiers', {})
            for tier_name, cities in tiers.items():
                if city in cities and job['city'] in cities:
                    score += 2.5  # 同级别城市
                    break

        # 岗位类型: 精确匹配 > 相近
        if job['type'] == job_type:
            score += 4.0
        elif job_type and job['type'] and (
                job_type in job['type'] or job['type'] in job_type):
            score += 2.0

        # 行业
        if industry and job['industry_category'] == industry:
            score += 3.5

        # 学历: 精确 > 邻近
        edu_sim = self._ordinal_similarity(EDUCATION_LEVELS, job['education'], education)
        score += 2.5 * edu_sim

        # 经验: 精确 > 邻近
        exp_sim = self._ordinal_similarity(EXPERIENCE_LEVELS, job['experience'], experience)
        score += 2.5 * exp_sim

        # 规模
        scale_sim = self._ordinal_similarity(SCALE_LEVELS, job['scale'], scale)
        score += 1.5 * scale_sim

        # 技能重叠
        skill_overlap = self._skill_jaccard(job['skill'], skill)
        score += 2.0 * skill_overlap

        # 岗位名称相似（简单的子串匹配）
        if job_name and job['name']:
            jn = job['name'].lower()
            tn = job_name.lower()
            if tn in jn or jn in tn:
                score += 1.5

        # 策略加分: exact > type_industry > city_edu > national
        strategy_bonus = {
            'exact': 3.0, 'exact_type': 2.5, 'type_industry': 2.0,
            'type_only': 1.0, 'city_edu': 0.5, 'national_type_edu': 0.3,
            'national_type': 0.0,
        }
        score += strategy_bonus.get(strategy, 0)

        return score

    @staticmethod
    def _ordinal_similarity(levels, job_val, target_val):
        """序数层级相似度 0.0~1.0"""
        if not job_val or not target_val:
            return 0.5
        if job_val == target_val:
            return 1.0
        try:
            ji = levels.index(job_val)
            ti = levels.index(target_val)
            dist = abs(ji - ti)
            return max(0.1, 1.0 - dist * 0.2)
        except ValueError:
            return 0.3

    @staticmethod
    def _skill_jaccard(job_skills, target_skills):
        """技能Jaccard相似度"""
        if not job_skills or not target_skills:
            return 0.0
        def tokenize(s):
            return set(t.strip().lower() for t in str(s).replace(',', ' ').replace('，', ' ').split() if len(t.strip()) >= 2)
        a = tokenize(job_skills)
        b = tokenize(target_skills)
        if not a or not b:
            return 0.0
        return len(a & b) / max(len(a | b), 1)

    def get_multi_dimension_stats(self, city, education, experience, job_type,
                                   industry='', scale=''):
        """获取10+维度的完整市场数据画像"""
        base = Employment.objects.exclude(avg_salary__isnull=True)

        def dim_stat(qs):
            agg = qs.aggregate(avg=Avg('avg_salary'), cnt=Count('id'))
            return {
                'avg': round(float(agg['avg'])) if agg['avg'] else 0,
                'count': agg['cnt'] or 0,
            }

        stats = {}
        stats['city'] = dim_stat(base.filter(city=city))
        if industry:
            stats['industry'] = dim_stat(base.filter(industry_category=industry))
        stats['education'] = dim_stat(base.filter(education=education))
        stats['experience'] = dim_stat(base.filter(experience=experience))
        stats['job_type'] = dim_stat(base.filter(type=job_type))
        if scale:
            stats['scale'] = dim_stat(base.filter(scale=scale))

        # 交叉维度
        ci = base.filter(city=city)
        if industry:
            ci = ci.filter(industry_category=industry)
        stats['city_industry'] = dim_stat(ci)
        stats['city_type'] = dim_stat(base.filter(city=city, type=job_type))
        if industry:
            stats['industry_type'] = dim_stat(base.filter(industry_category=industry, type=job_type))
        stats['city_education'] = dim_stat(base.filter(city=city, education=education))
        stats['education_experience'] = dim_stat(base.filter(education=education, experience=experience))
        stats['national'] = dim_stat(base)

        return stats


_finder = None


def get_finder():
    global _finder
    if _finder is None:
        _finder = SimilarJobFinder()
    return _finder

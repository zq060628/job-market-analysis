"""
7维求职者能力画像量化评分器

维度: 技能体系 | 竞赛履历 | 实习经历 | 论文产出 | 项目经验 | 证书 | 学历
核心理念: 每个维度的得分反映该能力在求职市场中的相对水平
          权重通过市场数据回归校准，非人工预设
"""
import os
import json
import math
import logging
from collections import Counter

logger = logging.getLogger(__name__)

MODEL_DIR = os.path.join(os.path.dirname(__file__), 'models')
CALIBRATION_PATH = os.path.join(MODEL_DIR, 'calibration_v1.json')

# ══════════════════════════════════════════════════════════════════
# 技能稀缺度数据（从市场统计预计算，定期更新）
# ══════════════════════════════════════════════════════════════════

SKILL_RARITY_CACHE = {}  # {skill_name: rarity_0_to_1}
SKILL_SALARY_PREMIUM_CACHE = {}  # {skill_name: premium_ratio}


class CapabilityScorer:
    """7维求职者能力画像量化评分器"""

    def __init__(self):
        self.weights = self._load_weights()
        self._skill_stats_loaded = False

    def _load_weights(self):
        """加载校准后的能力权重，无文件时使用统计先验"""
        if os.path.exists(CALIBRATION_PATH):
            try:
                with open(CALIBRATION_PATH, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    w = data.get('capability_weights', {})
                    if w:
                        logger.info(f"[Scorer] 已加载校准权重: {w}")
                        return w
            except Exception as e:
                logger.warning(f"[Scorer] 校准文件加载失败: {e}")

        # 默认权重（Ridge回归校准前的先验值）
        return {
            'skills': 0.25,
            'internships': 0.22,
            'competitions': 0.15,
            'projects': 0.15,
            'education': 0.12,
            'papers': 0.06,
            'certificates': 0.05,
        }

    def _ensure_skill_stats(self):
        """懒加载技能市场统计"""
        if self._skill_stats_loaded:
            return
        try:
            from apps.jobs.models import Employment
            from django.db.models import Count, Avg

            # 统计每个技能的出现频率和关联薪资
            all_jobs = Employment.objects.exclude(skill__isnull=True).exclude(skill='')
            total = all_jobs.count()
            if total == 0:
                self._skill_stats_loaded = True
                return

            # 采样分析（避免全表扫描）
            sample = all_jobs.values('skill', 'avg_salary')[:20000]
            skill_counter = Counter()
            skill_salary_sum = {}
            skill_count = {}

            for row in sample:
                skills_text = row['skill'] or ''
                salary = float(row['avg_salary'] or 0)
                if salary <= 0:
                    continue
                tokens = set(
                    t.strip().lower()
                    for t in str(skills_text).replace(',', ' ').replace('，', ' ').split()
                    if len(t.strip()) >= 2
                )
                for t in tokens:
                    skill_counter[t] += 1
                    skill_salary_sum[t] = skill_salary_sum.get(t, 0) + salary
                    skill_count[t] = skill_count.get(t, 0) + 1

            # 全局平均薪资
            global_avg = sum(skill_salary_sum.values()) / max(sum(skill_count.values()), 1)

            # 技能稀缺度: 出现频率越低越稀缺 (1 - normalized_freq)
            max_freq = max(skill_counter.values()) if skill_counter else 1
            for skill_name, freq in skill_counter.items():
                normalized_freq = freq / max_freq
                SKILL_RARITY_CACHE[skill_name] = round(1.0 - normalized_freq, 3)

            # 技能薪资溢价: 含该技能的岗位平均薪资 / 全局平均
            for skill_name in skill_count:
                avg_with_skill = skill_salary_sum[skill_name] / skill_count[skill_name]
                premium = avg_with_skill / max(global_avg, 1)
                SKILL_SALARY_PREMIUM_CACHE[skill_name] = round(premium - 1.0, 4)

            logger.info(
                f"[Scorer] 技能统计完成: {len(SKILL_RARITY_CACHE)} 个技能, "
                f"稀缺度范围 {min(SKILL_RARITY_CACHE.values()) if SKILL_RARITY_CACHE else 0:.2f}-"
                f"{max(SKILL_RARITY_CACHE.values()) if SKILL_RARITY_CACHE else 0:.2f}"
            )
        except Exception as e:
            logger.warning(f"[Scorer] 技能统计失败，使用默认值: {e}")
        finally:
            self._skill_stats_loaded = True

    # ════════════════════════════════════════════════════════════════
    # 维度1: 技能体系
    # ════════════════════════════════════════════════════════════════

    DEPTH_WEIGHTS = {'入门': 0.3, '了解': 0.2, '熟练': 0.6, '精通': 0.85, '专家': 1.0}

    def score_skills(self, skills):
        """
        skills: [{"name": "Java", "level": "精通"}, ...]
        得分 = Σ(深度 × 稀缺度 × 溢价因子) / 归一化
        """
        if not skills:
            return 0.0, {'count': 0, 'breadth': 0, 'depth_avg': 0, 'rarity_avg': 0}

        self._ensure_skill_stats()

        n = len(skills)
        total_depth = 0.0
        total_rarity = 0.0
        total_premium = 0.0

        for s in skills:
            name = s.get('name', '').strip().lower()
            level = s.get('level', '熟练')

            depth = self.DEPTH_WEIGHTS.get(level, 0.5)
            rarity = SKILL_RARITY_CACHE.get(name, 0.3)  # 未知技能默认中等稀缺
            premium = SKILL_SALARY_PREMIUM_CACHE.get(name, 0.0)

            total_depth += depth
            total_rarity += rarity
            total_premium += premium

        # 综合得分：广度×深度×稀缺度×溢价
        breadth_factor = min(1.0, n / 8)  # 8项技能封顶广度分
        depth_avg = total_depth / n
        rarity_avg = total_rarity / n
        premium_avg = total_premium / n

        # 技能得分 = 广度(30%) + 深度(30%) + 稀缺度(25%) + 溢价(15%)
        raw = (
            breadth_factor * 0.30
            + depth_avg * 0.30
            + rarity_avg * 0.25
            + max(0, premium_avg) * 0.15
        )
        normalized = round(raw * 100, 1)

        return normalized, {
            'count': n,
            'breadth': round(breadth_factor, 2),
            'depth_avg': round(depth_avg, 2),
            'rarity_avg': round(rarity_avg, 2),
            'premium_avg': round(premium_avg, 3),
        }

    # ════════════════════════════════════════════════════════════════
    # 维度2: 竞赛履历
    # ════════════════════════════════════════════════════════════════

    COMPETITION_LEVELS = {'国际': 1.0, '全国': 0.7, '区域': 0.4, '省级': 0.35, '校级': 0.15}
    AWARD_LEVELS = {'一等奖': 1.0, '金奖': 1.0, '二等奖': 0.7, '银奖': 0.7,
                    '三等奖': 0.4, '铜奖': 0.4, '优秀奖': 0.2, '参与奖': 0.1}

    def score_competitions(self, competitions):
        """
        competitions: [{"name": "ACM-ICPC", "level": "国际", "award": "二等奖"}, ...]
        仅取 top 3 最高分，避免堆砌
        """
        if not competitions:
            return 0.0, {'count': 0, 'top_score': 0}

        scores = []
        for c in competitions:
            level_w = self.COMPETITION_LEVELS.get(c.get('level', ''), 0.15)
            award_w = self.AWARD_LEVELS.get(c.get('award', ''), 0.1)
            scores.append(level_w * award_w)

        scores.sort(reverse=True)
        top_scores = scores[:3]  # 只取top 3

        # 综合得分：top3加权求和（第1名全权重，第2名×0.7，第3名×0.5）
        decay = [1.0, 0.7, 0.5]
        weighted = sum(s * decay[i] for i, s in enumerate(top_scores))
        # 理论最大分 = 1.0 * 1.0 * (1.0 + 0.7 + 0.5) = 2.2
        normalized = round(min(weighted / 2.2, 1.0) * 100, 1)

        return normalized, {
            'count': len(scores),
            'top_score': round(top_scores[0] if top_scores else 0, 2),
        }

    # ════════════════════════════════════════════════════════════════
    # 维度3: 实习经历
    # ════════════════════════════════════════════════════════════════

    COMPANY_TIER_CACHE = {}  # {company_name: tier_score_0_to_1}

    def _get_company_tier(self, company_name):
        """基于公司在DB中的薪资水平推断梯队"""
        if not company_name:
            return 0.15
        key = company_name.strip().lower()
        if key in self.COMPANY_TIER_CACHE:
            return self.COMPANY_TIER_CACHE[key]

        try:
            from apps.jobs.models import Employment
            from django.db.models import Avg

            avg_sal = Employment.objects.filter(
                company__iexact=company_name.strip(),
                avg_salary__isnull=False
            ).aggregate(Avg('avg_salary'))['avg_salary__avg']

            if avg_sal is None:
                tier = 0.15  # 未知公司
            else:
                # 在全体公司中的相对位置
                global_avg = Employment.objects.exclude(
                    avg_salary__isnull=True
                ).aggregate(Avg('avg_salary'))['avg_salary__avg'] or 8000

                ratio = float(avg_sal) / float(global_avg)
                if ratio > 1.5:
                    tier = 1.0   # T1: 头部公司（BAT级）
                elif ratio > 1.2:
                    tier = 0.7   # T2: 优秀公司
                elif ratio > 0.95:
                    tier = 0.4   # T3: 中型公司
                else:
                    tier = 0.15  # 其他

            self.COMPANY_TIER_CACHE[key] = tier

            # 大型缓存时淘汰旧条目
            if len(self.COMPANY_TIER_CACHE) > 500:
                keys = list(self.COMPANY_TIER_CACHE.keys())
                self.COMPANY_TIER_CACHE = {
                    k: self.COMPANY_TIER_CACHE[k] for k in keys[-300:]
                }

            return tier
        except Exception:
            return 0.15

    def score_internships(self, internships):
        """
        internships: [{"company":"字节跳动","role":"后端开发","months":4,"relevant":true}, ...]
        得分 = Σ(公司梯队 × 时长因子 × 相关度) 取top 2
        """
        if not internships:
            return 0.0, {'count': 0, 'total_months': 0, 'top_company_tier': 0}

        scores = []
        tiers = []
        total_months = 0
        for intern in internships:
            company = intern.get('company', '')
            months = float(intern.get('months', 3))
            relevant = 1.0 if intern.get('relevant', True) else 0.3

            tier = self._get_company_tier(company)
            tiers.append(tier)

            # 时长因子：6个月达到上限
            duration_factor = min(months / 6.0, 1.0)

            score = tier * duration_factor * relevant
            scores.append(score)
            total_months += months

        scores.sort(reverse=True)
        top_scores = scores[:2]  # 取top 2段实习

        # 第1段全权重，第2段×0.6
        weighted = top_scores[0] + (top_scores[1] * 0.6 if len(top_scores) > 1 else 0)
        # 理论最大分 = 1.0 * 1.0 * 1.0 * (1.0 + 0.6) = 1.6
        normalized = round(min(weighted / 1.6, 1.0) * 100, 1)

        return normalized, {
            'count': len(scores),
            'total_months': total_months,
            'top_company_tier': round(max(tiers) if tiers else 0, 2),
        }

    # ════════════════════════════════════════════════════════════════
    # 维度4: 论文产出
    # ════════════════════════════════════════════════════════════════

    PAPER_LEVELS = {
        'CCF-A': 1.0, 'SCI一区': 1.0, '顶会': 1.0,
        'CCF-B': 0.8, 'SCI二区': 0.8,
        'CCF-C': 0.5, 'SCI三区': 0.5, 'SCI四区': 0.5,
        'EI': 0.35, '中文核心': 0.15, '普刊': 0.1,
    }
    AUTHOR_WEIGHTS = {'一作': 1.0, '共同一作': 0.85, '二作': 0.6, '三作': 0.4, '其他': 0.3}

    def score_papers(self, papers):
        """
        papers: [{"level":"EI","position":"一作","field":"NLP"}, ...]
        仅取top 5
        """
        if not papers:
            return 0.0, {'count': 0, 'best_level': '', 'best_level_score': 0}

        scores = []
        best_level_score = 0
        best_level = ''
        for p in papers:
            level_w = self.PAPER_LEVELS.get(p.get('level', ''), 0.05)
            author_w = self.AUTHOR_WEIGHTS.get(p.get('position', ''), 0.3)
            s = level_w * author_w
            scores.append(s)
            if level_w > best_level_score:
                best_level_score = level_w
                best_level = p.get('level', '')

        scores.sort(reverse=True)
        top_scores = scores[:5]

        # 递减权重: 1.0, 0.8, 0.6, 0.4, 0.2
        decay = [1.0, 0.8, 0.6, 0.4, 0.2]
        weighted = sum(s * decay[i] for i, s in enumerate(top_scores))
        # 理论最大 = 1.0 * (1.0+0.8+0.6+0.4+0.2) = 3.0
        normalized = round(min(weighted / 3.0, 1.0) * 100, 1)

        return normalized, {
            'count': len(scores),
            'best_level': best_level,
            'best_level_score': round(best_level_score, 2),
        }

    # ════════════════════════════════════════════════════════════════
    # 维度5: 项目经验
    # ════════════════════════════════════════════════════════════════

    PROJECT_SCALES = {'企业级': 1.0, '开源万星': 1.0, '大型': 0.8, '中型': 0.55, '个人': 0.25, '课程': 0.15}
    PROJECT_ROLES = {'主导': 1.0, '架构': 1.0, '核心开发': 0.7, '核心': 0.7, '参与': 0.35, '协助': 0.2}

    # 高难度技术关键词
    HIGH_TECH_KEYWORDS = {
        '分布式', '微服务', '高并发', '机器学习', '深度学习', '大模型',
        '推荐系统', '实时计算', '流处理', '容器化', 'Kubernetes', 'Service Mesh',
        '系统内核', '编译器', '数据库内核', '区块链', '隐私计算', '联邦学习',
        '量化交易', '计算机视觉', '自然语言处理', '强化学习',
    }

    def score_projects(self, projects):
        """
        projects: [{"name":"xx平台","scale":"中型","role":"主导","tech_depth":"high"}, ...]
        取top 3
        """
        if not projects:
            return 0.0, {'count': 0, 'has_high_tech': False}

        scores = []
        has_high_tech = False
        for proj in projects:
            scale_w = self.PROJECT_SCALES.get(proj.get('scale', ''), 0.2)
            role_w = self.PROJECT_ROLES.get(proj.get('role', ''), 0.25)

            # 技术难度
            tech_desc = str(proj.get('tech_depth', '')).lower()
            tech_name = str(proj.get('name', '')).lower()
            combined = tech_desc + ' ' + tech_name
            if any(kw.lower() in combined for kw in self.HIGH_TECH_KEYWORDS):
                tech_w = 1.0
                has_high_tech = True
            elif proj.get('tech_depth') == 'high':
                tech_w = 1.0
                has_high_tech = True
            elif proj.get('tech_depth') == 'medium':
                tech_w = 0.6
            else:
                tech_w = 0.35

            scores.append(scale_w * role_w * tech_w)

        scores.sort(reverse=True)
        top_scores = scores[:3]

        decay = [1.0, 0.7, 0.5]
        weighted = sum(s * decay[i] for i, s in enumerate(top_scores))
        # 理论最大 = 1.0 * (1.0+0.7+0.5) = 2.2
        normalized = round(min(weighted / 2.2, 1.0) * 100, 1)

        return normalized, {
            'count': len(scores),
            'has_high_tech': has_high_tech,
        }

    # ════════════════════════════════════════════════════════════════
    # 维度6: 证书
    # ════════════════════════════════════════════════════════════════

    CERTIFICATE_TIERS = {
        # L5: 高壁垒职业资格
        'CFA': 5, 'FRM': 5, 'CPA': 5, '精算师': 5, '法律职业资格': 5,
        '专利代理人': 5, '执业医师': 5,
        # L4: 顶级技术认证
        'PMP': 4, 'AWS-SAP': 4, 'AWS-SA-Pro': 4, 'CKA': 4, 'CKAD': 4,
        'CCIE': 4, 'CISSP': 4, 'RHCA': 4, 'TOGAF': 4,
        # L3: 中高级认证
        'AWS-SAA': 3, 'AWS-SOA': 3, 'CCNP': 3, 'HCIP': 3, '软考高级': 3,
        'RHCE': 3, 'OCP': 3, 'ACP': 3, 'SCEA': 3,
        # L2: 中级认证
        'CCNA': 2, 'HCIA': 2, '软考中级': 2, 'RHCSA': 2, 'SCJP': 2,
        # L1: 初级
        '软考初级': 1, 'ITIL Foundation': 1,
    }

    def score_certificates(self, certificates):
        """
        certificates: ["AWS-SAA", "PMP", ...]
        取top 2，避免堆砌
        """
        if not certificates:
            return 0.0, {'count': 0, 'best_tier': 0}

        tiers = []
        for cert in certificates:
            tier = self.CERTIFICATE_TIERS.get(cert.strip(), 1)
            tiers.append(tier)

        tiers.sort(reverse=True)
        top_tiers = tiers[:2]

        # 得分 = 最高等级 × 1.0 + 次高 × 0.5
        weighted = top_tiers[0] + (top_tiers[1] * 0.5 if len(top_tiers) > 1 else 0)
        # 理论最大 = 5 * (1.0 + 0.5) = 7.5
        normalized = round(min(weighted / 7.5, 1.0) * 100, 1)

        return normalized, {
            'count': len(tiers),
            'best_tier': top_tiers[0] if top_tiers else 0,
        }

    # ════════════════════════════════════════════════════════════════
    # 维度7: 学历层次（增强版）
    # ════════════════════════════════════════════════════════════════

    EDUCATION_BASE = {'博士': 1.0, '硕士': 0.75, '本科': 0.5, '大专': 0.25, '学历不限': 0.15}
    SCHOOL_TIERS = {'985': 1.0, '211': 0.75, '双一流': 0.7, '普通本科': 0.4, '专科': 0.2, '未知': 0.25}
    MAJOR_MATCH = {'对口': 1.0, '相关': 0.7, '跨专业': 0.3, '未知': 0.5}

    def score_education(self, education, school_tier='未知', major_match='未知'):
        """
        学历得分 = 学历层级(60%) + 学校梯队(25%) + 专业匹配度(15%)
        """
        edu_base = self.EDUCATION_BASE.get(education, 0.35)
        school = self.SCHOOL_TIERS.get(school_tier, 0.25)
        major = self.MAJOR_MATCH.get(major_match, 0.5)

        raw = edu_base * 0.60 + school * 0.25 + major * 0.15
        normalized = round(raw * 100, 1)

        return normalized, {
            'education_level': education,
            'school_tier': school_tier,
            'major_match': major_match,
            'edu_component': round(edu_base * 0.60 * 100, 1),
            'school_component': round(school * 0.25 * 100, 1),
            'major_component': round(major * 0.15 * 100, 1),
        }

    # ════════════════════════════════════════════════════════════════
    # 综合评分
    # ════════════════════════════════════════════════════════════════

    def score_all(self, skills=None, competitions=None, internships=None,
                  papers=None, projects=None, certificates=None,
                  education='本科', school_tier='未知', major_match='未知'):
        """
        计算完整的7维能力画像
        返回: {total_score, dimensions: {...}, breakdown_text}
        """
        dimensions = {}

        # 维度1: 技能
        dim = dimensions['skills'] = {
            'score': 0, 'weight': self.weights['skills'], 'detail': {}
        }
        dim['score'], dim['detail'] = self.score_skills(skills or [])

        # 维度2: 竞赛
        dim = dimensions['competitions'] = {
            'score': 0, 'weight': self.weights['competitions'], 'detail': {}
        }
        dim['score'], dim['detail'] = self.score_competitions(competitions or [])

        # 维度3: 实习
        dim = dimensions['internships'] = {
            'score': 0, 'weight': self.weights['internships'], 'detail': {}
        }
        dim['score'], dim['detail'] = self.score_internships(internships or [])

        # 维度4: 论文
        dim = dimensions['papers'] = {
            'score': 0, 'weight': self.weights['papers'], 'detail': {}
        }
        dim['score'], dim['detail'] = self.score_papers(papers or [])

        # 维度5: 项目
        dim = dimensions['projects'] = {
            'score': 0, 'weight': self.weights['projects'], 'detail': {}
        }
        dim['score'], dim['detail'] = self.score_projects(projects or [])

        # 维度6: 证书
        dim = dimensions['certificates'] = {
            'score': 0, 'weight': self.weights['certificates'], 'detail': {}
        }
        dim['score'], dim['detail'] = self.score_certificates(certificates or [])

        # 维度7: 学历
        dim = dimensions['education'] = {
            'score': 0, 'weight': self.weights['education'], 'detail': {}
        }
        dim['score'], dim['detail'] = self.score_education(education, school_tier, major_match)

        # 加权总分
        total_score = round(sum(
            d['score'] * d['weight'] for d in dimensions.values()
        ), 1)

        # 生成可读的能力诊断文本
        breakdown_text = self._generate_breakdown(dimensions, total_score)

        return {
            'total_score': total_score,
            'dimensions': dimensions,
            'breakdown_text': breakdown_text,
        }

    def _generate_breakdown(self, dimensions, total_score):
        """生成能力诊断文本"""
        parts = []

        # 确定等级
        if total_score >= 80:
            level = '顶尖'
        elif total_score >= 65:
            level = '优秀'
        elif total_score >= 50:
            level = '良好'
        elif total_score >= 35:
            level = '中等'
        else:
            level = '发展中'

        parts.append(f"能力总分 {total_score}/100，处于{level}水平")

        # 各维度简述
        labels = {
            'skills': '技能体系', 'competitions': '竞赛履历',
            'internships': '实习经历', 'papers': '论文产出',
            'projects': '项目经验', 'certificates': '证书',
            'education': '学历层次',
        }
        for key, label in labels.items():
            d = dimensions.get(key, {})
            s = d.get('score', 0)
            if s > 0:
                parts.append(f"{label}: {s} 分")
            else:
                parts.append(f"{label}: 暂无数据")

        return '; '.join(parts)


# ══════════════════════════════════════════════════════════════════
# 全局单例
# ══════════════════════════════════════════════════════════════════

_scorer = None


def get_scorer():
    global _scorer
    if _scorer is None:
        _scorer = CapabilityScorer()
    return _scorer

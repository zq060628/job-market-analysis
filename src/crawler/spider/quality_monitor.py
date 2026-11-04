"""
数据质量监控模块
对爬取和清洗后的数据进行多维度质量检查
"""
import pandas as pd
import numpy as np
import logging
import json
from datetime import datetime

logger = logging.getLogger(__name__)


class DataQualityMonitor:
    """招聘数据质量监控器"""

    def __init__(self, df):
        self.df = df
        self.total = len(df)
        self.report = {
            'check_time': datetime.now().isoformat(),
            'total_records': self.total,
            'checks': {},
            'overall_score': 0,
        }

    def check_completeness(self, threshold=0.8):
        """检查数据完整性（非空率）"""
        completeness = {}
        for col in self.df.columns:
            non_null = self.df[col].notna().sum()
            rate = non_null / self.total if self.total > 0 else 0
            completeness[col] = round(rate, 4)

        avg_completeness = np.mean(list(completeness.values()))
        passed = avg_completeness >= threshold

        self.report['checks']['completeness'] = {
            'passed': passed,
            'score': round(avg_completeness * 100, 1),
            'average_rate': round(avg_completeness, 4),
            'fields': completeness,
            'threshold': threshold,
        }
        return passed

    def check_salary_validity(self, min_salary=500, max_salary=200000):
        """检查薪资数据有效性"""
        if 'avg_salary' not in self.df.columns:
            self.report['checks']['salary_validity'] = {
                'passed': False,
                'score': 0,
                'error': 'avg_salary 字段不存在',
            }
            return False

        valid = self.df['avg_salary'].notna()
        if valid.sum() == 0:
            self.report['checks']['salary_validity'] = {
                'passed': False, 'score': 0, 'error': '没有有效的薪资数据'
            }
            return False

        in_range = (self.df.loc[valid, 'avg_salary'] >= min_salary) & \
                   (self.df.loc[valid, 'avg_salary'] <= max_salary)

        valid_rate = valid.sum() / self.total if self.total > 0 else 0
        in_range_rate = in_range.sum() / valid.sum() if valid.sum() > 0 else 0
        overall_score = valid_rate * 0.5 + in_range_rate * 0.5

        self.report['checks']['salary_validity'] = {
            'passed': overall_score >= 0.7,
            'score': round(overall_score * 100, 1),
            'parse_rate': round(valid_rate, 4),
            'in_range_rate': round(in_range_rate, 4),
            'anomalies': int((~in_range).sum()) if valid.sum() > 0 else 0,
        }
        return overall_score >= 0.7

    def check_industry_coverage(self, min_coverage=0.6):
        """检查行业分类覆盖率"""
        if 'industry_category' not in self.df.columns:
            self.report['checks']['industry_coverage'] = {
                'passed': False,
                'score': 0,
                'error': 'industry_category 字段不存在',
            }
            return False

        classified = self.df['industry_category'].notna() & (self.df['industry_category'] != '') & \
                     (self.df['industry_category'] != '其他')
        coverage = classified.sum() / self.total if self.total > 0 else 0

        industry_dist = self.df.loc[classified, 'industry_category'].value_counts().to_dict()

        self.report['checks']['industry_coverage'] = {
            'passed': coverage >= min_coverage,
            'score': round(coverage * 100, 1),
            'coverage_rate': round(coverage, 4),
            'classified_count': int(classified.sum()),
            'unclassified_count': int((~classified).sum()),
            'industry_distribution': industry_dist,
            'threshold': min_coverage,
        }
        return coverage >= min_coverage

    def check_field_uniqueness(self, fields=None):
        """检查字段唯一性（如公司名、岗位名）"""
        if fields is None:
            fields = ['company', 'name']

        uniqueness = {}
        for col in fields:
            if col in self.df.columns:
                non_null = self.df[col].dropna()
                unique_rate = non_null.nunique() / len(non_null) if len(non_null) > 0 else 0
                uniqueness[col] = round(unique_rate, 4)

        # 唯一性不宜过低（都是重复数据）也不宜全为1（说明数据太少）
        avg = np.mean(list(uniqueness.values())) if uniqueness else 0
        passed = 0.1 <= avg <= 0.95

        self.report['checks']['field_uniqueness'] = {
            'passed': passed,
            'score': round(avg * 100, 1),
            'uniqueness_rates': uniqueness,
        }
        return passed

    def check_city_distribution(self, min_cities=5):
        """检查城市分布合理性"""
        if 'city' not in self.df.columns:
            return False

        city_count = self.df['city'].nunique()
        city_dist = self.df['city'].value_counts().to_dict()

        passed = city_count >= min_cities

        self.report['checks']['city_distribution'] = {
            'passed': passed,
            'score': min(city_count / min_cities * 100, 100),
            'city_count': city_count,
            'top_cities': dict(sorted(city_dist.items(), key=lambda x: x[1], reverse=True)[:10]),
            'threshold': min_cities,
        }
        return passed

    def run_all_checks(self):
        """运行全部质量检查"""
        checks = [
            ('completeness', self.check_completeness),
            ('salary_validity', self.check_salary_validity),
            ('industry_coverage', self.check_industry_coverage),
            ('field_uniqueness', self.check_field_uniqueness),
            ('city_distribution', self.check_city_distribution),
        ]

        results = {}
        for name, func in checks:
            try:
                results[name] = func()
            except Exception as e:
                logger.error(f"检查 {name} 失败: {e}")
                results[name] = False

        # 综合评分
        passed_count = sum(results.values())
        self.report['overall_score'] = round(passed_count / len(results) * 100, 1)
        self.report['passed_checks'] = passed_count
        self.report['total_checks'] = len(results)

        return self.report

    def print_report(self):
        """打印可读的质量报告"""
        print("\n" + "=" * 60)
        print("   数据质量监控报告")
        print("=" * 60)
        print(f"  总记录数: {self.report['total_records']:,}")
        print(f"  检查时间: {self.report['check_time']}")
        print(f"  综合评分: {self.report['overall_score']}%")
        print(f"  通过检查: {self.report['passed_checks']}/{self.report['total_checks']}")
        print("-" * 60)

        for name, check in self.report['checks'].items():
            status = "[OK] " if check.get('passed') else "[ERR] "
            score = check.get('score', 0)
            print(f"  {status} {name}: {score}%")

            if 'coverage_rate' in check:
                print(f"     覆盖率: {check['coverage_rate']:.1%}")
            if 'parse_rate' in check:
                print(f"     解析率: {check['parse_rate']:.1%}")
            if 'city_count' in check:
                print(f"     城市数: {check['city_count']}")
            if 'anomalies' in check and check['anomalies'] > 0:
                print(f"     异常值: {check['anomalies']} 条")
            if 'error' in check:
                print(f"     错误: {check['error']}")

        print("=" * 60)
        return self.report

    def save_report(self, filename='quality_report.json'):
        """保存报告为JSON"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.report, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"质量报告已保存: {filename}")
        return filename


def monitor_csv(csv_path):
    """快速检查CSV文件质量"""
    df = pd.read_csv(csv_path)
    monitor = DataQualityMonitor(df)
    monitor.run_all_checks()
    monitor.print_report()
    return monitor.report

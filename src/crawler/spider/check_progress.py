"""
采集进度监控 & 快速统计
=======================
在爬虫运行时查看已采集数据的实时分布

用法:
  python check_progress.py [csv_file]
"""
import csv
import os
import sys
from collections import Counter

def check_progress(filepath='urgent_jobs_batch1.csv'):
    if not os.path.exists(filepath):
        print(f'文件还未生成: {filepath}')
        # 查找其他可能的输出文件
        for f in os.listdir('.'):
            if f.endswith('.csv') and ('urgent' in f or 'targeted' in f):
                print(f'  发现: {f} ({os.path.getsize(f)} bytes)')
        return

    size_kb = os.path.getsize(filepath) / 1024
    cities = Counter()
    keywords = Counter()
    total = 0

    with open(filepath, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += 1
            cities[row.get('city', 'unknown')] += 1
            keywords[row.get('type', 'unknown')] += 1

    print(f'\n[采集进度] {filepath}')
    print(f'{"="*50}')
    print(f'总记录: {total} 条 | 文件大小: {size_kb:.1f} KB')
    print(f'城市: {len(cities)} 个 | 岗位类型: {len(keywords)} 个')
    print(f'\n城市分布:')
    for city, cnt in cities.most_common():
        bar = '█' * min(50, cnt)
        print(f'  {city:<10} {cnt:>4} 条  {bar}')
    print(f'\n关键词分布:')
    for kw, cnt in keywords.most_common():
        print(f'  {kw:<15} {cnt:>4} 条')


if __name__ == '__main__':
    filepath = sys.argv[1] if len(sys.argv) > 1 else 'urgent_jobs_batch1.csv'
    check_progress(filepath)

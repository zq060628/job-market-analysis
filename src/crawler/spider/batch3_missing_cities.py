"""
Batch 3: collect 72 missing/low-count cities
============================================
67 completely missing + 5 with <50 records
5 universal keywords x 3 pages per city
"""
MISSING_CITIES = [
    # 黑龙江
    '齐齐哈尔', '牡丹江', '佳木斯', '绥化', '黑河', '伊春', '大庆',
    # 吉林
    '四平', '通化',
    # 辽宁
    '鞍山', '丹东',
    # 内蒙古
    '呼和浩特', '包头', '赤峰',
    # 河北
    '保定', '唐山', '邯郸', '沧州',
    # 山西
    '大同',
    # 陕西
    '咸阳',
    # 山东
    '淄博', '烟台', '济宁', '临沂', '威海', '日照', '德州',
    # 甘肃
    '天水',
    # 宁夏
    '银川',
    # 河南
    '新乡', '开封', '许昌', '安阳',
    # 江苏
    '扬州', '镇江', '盐城', '淮安', '泰州',
    # 湖北
    '宜昌', '襄阳',
    # 浙江
    '温州', '嘉兴', '金华', '台州',
    # 安徽
    '蚌埠', '马鞍山',
    # 福建
    '泉州', '莆田',
    # 江西
    '九江', '赣州',
    # 湖南
    '湘潭', '衡阳', '岳阳', '常德',
    # 贵州
    '遵义',
    # 四川
    '宜宾', '南充', '德阳',
    # 广东
    '中山', '汕头', '江门', '湛江',
    # 云南
    '曲靖',
    # 广西
    '桂林', '柳州',
    # 海南
    '三亚',
    # 西藏
    '拉萨',
]

LOW_COUNT_CITIES = ['沈阳', '佛山', '昆明', '福州', '厦门']

print(f'Total target cities: {len(MISSING_CITIES)} missing + {len(LOW_COUNT_CITIES)} low = {len(MISSING_CITIES) + len(LOW_COUNT_CITIES)}')
print('Launch with:')
print('  python targeted_hybrid_crawler.py --city ' + ' '.join(MISSING_CITIES[:5]) + ' ...')
print()
print('Command to run:')
all_cities = MISSING_CITIES + LOW_COUNT_CITIES
cmd = f'python targeted_hybrid_crawler.py --pages 3 --output batch3_cities.csv --no-resume --keywords "销售" "会计" "行政专员" "Java开发" "护士" --city ' + ' '.join(all_cities)
print(f'  {cmd[:200]}...')

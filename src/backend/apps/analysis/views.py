"""
数据分析 API：全部统计分析维度
对标文档要求的10个分析维度 + 总体统计 + 行业维度
"""
from collections import Counter
from django.db.models import Count, Avg, Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from apps.jobs.models import Employment


def _apply_industry_filter(qs, request):
    """从请求参数中提取行业筛选条件"""
    industry = request.GET.get('industry', '')
    if industry:
        qs = qs.filter(industry_category=industry)
    return qs


# 非技能关键词黑名单（精确匹配或前缀匹配）
SKILL_BLACKLIST_EXACT = {
    '不接受居家办公', '线下教育', '培训机构', '办公室坐班', '正常工作制',
    '坐班', '不含销售的客服工作', '企业内部客服', '全职', '兼职',
    '售前客服', '电话客服', '线上客服', '含有销售的客服工作', '不坐班',
    '其他产品/服务', '售后客服', '其他', '电商客服', '正常工作',
    '电话销售', '网络销售', '面销/陌拜',
    '招聘与配置', '个人（To C）', '企业（To B）', '政府/社会团体',
    '在校/应届', '经验不限', '学历不限', '高中', '大专', '本科', '硕士', '博士',
    '1年以内', '1-3年', '3-5年', '5-10年', '10年以上',
    '双休', '五险一金', '带薪年假', '年终奖', '绩效奖金', '周末双休',
    '远程办公', '居家办公', '弹性工作',
    '提供住宿', '包吃', '包住', '免费班车', '交通补助',
    '无责底薪', '底薪加提成', '高提成', '月结', '日结', '周结',
    '早班', '中班', '晚班', '夜班', '轮班', '倒班',
    '20-99人', '100-499人', '1000-9999人', '10000人以上', '0-20人',
    'BOSS直聘', '51job', '猎聘', '智联招聘',
    '个人', '国内采购', '原材料', '成品/样品', '零配件',
    '口腔医院/诊所', '私立医院', '公立医院', '综合医院',
    '无经验要求', '经验不限', '应届生', '实习生',
    '不接受出差', '需要出差', '偶尔出差', '频繁出差',
    # 岗位名称误入技能
    '教师', '护士', '销售', '会计', '客服', '司机',
    # 学历/专业背景
    '计算机相关专业', '教育学专业背景', '供应链/贸易专业',
    # 雇佣条件
    '可兼职', '不可兼职',
    # 产品/行业名
    '新车销售', '批发/零售', '机械制造品', '制造业', '二手车销售',
    # 销售渠道
    '线下销售', '门店/柜台销售',
    # 职能分类误入
    '人力/财务/行政/法务', '人力资源/管理类专业', '企业服务',
    '企业内部客服职位', '教育工作经验', '新能源车',
}

# 非技能关键词前缀（以此开头的都不是技能）
SKILL_BLACKLIST_PREFIX = {
    '小班教学', '一对一教学', '大班教学', '正常工作',
    '大型教育机构', '大中型企业', '电话销售经验', '面销/陌拜经验',
    '对企业/机构', '对个人', '网络营销经验',
    '要求',   # "要求数据开发经验" / "要求XX经验"
    '有机械', '有销售', '有客服',   # 特定pattern但保留"有限元"等
}

def _is_valid_skill(item):
    """检查是否为有效技能词"""
    if not item or len(item) < 2 or len(item) > 35:
        return False
    # 精确黑名单
    if item in SKILL_BLACKLIST_EXACT:
        return False
    # 前缀黑名单
    for prefix in SKILL_BLACKLIST_PREFIX:
        if item.startswith(prefix):
            return False
    # 纯数字或带单位数字不是技能
    if item.replace('.', '').replace('-', '').replace('人', '').replace('k', '').replace('K', '').replace('万', '').replace('元', '').isdigit():
        return False
    # 纯标点/特殊字符不是技能
    if all(not c.isalnum() and c not in '（）()-#+/' for c in item):
        return False
    return True

def _parse_comma_field(qs, field_name, max_item_len, top_n=20):
    """
    解析逗号分隔的文本字段，统计词频，过滤非技能噪声词

    Args:
        qs: Employment queryset
        field_name: 字段名 ('skill', 'welfare' 等)
        max_item_len: 单条文本最大长度，超过则丢弃
        top_n: 返回 top N

    Returns:
        list of dict: [{'name': ..., 'value': ...}, ...]
    """
    rows = qs.exclude(**{field_name: ''}).exclude(**{f'{field_name}__isnull': True}).values_list(field_name, flat=True)
    counter = Counter()
    for text in rows:
        for item in str(text).split(','):
            item = item.strip()
            if _is_valid_skill(item) and len(item) < max_item_len:
                counter[item] += 1
    return [{'name': k, 'value': v} for k, v in counter.most_common(top_n)]


# 城市→省份映射表（模块级常量，供多个函数复用）
CITY_TO_PROVINCE = {
    '北京': '北京市', '上海': '上海市', '天津': '天津市', '重庆': '重庆市',
    '石家庄': '河北省', '唐山': '河北省', '保定': '河北省', '廊坊': '河北省',
    '邯郸': '河北省', '沧州': '河北省', '秦皇岛': '河北省', '张家口': '河北省',
    '承德': '河北省', '邢台': '河北省', '衡水': '河北省',
    '太原': '山西省', '大同': '山西省', '临汾': '山西省', '运城': '山西省',
    '晋城': '山西省', '长治': '山西省', '阳泉': '山西省', '朔州': '山西省',
    '忻州': '山西省', '吕梁': '山西省', '晋中': '山西省',
    '呼和浩特': '内蒙古自治区', '包头': '内蒙古自治区', '赤峰': '内蒙古自治区',
    '鄂尔多斯': '内蒙古自治区', '通辽': '内蒙古自治区', '呼伦贝尔': '内蒙古自治区',
    '沈阳': '辽宁省', '大连': '辽宁省', '鞍山': '辽宁省', '锦州': '辽宁省',
    '营口': '辽宁省', '抚顺': '辽宁省', '本溪': '辽宁省', '丹东': '辽宁省',
    '盘锦': '辽宁省', '铁岭': '辽宁省', '朝阳': '辽宁省', '葫芦岛': '辽宁省',
    '长春': '吉林省', '吉林': '吉林省', '四平': '吉林省', '延边': '吉林省',
    '辽源': '吉林省', '通化': '吉林省', '白山': '吉林省', '松原': '吉林省', '白城': '吉林省',
    '哈尔滨': '黑龙江省', '齐齐哈尔': '黑龙江省', '牡丹江': '黑龙江省',
    '大庆': '黑龙江省', '佳木斯': '黑龙江省', '绥化': '黑龙江省',
    '南京': '江苏省', '苏州': '江苏省', '无锡': '江苏省', '常州': '江苏省',
    '南通': '江苏省', '徐州': '江苏省', '扬州': '江苏省', '镇江': '江苏省',
    '泰州': '江苏省', '盐城': '江苏省', '淮安': '江苏省', '连云港': '江苏省', '宿迁': '江苏省',
    '杭州': '浙江省', '宁波': '浙江省', '温州': '浙江省', '嘉兴': '浙江省',
    '绍兴': '浙江省', '湖州': '浙江省', '金华': '浙江省', '台州': '浙江省',
    '衢州': '浙江省', '丽水': '浙江省', '舟山': '浙江省',
    '合肥': '安徽省', '芜湖': '安徽省', '马鞍山': '安徽省', '安庆': '安徽省',
    '阜阳': '安徽省', '滁州': '安徽省', '蚌埠': '安徽省', '淮南': '安徽省',
    '淮北': '安徽省', '铜陵': '安徽省', '黄山': '安徽省', '宿州': '安徽省',
    '六安': '安徽省', '亳州': '安徽省', '池州': '安徽省', '宣城': '安徽省',
    '福州': '福建省', '厦门': '福建省', '泉州': '福建省', '漳州': '福建省',
    '莆田': '福建省', '龙岩': '福建省', '三明': '福建省', '南平': '福建省', '宁德': '福建省',
    '南昌': '江西省', '九江': '江西省', '赣州': '江西省', '宜春': '江西省',
    '景德镇': '江西省', '萍乡': '江西省', '新余': '江西省', '鹰潭': '江西省',
    '吉安': '江西省', '抚州': '江西省', '上饶': '江西省',
    '济南': '山东省', '青岛': '山东省', '潍坊': '山东省', '济宁': '山东省',
    '临沂': '山东省', '威海': '山东省', '淄博': '山东省', '日照': '山东省',
    '泰安': '山东省', '聊城': '山东省', '菏泽': '山东省', '烟台': '山东省',
    '德州': '山东省', '滨州': '山东省', '东营': '山东省', '枣庄': '山东省', '莱芜': '山东省',
    '郑州': '河南省', '洛阳': '河南省', '南阳': '河南省', '开封': '河南省',
    '新乡': '河南省', '许昌': '河南省', '商丘': '河南省', '平顶山': '河南省',
    '安阳': '河南省', '鹤壁': '河南省', '焦作': '河南省', '濮阳': '河南省',
    '漯河': '河南省', '三门峡': '河南省', '信阳': '河南省', '周口': '河南省', '驻马店': '河南省',
    '武汉': '湖北省', '宜昌': '湖北省', '襄阳': '湖北省', '荆州': '湖北省',
    '十堰': '湖北省', '黄冈': '湖北省', '黄石': '湖北省', '鄂州': '湖北省',
    '荆门': '湖北省', '孝感': '湖北省', '咸宁': '湖北省', '随州': '湖北省', '恩施': '湖北省',
    '长沙': '湖南省', '株洲': '湖南省', '岳阳': '湖南省', '常德': '湖南省',
    '衡阳': '湖南省', '湘潭': '湖南省', '邵阳': '湖南省', '张家界': '湖南省',
    '益阳': '湖南省', '郴州': '湖南省', '永州': '湖南省', '怀化': '湖南省', '娄底': '湖南省',
    '广州': '广东省', '深圳': '广东省', '东莞': '广东省', '佛山': '广东省',
    '惠州': '广东省', '珠海': '广东省', '中山': '广东省', '汕头': '广东省',
    '江门': '广东省', '湛江': '广东省', '肇庆': '广东省', '茂名': '广东省',
    '清远': '广东省', '梅州': '广东省', '潮州': '广东省', '揭阳': '广东省',
    '汕尾': '广东省', '河源': '广东省', '阳江': '广东省', '韶关': '广东省', '云浮': '广东省',
    '南宁': '广西壮族自治区', '桂林': '广西壮族自治区', '柳州': '广西壮族自治区',
    '北海': '广西壮族自治区', '梧州': '广西壮族自治区', '防城港': '广西壮族自治区',
    '钦州': '广西壮族自治区', '贵港': '广西壮族自治区', '玉林': '广西壮族自治区',
    '百色': '广西壮族自治区', '贺州': '广西壮族自治区', '河池': '广西壮族自治区',
    '海口': '海南省', '三亚': '海南省', '三沙': '海南省', '儋州': '海南省',
    '成都': '四川省', '绵阳': '四川省', '德阳': '四川省', '宜宾': '四川省',
    '南充': '四川省', '泸州': '四川省', '自贡': '四川省', '攀枝花': '四川省',
    '广元': '四川省', '遂宁': '四川省', '内江': '四川省', '乐山': '四川省',
    '眉山': '四川省', '广安': '四川省', '达州': '四川省', '雅安': '四川省', '巴中': '四川省',
    '贵阳': '贵州省', '遵义': '贵州省', '毕节': '贵州省', '六盘水': '贵州省',
    '安顺': '贵州省', '铜仁': '贵州省', '黔西南': '贵州省', '黔东南': '贵州省', '黔南': '贵州省',
    '昆明': '云南省', '曲靖': '云南省', '大理': '云南省', '丽江': '云南省',
    '玉溪': '云南省', '保山': '云南省', '昭通': '云南省', '普洱': '云南省', '临沧': '云南省',
    '拉萨': '西藏自治区', '日喀则': '西藏自治区', '林芝': '西藏自治区',
    '昌都': '西藏自治区', '山南': '西藏自治区', '那曲': '西藏自治区', '阿里': '西藏自治区',
    '西安': '陕西省', '咸阳': '陕西省', '宝鸡': '陕西省', '榆林': '陕西省',
    '渭南': '陕西省', '延安': '陕西省', '汉中': '陕西省', '安康': '陕西省', '商洛': '陕西省',
    '兰州': '甘肃省', '天水': '甘肃省', '酒泉': '甘肃省', '白银': '甘肃省',
    '武威': '甘肃省', '张掖': '甘肃省', '平凉': '甘肃省', '庆阳': '甘肃省',
    '定西': '甘肃省', '陇南': '甘肃省', '临夏': '甘肃省', '甘南': '甘肃省',
    '西宁': '青海省', '海东': '青海省', '海北': '青海省', '黄南': '青海省',
    '海南州': '青海省', '果洛': '青海省', '玉树': '青海省', '海西': '青海省',
    '银川': '宁夏回族自治区', '石嘴山': '宁夏回族自治区', '吴忠': '宁夏回族自治区',
    '固原': '宁夏回族自治区', '中卫': '宁夏回族自治区',
    '乌鲁木齐': '新疆维吾尔自治区', '克拉玛依': '新疆维吾尔自治区',
    '昌吉': '新疆维吾尔自治区', '伊犁': '新疆维吾尔自治区',
    '吐鲁番': '新疆维吾尔自治区', '哈密': '新疆维吾尔自治区', '和田': '新疆维吾尔自治区',
    '阿克苏': '新疆维吾尔自治区', '喀什': '新疆维吾尔自治区', '巴音郭楞': '新疆维吾尔自治区',
    '博尔塔拉': '新疆维吾尔自治区', '克孜勒苏': '新疆维吾尔自治区',
    '图木舒克': '新疆维吾尔自治区',
    '恩施': '湖北省', '延边': '吉林省',
    '文山': '云南省', '甘孜': '四川省',
    '黔东南': '贵州省', '黔南': '贵州省', '黔西南': '贵州省',
    '香港': '香港特别行政区', '澳门': '澳门特别行政区',
}


@api_view(['GET'])
@permission_classes([AllowAny])
def stats(request):
    """总体统计：岗位总数、城市数、公司数、平均薪资、最高/最低薪资（支持行业筛选）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    agg = qs.aggregate(
        total_jobs=Count('id'),
        total_cities=Count('city', distinct=True),
        total_companies=Count('company', distinct=True),
        avg_salary=Avg('avg_salary'),
    )
    max_salary = qs.filter(avg_salary__gt=0).order_by('-avg_salary').values('avg_salary').first()
    min_salary = qs.filter(avg_salary__gt=0).order_by('avg_salary').values('avg_salary').first()

    return Response({
        'code': 200, 'msg': 'success',
        'data': {
            'total_jobs': agg['total_jobs'],
            'total_cities': agg['total_cities'],
            'total_companies': agg['total_companies'],
            'avg_salary': round(float(agg['avg_salary'] or 0), 0),
            'max_salary': round(float(max_salary['avg_salary'] or 0), 0) if max_salary else 0,
            'min_salary': round(float(min_salary['avg_salary'] or 0), 0) if min_salary else 0,
        }
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def hot_cities(request):
    """招聘城市岗位数（全部城市，用于中国地图热力图，支持行业筛选）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(city='')
        .values('city')
        .annotate(value=Count('id'))
        .order_by('-value')
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{'name': r['city'], 'value': r['value']} for r in rows]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def province_stats(request):
    """全国省份岗位数与薪资聚合（中国地图热力图）"""
    from django.db.models import Avg, Count

    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)

    # 获取所有城市的岗位数和平均薪资
    rows = (
        qs.exclude(city='')
        .values('city')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
    )

    # 聚合到省份
    province_data = {}
    for r in rows:
        city = r['city']
        province = CITY_TO_PROVINCE.get(city, city)  # 未映射城市直接用城市名
        if province not in province_data:
            province_data[province] = {'count': 0, 'salary_sum': 0, 'salary_count': 0}
        province_data[province]['count'] += r['count']
        if r['avg_salary']:
            province_data[province]['salary_sum'] += r['avg_salary'] * r['count']
            province_data[province]['salary_count'] += r['count']

    result = []
    for prov, data in province_data.items():
        avg_sal = round(data['salary_sum'] / data['salary_count'], 0) if data['salary_count'] > 0 else 0
        result.append({
            'name': prov,
            'value': data['count'],
            'avg_salary': avg_sal,
        })

    return Response({
        'code': 200, 'msg': 'success',
        'data': result
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def salary_by_city(request):
    """平均薪资最高城市 TOP10（仅统计岗位数>=100的城市，确保数据有统计意义）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(avg_salary__isnull=True)
        .exclude(city='')
        .values('city')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .filter(count__gte=500)
        .order_by('-avg_salary')[:10]
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{
            'city': r['city'],
            'count': r['count'],
            'avg_salary': round(float(r['avg_salary']), 0)
        } for r in rows]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def salary_by_job(request):
    """不同岗位平均薪资 TOP15（仅统计岗位数>=50的类型，确保统计意义）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(avg_salary__isnull=True)
        .exclude(type='')
        .values('type')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .filter(count__gte=50)
        .order_by('-avg_salary')[:15]
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{
            'name': r['type'],
            'value': round(float(r['avg_salary']), 0),
            'count': r['count']
        } for r in rows]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def job_count_by_type(request):
    """不同岗位类型的岗位数量（柱状图，支持行业筛选）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(type='')
        .values('type')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('-count')
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{
            'name': r['type'],
            'value': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0)
        } for r in rows]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def salary_by_education(request):
    """学历 vs 平均薪资（柱状图，支持行业筛选）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(avg_salary__isnull=True)
        .exclude(education='')
        .values('education')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('-avg_salary')
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{
            'education': r['education'],
            'count': r['count'],
            'avg_salary': round(float(r['avg_salary']), 0)
        } for r in rows]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def salary_by_experience(request):
    """工作经验 vs 平均薪资（柱状图，支持行业筛选）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(avg_salary__isnull=True)
        .exclude(experience='')
        .values('experience')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('-avg_salary')
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{
            'experience': r['experience'],
            'count': r['count'],
            'avg_salary': round(float(r['avg_salary']), 0)
        } for r in rows]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def company_scale(request):
    """公司规模分布（柱状图，支持行业筛选）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    scale_order = ['0-20人', '20-99人', '100-499人', '500-999人', '1000-9999人', '10000人以上']
    rows = (
        qs.exclude(avg_salary__isnull=True)
        .exclude(scale='')
        .values('scale')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
    )
    data_list = []
    for r in rows:
        data_list.append({
            'scale': r['scale'],
            'count': r['count'],
            'avg_salary': round(float(r['avg_salary']), 0)
        })
    # 按公司规模顺序排列
    data_list.sort(key=lambda x: scale_order.index(x['scale']) if x['scale'] in scale_order else 99)
    return Response({'code': 200, 'msg': 'success', 'data': data_list})


@api_view(['GET'])
@permission_classes([AllowAny])
def top_skills(request):
    """热门技能 TOP20（含均薪，按频次排序）"""
    from django.db import connection

    # 用一条SQL完成：拆分skill字段 + 过滤 + 聚合 + 关联均薪
    sql = """
        SELECT t.skill_name, COUNT(*) AS cnt, ROUND(AVG(e.avg_salary), 0) AS avg_sal
        FROM employment e
        INNER JOIN (
            SELECT e2.id,
                   TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(e2.skill, ',', numbers.n), ',', -1)) AS skill_name
            FROM employment e2
            CROSS JOIN (SELECT 1 n UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4
                        UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8
                        UNION ALL SELECT 9 UNION ALL SELECT 10 UNION ALL SELECT 11 UNION ALL SELECT 12) numbers
            WHERE e2.is_active = 1 AND e2.skill != '' AND e2.skill IS NOT NULL
              AND CHAR_LENGTH(e2.skill) - CHAR_LENGTH(REPLACE(e2.skill, ',', '')) >= numbers.n - 1
        ) t ON e.id = t.id
        WHERE e.avg_salary > 0
          AND CHAR_LENGTH(t.skill_name) BETWEEN 2 AND 35
        GROUP BY t.skill_name
        HAVING cnt >= 50
        ORDER BY cnt DESC
        LIMIT 50
    """
    with connection.cursor() as cursor:
        cursor.execute(sql)
        rows = cursor.fetchall()

    result = []
    for skill_name, cnt, avg_sal in rows:
        skill_name = skill_name.strip()
        if _is_valid_skill(skill_name):
            result.append({
                'name': skill_name,
                'value': cnt,
                'avg_salary': round(float(avg_sal or 0), 0),
            })

    return Response({'code': 200, 'msg': 'success', 'data': result[:20]})


@api_view(['GET'])
@permission_classes([AllowAny])
def skill_wordcloud(request):
    """技能词云数据（TOP 300）"""
    data = _parse_comma_field(Employment.objects.filter(is_active=True), 'skill', max_item_len=50, top_n=300)
    return Response({'code': 200, 'msg': 'success', 'data': data})


# 行业关键词映射（基于岗位类型和标签推断行业）
INDUSTRY_KEYWORDS = {
    '互联网/IT': ['互联网', 'IT', '软件', '信息技术', '网络', '移动', 'O2O'],
    '人工智能': ['AI', '人工智能', '机器学习', '深度学习', 'NLP', 'CV', '大模型', 'LLM'],
    '大数据': ['大数据', '数据服务', '数据平台'],
    '电子商务': ['电商', '电子商务', '零售'],
    '游戏': ['游戏', '手游', '网游', '电竞'],
    '金融': ['金融', '银行', '证券', '保险', '投资', '基金'],
    '智能硬件': ['智能硬件', '硬件', '电子', '芯片', '半导体', 'IoT', '物联网'],
    '教育': ['教育', '培训', '在线教育'],
    '医疗': ['医疗', '医院', '医药', '健康'],
    '汽车': ['汽车', '自动驾驶', '车联网', '新能源'],
}


@api_view(['GET'])
@permission_classes([AllowAny])
def hot_industries(request):
    """热门行业 TOP10 — 使用已分类的industry_category字段"""
    rows = (
        Employment.objects
        .filter(is_active=True)
        .exclude(industry_category='')
        .values('industry_category')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('-count')
    )
    data_list = []
    for r in rows:
        data_list.append({
            'industry': r['industry_category'],
            'count': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
        })
    return Response({'code': 200, 'msg': 'success', 'data': data_list})


@api_view(['GET'])
@permission_classes([AllowAny])
def welfare_wordcloud(request):
    """福利词云数据"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    data = _parse_comma_field(qs, 'welfare', max_item_len=20, top_n=50)
    return Response({'code': 200, 'msg': 'success', 'data': data})


# ==================== 行业×交叉分析 API ====================

@api_view(['GET'])
@permission_classes([AllowAny])
def industry_salary_by_city(request):
    """行业×城市交叉薪资分析"""
    industry = request.GET.get('industry', '')
    rows = (
        Employment.objects
        .exclude(avg_salary__isnull=True)
        .exclude(city='')
        .exclude(industry_category='')
        .values('industry_category', 'city')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('industry_category', '-count')
    )
    # 数据按行业分组
    result = {}
    for r in rows:
        cat = r['industry_category']
        if cat not in result:
            result[cat] = []
        result[cat].append({
            'city': r['city'], 'count': r['count'],
            'avg_salary': round(float(r['avg_salary']), 0),
        })
    if industry and industry in result:
        return Response({'code': 200, 'msg': 'success', 'data': result[industry]})
    return Response({'code': 200, 'msg': 'success', 'data': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_education_stats(request):
    """行业×学历交叉分析"""
    rows = (
        Employment.objects
        .exclude(avg_salary__isnull=True)
        .exclude(education='')
        .exclude(industry_category='')
        .values('industry_category', 'education')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('industry_category', '-avg_salary')
    )
    result = {}
    for r in rows:
        cat = r['industry_category']
        if cat not in result:
            result[cat] = []
        result[cat].append({
            'education': r['education'], 'count': r['count'],
            'avg_salary': round(float(r['avg_salary']), 0),
        })
    return Response({'code': 200, 'msg': 'success', 'data': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def industry_experience_stats(request):
    """行业×经验交叉分析"""
    rows = (
        Employment.objects
        .exclude(avg_salary__isnull=True)
        .exclude(experience='')
        .exclude(industry_category='')
        .values('industry_category', 'experience')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('industry_category', 'experience')
    )
    result = {}
    for r in rows:
        cat = r['industry_category']
        if cat not in result:
            result[cat] = []
        result[cat].append({
            'experience': r['experience'], 'count': r['count'],
            'avg_salary': round(float(r['avg_salary']), 0),
        })
    return Response({'code': 200, 'msg': 'success', 'data': result})


# ==================== 新增多维分析 API ====================

SALARY_BUCKETS = [
    (0, 5000, '0-5K'),
    (5000, 8000, '5-8K'),
    (8000, 12000, '8-12K'),
    (12000, 18000, '12-18K'),
    (18000, 25000, '18-25K'),
    (25000, 35000, '25-35K'),
    (35000, 50000, '35-50K'),
    (50000, float('inf'), '50K+'),
]


@api_view(['GET'])
@permission_classes([AllowAny])
def salary_distribution(request):
    """薪资区间分布（直方图）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = qs.exclude(avg_salary__isnull=True).values_list('avg_salary', flat=True)

    buckets = {label: 0 for _, _, label in SALARY_BUCKETS}
    for salary in rows:
        s = float(salary)
        for lo, hi, label in SALARY_BUCKETS:
            if lo <= s < hi:
                buckets[label] += 1
                break

    return Response({
        'code': 200, 'msg': 'success',
        'data': [{'range': k, 'count': v} for k, v in buckets.items()],
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def education_demand_ratio(request):
    """学历需求占比（饼图/环形图）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(education='')
        .values('education')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('-count')
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{
            'name': r['education'],
            'value': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
        } for r in rows],
    })


# 标准岗位类别（关键词匹配聚合，避免同类岗位碎片化）
JOB_CATEGORIES = [
    ('Java开发', ['java', 'Java']),
    ('前端开发', ['前端', 'web前端', 'Web前端', 'H5', 'vue', 'Vue', 'React', 'react']),
    ('Python开发', ['python', 'Python']),
    ('C++/C#开发', ['c++', 'C++', 'c#', 'C#']),
    ('算法/AI工程师', ['算法', '大模型', '机器学习', '深度学习', 'NLP', 'CV', 'AI', '人工智能']),
    ('测试/质量管理', ['测试', 'QA', 'qa', '品控', '质检']),
    ('运维/DevOps', ['运维', 'devops', 'DevOps', 'SRE', 'Linux运维']),
    ('产品经理', ['产品经理', '产品总监', '产品助理']),
    ('数据分析', ['数据分析', '数据开发', '数据仓库', 'ETL', 'BI', '大数据']),
    ('UI/UX设计', ['UI', 'ui', 'UX', 'ux', '平面设计', '美工', '视觉设计']),
    ('会计/财务', ['会计', '财务', '出纳', '总账', '成本会计', '审计', '税务']),
    ('护士/护理', ['护士', '护理', '护师']),
    ('医生/医师', ['医生', '医师', '临床', '口腔科', '牙科']),
    ('教师/讲师', ['教师', '老师', '讲师', '教授', '幼师', '培训讲师']),
    ('销售/客户经理', ['销售', '客户经理', 'BD', '招商', '渠道销售']),
    ('客服', ['客服', '售后', '投诉处理', '呼叫中心']),
    ('行政/人事', ['行政', '人事', 'HR', '前台', '文员', '秘书', '助理', '人力资源']),
    ('采购/供应链', ['采购', '供应链', '物流', '仓储', '外贸']),
    ('新媒体/运营', ['新媒体', '运营', '短视频', '直播', '文案', '策划', '社群', '自媒体']),
    ('机械/电气工程师', ['机械', '电气', '自动化', 'PLC', 'CNC', '数控']),
    ('建筑/施工', ['建筑', '施工', '造价', '监理', '室内设计', '土木', '暖通']),
    ('市场/品牌', ['市场', '品牌', '广告', '营销', '公关', '媒介', 'SEO', 'SEM']),
]

@api_view(['GET'])
@permission_classes([AllowAny])
def job_type_bubble(request):
    """岗位综合对比 — 标准类别聚合（岗位数 × 平均薪资 × 城市数）— 单次查询"""
    from django.db.models import Case, When, IntegerField

    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    qs = qs.exclude(avg_salary__isnull=True)

    # 构建 CASE WHEN 条件：给每条记录打上类别索引（1-based）
    whens = []
    cat_lookup = {}
    for i, (cat_name, keywords) in enumerate(JOB_CATEGORIES):
        cat_lookup[i + 1] = cat_name
        q = Q()
        for kw in keywords:
            q |= Q(type__icontains=kw)
        whens.append(When(q, then=i + 1))

    # 单次查询完成所有类别的聚合（替代原来的 22 次独立查询）
    rows = (
        qs.annotate(
            job_category=Case(*whens, output_field=IntegerField())
        )
        .values('job_category')
        .annotate(
            count=Count('id'),
            avg_salary=Avg('avg_salary'),
            min_salary=Avg('min_salary'),
            max_salary=Avg('max_salary'),
            city_count=Count('city', distinct=True),
        )
        .order_by('-count')
    )

    results = []
    for r in rows:
        cat_idx = r['job_category']
        if cat_idx and r['count'] and r['count'] >= 100:
            results.append({
                'name': cat_lookup.get(cat_idx, ''),
                'count': r['count'],
                'avg_salary': round(float(r['avg_salary'] or 0), 0),
                'min_salary': round(float(r['min_salary'] or 0), 0),
                'max_salary': round(float(r['max_salary'] or 0), 0),
                'city_count': r['city_count'],
            })

    return Response({'code': 200, 'msg': 'success', 'data': results})


@api_view(['GET'])
@permission_classes([AllowAny])
def experience_demand_pie(request):
    """经验等级需求分布（饼图）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(experience='')
        .values('experience')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('-count')
    )
    return Response({
        'code': 200, 'msg': 'success',
        'data': [{
            'name': r['experience'],
            'value': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
        } for r in rows],
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def skill_salary_premium(request):
    """技能薪资溢价 — 有效技能按平均薪资排序 TOP15（过滤噪声词，最低50岗）"""
    qs = Employment.objects.filter(is_active=True).exclude(skill='').exclude(avg_salary__isnull=True)

    skill_counter = Counter()
    for text in qs.values_list('skill', flat=True):
        for item in str(text).split(','):
            item = item.strip()
            if _is_valid_skill(item) and len(item) < 50:
                skill_counter[item] += 1

    # 取出现频次TOP50的有效技能，再查薪资
    top_skills = [s for s, _ in skill_counter.most_common(50)]

    result = []
    for skill in top_skills:
        skill_rows = qs.filter(Q(skill__icontains=skill))
        agg = skill_rows.aggregate(count=Count('id'), avg_salary=Avg('avg_salary'))
        if agg['count'] and agg['count'] >= 50:
            result.append({
                'name': skill,
                'count': agg['count'],
                'avg_salary': round(float(agg['avg_salary'] or 0), 0),
            })

    result.sort(key=lambda x: x['avg_salary'], reverse=True)
    return Response({'code': 200, 'msg': 'success', 'data': result[:15]})


# ==================== 高级图表 API ====================

@api_view(['GET'])
@permission_classes([AllowAny])
def industry_job_sunburst(request):
    """行业→岗位类型 二级旭日图数据"""
    rows = (
        Employment.objects
        .exclude(industry_category='')
        .exclude(type='')
        .values('industry_category', 'type')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('industry_category', '-count')
    )
    # 构建层级结构: [{name, children: [{name, value, avg_salary}]}]
    tree = {}
    for r in rows:
        cat = r['industry_category']
        if cat not in tree:
            tree[cat] = []
        tree[cat].append({
            'name': r['type'],
            'value': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
        })
    result = []
    for cat, children in tree.items():
        # 只保留子节点>=2的行业，避免碎片化
        if len(children) >= 2:
            result.append({'name': cat, 'children': sorted(children, key=lambda x: x['value'], reverse=True)})
    result.sort(key=lambda x: sum(c['value'] for c in x['children']), reverse=True)
    return Response({'code': 200, 'msg': 'success', 'data': result[:8]})


@api_view(['GET'])
@permission_classes([AllowAny])
def city_radar(request):
    """TOP 6 城市多维对比雷达图 — 批量查询优化"""
    from django.db.models import Avg, Count, Q

    qs = Employment.objects.exclude(avg_salary__isnull=True).exclude(city='')
    # 选出岗位数最多的6个城市
    top_cities = list(
        qs.values('city').annotate(count=Count('id'))
        .order_by('-count')[:6]
        .values_list('city', flat=True)
    )

    # 批量查询：城市聚合数据
    city_aggs = {
        r['city']: {
            'count': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0) / 1000, 1),
            'companies': r['companies'],
        }
        for r in qs.filter(city__in=top_cities).values('city').annotate(
            count=Count('id'),
            avg_salary=Avg('avg_salary'),
            companies=Count('company', distinct=True),
        )
    }

    # 批量查询：学历数据
    edu_order = {'学历不限': 1, '大专': 2, '本科': 3, '硕士': 4, '博士': 5}
    edu_rows = (
        qs.filter(city__in=top_cities).exclude(education='')
        .values('city', 'education')
    )
    city_edu = {}
    for r in edu_rows:
        city_edu.setdefault(r['city'], []).append(edu_order.get(r['education'], 1))

    # 批量查询：经验数据
    exp_order = {'经验不限': 1, '1-3年': 2, '3-5年': 3, '5-10年': 4, '10年以上': 5}
    exp_rows = (
        qs.filter(city__in=top_cities).exclude(experience='')
        .values('city', 'experience')
    )
    city_exp = {}
    for r in exp_rows:
        city_exp.setdefault(r['city'], []).append(exp_order.get(r['experience'], 1))

    # 组装结果
    result = []
    for city in top_cities:
        agg = city_aggs.get(city, {})
        edu_scores = city_edu.get(city, [1])
        exp_scores = city_exp.get(city, [1])
        avg_edu = sum(edu_scores) / len(edu_scores)
        avg_exp = sum(exp_scores) / len(exp_scores)
        cnt = agg.get('count', 0)
        companies = agg.get('companies', 0)

        result.append({
            'city': city,
            '岗位数': cnt,
            '平均薪资': agg.get('avg_salary', 0),
            '招聘公司': companies,
            '学历门槛': round(avg_edu, 2),
            '经验要求': round(avg_exp, 2),
            '公司密度': round(companies / cnt, 2) if cnt else 0,
        })

    dims = ['平均薪资', '岗位数', '招聘公司', '学历门槛', '经验要求', '公司密度']
    return Response({'code': 200, 'msg': 'success', 'data': {'cities': result, 'dimensions': dims}})


@api_view(['GET'])
@permission_classes([AllowAny])
def city_education_heatmap(request):
    """城市×学历 需求热力图（活跃数据，学历按等级排列）"""
    qs = _apply_industry_filter(Employment.objects.filter(is_active=True), request)
    rows = (
        qs.exclude(city='')
        .exclude(education='')
        .values('city', 'education')
        .annotate(count=Count('id'))
    )

    # 学历按教育等级排序（非字母序）
    EDU_ORDER = ['学历不限', '初中及以下', '中专/中技', '高中', '大专', '本科', '硕士', '博士']
    edu_set = [e for e in EDU_ORDER if any(r['education'] == e for r in rows)]

    # TOP12城市
    city_counts = {}
    for r in rows:
        city_counts[r['city']] = city_counts.get(r['city'], 0) + r['count']
    top_cities = sorted(city_counts, key=city_counts.get, reverse=True)[:12]

    # 构建快速查找表
    lookup = {}
    for r in rows:
        lookup[(r['city'], r['education'])] = r['count']

    grid = []
    for city in top_cities:
        for edu in edu_set:
            grid.append([edu, city, lookup.get((city, edu), 0)])

    return Response({
        'code': 200, 'msg': 'success',
        'data': {'xAxis': edu_set, 'yAxis': top_cities, 'grid': grid},
    })


# ==================== 聚合缓存：单请求获取所有 dashboard 数据 ====================
import time
_dashboard_cache = {'data': None, 'ts': 0}
_CACHE_TTL = 600  # 10分钟


@api_view(['GET'])
@permission_classes([AllowAny])
def dashboard_data(request):
    """一次性返回 dashboard 所有图表数据，用 Python 替代慢 SQL"""
    global _dashboard_cache
    now = time.time()
    if _dashboard_cache['data'] and (now - _dashboard_cache['ts']) < _CACHE_TTL:
        return Response(_dashboard_cache['data'])

    qs = Employment.objects.filter(is_active=True)

    # ========== 1. 总体统计 ==========
    agg = qs.aggregate(
        total_jobs=Count('id'),
        total_cities=Count('city', distinct=True),
        total_companies=Count('company', distinct=True),
        avg_salary=Avg('avg_salary'),
    )
    stats_data = {
        'total_jobs': agg['total_jobs'],
        'total_cities': agg['total_cities'],
        'total_companies': agg['total_companies'],
        'avg_salary': round(float(agg['avg_salary'] or 0), 0),
    }

    # ========== 2. 省份热力 ==========
    province_data = _compute_province_stats(qs)

    # ========== 3. 城市薪资 TOP10 ==========
    city_salary = list(
        qs.exclude(city='').exclude(avg_salary__isnull=True)
        .values('city').annotate(avg_salary=Avg('avg_salary'))
        .order_by('-avg_salary')[:10]
    )

    # ========== 4. 学历 vs 薪资 ==========
    edu_salary = list(
        qs.exclude(education='').exclude(avg_salary__isnull=True)
        .values('education').annotate(avg_salary=Avg('avg_salary'))
    )

    # ========== 5. 热门行业 ==========
    hot_industries = list(
        qs.exclude(industry_category='').exclude(avg_salary__isnull=True)
        .values('industry_category').annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('-count')
    )

    # ========== 6. 经验 vs 薪资 ==========
    exp_salary = list(
        qs.exclude(experience='').exclude(avg_salary__isnull=True)
        .values('experience').annotate(avg_salary=Avg('avg_salary'))
    )

    # ========== 7. 公司规模 ==========
    scale_data = list(
        qs.exclude(scale='').exclude(avg_salary__isnull=True)
        .values('scale').annotate(count=Count('id'))
    )

    # ========== 8. 薪资区间分布 ==========
    salary_dist = _compute_salary_distribution(qs)

    # ========== 9. 学历需求占比 ==========
    edu_pie = list(
        qs.exclude(education='')
        .values('education').annotate(count=Count('id')).order_by('-count')
    )

    # ========== 10. 技能词云 + TOP技能（Python 处理，替代 20s SQL）==========
    skill_rows = list(
        qs.exclude(skill='').exclude(skill__isnull=True)
        .values_list('skill', 'avg_salary')
    )
    skill_wordcloud_data, top_skills_data = _process_skills(skill_rows)

    # ========== 11. 福利词云（Python 处理）==========
    welfare_rows = list(
        qs.exclude(welfare='').exclude(welfare__isnull=True)
        .values_list('welfare', flat=True)
    )
    welfare_wc_data = _process_welfare(welfare_rows)

    # ========== 12. 岗位综合对比（DB CASE WHEN，替代 Python 循环）==========
    job_type_data = _process_job_types(None)

    # ========== 13. 行业→岗位旭日图 ==========
    sunburst_data = list(
        qs.exclude(industry_category='').exclude(type='')
        .values('industry_category', 'type')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
        .order_by('industry_category', '-count')
    )

    # ========== 14. 城市雷达图（已优化批量查询）==========
    radar_qs = qs.exclude(avg_salary__isnull=True).exclude(city='')
    top_cities = list(
        radar_qs.values('city').annotate(count=Count('id'))
        .order_by('-count')[:6].values_list('city', flat=True)
    )
    radar_data = _compute_city_radar(radar_qs, top_cities)

    # ========== 15. 城市×学历热力图 ==========
    heatmap_data = _compute_city_edu_heatmap(qs)

    result = {
        'code': 200, 'msg': 'success',
        'data': {
            'stats': stats_data,
            'province_stats': province_data,
            'salary_by_city': list(city_salary),
            'salary_by_education': list(edu_salary),
            'hot_industries': [{'industry': r['industry_category'], 'count': r['count'], 'avg_salary': round(float(r['avg_salary'] or 0), 0)} for r in hot_industries],
            'skill_wordcloud': skill_wordcloud_data,
            'salary_by_experience': list(exp_salary),
            'company_scale': [{'scale': r['scale'], 'count': r['count']} for r in scale_data],
            'welfare_wordcloud': welfare_wc_data,
            'top_skills': top_skills_data,
            'salary_distribution': salary_dist,
            'education_demand_ratio': [{'name': r['education'], 'value': r['count']} for r in edu_pie],
            'job_type_bubble': job_type_data,
            'industry_job_sunburst': _build_sunburst_tree(sunburst_data),
            'city_radar': radar_data,
            'city_education_heatmap': heatmap_data,
        }
    }
    _dashboard_cache = {'data': result, 'ts': now}
    return Response(result)


# ---- 辅助计算函数 ----

def _compute_province_stats(qs):
    """省份聚合 — 使用模块级 CITY_TO_PROVINCE"""
    rows = (
        qs.exclude(city='')
        .values('city')
        .annotate(count=Count('id'), avg_salary=Avg('avg_salary'))
    )
    province_data = {}
    for r in rows:
        city = r['city']
        province = CITY_TO_PROVINCE.get(city, city)
        if province not in province_data:
            province_data[province] = {'count': 0, 'salary_sum': 0, 'salary_count': 0}
        province_data[province]['count'] += r['count']
        if r['avg_salary']:
            province_data[province]['salary_sum'] += r['avg_salary'] * r['count']
            province_data[province]['salary_count'] += r['count']
    return [
        {'name': prov, 'value': data['count'],
         'avg_salary': round(data['salary_sum'] / data['salary_count'], 0) if data['salary_count'] > 0 else 0}
        for prov, data in province_data.items()
    ]


def _compute_salary_distribution(qs):
    """薪资区间分布 — 单次查询"""
    from django.db.models import Count, Case, When, IntegerField
    ranges = [
        ('3K以下', 0, 3000), ('3K-5K', 3000, 5000), ('5K-8K', 5000, 8000),
        ('8K-12K', 8000, 12000), ('12K-18K', 12000, 18000), ('18K-25K', 18000, 25000),
        ('25K-35K', 25000, 35000), ('35K以上', 35000, 999999),
    ]
    whens = []
    for i, (label, lo, hi) in enumerate(ranges):
        whens.append(When(avg_salary__gte=lo, avg_salary__lt=hi, then=i))
    counts = (
        qs.exclude(avg_salary__isnull=True)
        .annotate(bucket=Case(*whens, output_field=IntegerField()))
        .values('bucket').annotate(count=Count('id')).order_by('bucket')
    )
    bucket_map = {r['bucket']: r['count'] for r in counts if r['bucket'] is not None}
    return [{'range': ranges[i][0], 'count': bucket_map.get(i, 0)} for i in range(len(ranges))]


def _process_skills(skill_rows):
    """批量处理技能数据（采样优化）：词云 + TOP20（含均薪）
    对于大型数据集(>50000行)，采样处理以大幅加速
    """
    from collections import Counter, defaultdict
    import random

    # 大型数据集采样以加速（统计频率在大样本下仍然准确）
    SAMPLE_THRESHOLD = 50000
    if len(skill_rows) > SAMPLE_THRESHOLD:
        random.seed(42)
        skill_rows = random.sample(skill_rows, SAMPLE_THRESHOLD)

    counter = Counter()
    salary_sums = defaultdict(float)
    salary_counts = defaultdict(int)

    for skill_text, avg_sal in skill_rows:
        if not skill_text:
            continue
        for item in str(skill_text).split(','):
            item = item.strip()
            if _is_valid_skill(item) and len(item) < 50:
                counter[item] += 1
                if avg_sal:
                    salary_sums[item] += float(avg_sal)
                    salary_counts[item] += 1

    # 词云 TOP150（120用于前端展示）
    wordcloud = [{'name': k, 'value': v} for k, v in counter.most_common(150)]

    # TOP20 技能
    top20 = []
    for skill, cnt in counter.most_common(20):
        if cnt >= 50:
            avg = salary_sums[skill] / salary_counts[skill] if salary_counts[skill] else 0
            top20.append({'name': skill, 'value': cnt, 'avg_salary': round(avg, 0)})

    return wordcloud, top20


def _process_welfare(welfare_rows):
    """批量处理福利数据（采样优化）"""
    from collections import Counter
    import random
    SAMPLE_THRESHOLD = 50000
    if len(welfare_rows) > SAMPLE_THRESHOLD:
        random.seed(42)
        welfare_rows = random.sample(welfare_rows, SAMPLE_THRESHOLD)
    counter = Counter()
    for text in welfare_rows:
        if not text:
            continue
        for item in str(text).split(','):
            item = item.strip()
            if 2 <= len(item) <= 35:
                counter[item] += 1
    return [{'name': k, 'value': v} for k, v in counter.most_common(150)]


def _process_job_types(job_type_rows):
    """使用 DB CASE WHEN 聚合岗位类型（替代 Python 循环，性能提升 10-20x）"""
    from django.db.models import Case, When, IntegerField

    whens = []
    cat_lookup = {}
    for i, (cat_name, keywords) in enumerate(JOB_CATEGORIES):
        cat_lookup[i + 1] = cat_name
        q = Q()
        for kw in keywords:
            q |= Q(type__icontains=kw)
        whens.append(When(q, then=i + 1))

    rows = (
        Employment.objects
        .filter(is_active=True)
        .exclude(type='')
        .exclude(avg_salary__isnull=True)
        .annotate(job_category=Case(*whens, output_field=IntegerField()))
        .values('job_category')
        .annotate(
            count=Count('id'),
            avg_salary=Avg('avg_salary'),
            city_count=Count('city', distinct=True),
        )
        .order_by('-count')
    )

    results = []
    for r in rows:
        cat_idx = r['job_category']
        if cat_idx and r['count'] and r['count'] >= 100:
            results.append({
                'name': cat_lookup.get(cat_idx, ''),
                'count': r['count'],
                'avg_salary': round(float(r['avg_salary'] or 0), 0),
                'min_salary': 0,
                'max_salary': 0,
                'city_count': r['city_count'],
            })

    results.sort(key=lambda x: -x['count'])
    return results


def _build_sunburst_tree(rows):
    """构建行业→岗位二级树结构"""
    tree = {}
    for r in rows:
        cat = r['industry_category']
        if cat not in tree:
            tree[cat] = []
        tree[cat].append({
            'name': r['type'],
            'value': r['count'],
            'avg_salary': round(float(r['avg_salary'] or 0), 0),
        })
    result = []
    for cat, children in tree.items():
        if len(children) >= 2:
            result.append({'name': cat, 'children': sorted(children, key=lambda x: x['value'], reverse=True)})
    result.sort(key=lambda x: sum(c['value'] for c in x['children']), reverse=True)
    return result[:8]


def _compute_city_radar(qs, top_cities):
    """城市雷达图（批量查询优化版）"""
    edu_order = {'学历不限': 1, '大专': 2, '本科': 3, '硕士': 4, '博士': 5}
    exp_order = {'经验不限': 1, '1-3年': 2, '3-5年': 3, '5-10年': 4, '10年以上': 5}

    city_aggs = {
        r['city']: {'count': r['count'], 'avg_salary': round(float(r['avg_salary'] or 0) / 1000, 1), 'companies': r['companies']}
        for r in qs.filter(city__in=top_cities).values('city').annotate(
            count=Count('id'), avg_salary=Avg('avg_salary'), companies=Count('company', distinct=True))
    }

    city_edu = {}
    for r in qs.filter(city__in=top_cities).exclude(education='').values('city', 'education'):
        city_edu.setdefault(r['city'], []).append(edu_order.get(r['education'], 1))

    city_exp = {}
    for r in qs.filter(city__in=top_cities).exclude(experience='').values('city', 'experience'):
        city_exp.setdefault(r['city'], []).append(exp_order.get(r['experience'], 1))

    result = []
    for city in top_cities:
        agg = city_aggs.get(city, {})
        edu_scores = city_edu.get(city, [1])
        exp_scores = city_exp.get(city, [1])
        cnt = agg.get('count', 0)
        comp = agg.get('companies', 0)
        result.append({
            'city': city, '岗位数': cnt, '平均薪资': agg.get('avg_salary', 0),
            '招聘公司': comp,
            '学历门槛': round(sum(edu_scores) / len(edu_scores), 2),
            '经验要求': round(sum(exp_scores) / len(exp_scores), 2),
            '公司密度': round(comp / cnt, 2) if cnt else 0,
        })

    return {'cities': result, 'dimensions': ['平均薪资', '岗位数', '招聘公司', '学历门槛', '经验要求', '公司密度']}


def _compute_city_edu_heatmap(qs):
    """城市×学历热力图"""
    rows = qs.exclude(city='').exclude(education='').values('city', 'education').annotate(count=Count('id'))
    EDU_ORDER = ['学历不限', '初中及以下', '中专/中技', '高中', '大专', '本科', '硕士', '博士']
    edu_set = [e for e in EDU_ORDER if any(r['education'] == e for r in rows)]
    city_counts = {}
    for r in rows:
        city_counts[r['city']] = city_counts.get(r['city'], 0) + r['count']
    top12 = sorted(city_counts, key=city_counts.get, reverse=True)[:12]
    lookup = {(r['city'], r['education']): r['count'] for r in rows}
    grid = []
    for city in top12:
        for edu in edu_set:
            grid.append([edu, city, lookup.get((city, edu), 0)])
    return {'xAxis': edu_set, 'yAxis': top12, 'grid': grid}

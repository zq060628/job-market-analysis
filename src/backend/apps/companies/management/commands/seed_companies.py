"""
种子数据管理命令 — 导入各行业中上及头部企业信息
运行: python manage.py seed_companies
"""
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from apps.companies.models import Company
import os

COMPANIES_DATA = [
    # ==================== 互联网/科技 ====================
    {
        'name': '阿里巴巴集团', 'slug': 'alibaba', 'short_name': 'Alibaba',
        'industry': '互联网/科技',
        'description': '阿里巴巴集团是全球领先的电子商务和科技公司，由马云于1999年在杭州创立。业务涵盖淘宝、天猫等电商平台，阿里云（亚太第一的云计算服务商），菜鸟物流，以及蚂蚁集团等金融科技服务。阿里巴巴构建了完整的数字经济体，覆盖零售、支付、物流、云计算、数字娱乐等多个领域，是港股和美股双重上市的中国科技巨头，2024财年营收超9000亿元人民币。',
        'founded_year': 1999, 'headquarters': '杭州', 'employee_count': '约200,000人',
        'is_listed': True, 'stock_code': 'BABA / 9988.HK', 'stock_market': 'NYSE / 港交所',
        'website': 'https://www.alibaba.com',
        'tags': ['世界500强', '行业龙头', '互联网巨头', '港股上市', '美股上市'], 'sort_order': 100,
    },
    {
        'name': '腾讯控股', 'slug': 'tencent', 'short_name': 'Tencent',
        'industry': '互联网/科技',
        'description': '腾讯控股是中国最大的互联网综合服务提供商之一，由马化腾等于1998年在深圳创立。核心产品包括微信/WeChat（月活超13亿）和QQ，业务覆盖社交通信、网络游戏（全球最大游戏公司）、数字内容、金融科技（微信支付）、企业服务（腾讯云）和人工智能。腾讯以强大的产品能力和生态投资著称，投资版图涵盖拼多多、美团、京东、特斯拉等数百家企业。',
        'founded_year': 1998, 'headquarters': '深圳', 'employee_count': '约100,000人',
        'is_listed': True, 'stock_code': '0700.HK', 'stock_market': '港交所',
        'website': 'https://www.tencent.com',
        'tags': ['世界500强', '行业龙头', '互联网巨头', '港股上市'], 'sort_order': 100,
    },
    {
        'name': '字节跳动', 'slug': 'bytedance', 'short_name': 'ByteDance',
        'industry': '互联网/科技',
        'description': '字节跳动是全球领先的移动互联网科技公司，由张一鸣于2012年在北京创立。旗下拥有抖音、TikTok（全球月活超15亿）、今日头条、飞书、火山引擎等知名产品。字节跳动凭借领先的推荐算法和AI技术，在全球内容分发和社交媒体领域取得了巨大成功，估值超2000亿美元，是全球估值最高的未上市科技公司之一。',
        'founded_year': 2012, 'headquarters': '北京', 'employee_count': '约150,000人',
        'is_listed': False, 'stock_code': '', 'stock_market': '',
        'website': 'https://www.bytedance.com',
        'tags': ['独角兽', '行业龙头', '互联网巨头', '未上市'], 'sort_order': 95,
    },
    {
        'name': '百度', 'slug': 'baidu', 'short_name': 'Baidu',
        'industry': '互联网/科技',
        'description': '百度是中国领先的互联网科技公司，由李彦宏于2000年在北京创立。以搜索引擎起家，百度在AI领域深耕多年，推出了文心一言大语言模型和百度智能云。旗下拥有百度搜索、百度地图、百度Apollo（全球领先的自动驾驶开放平台）、小度智能助手等核心产品。百度是中国最早全面拥抱AI转型的互联网企业，在自然语言处理和自动驾驶领域处于行业领先地位。',
        'founded_year': 2000, 'headquarters': '北京', 'employee_count': '约40,000人',
        'is_listed': True, 'stock_code': 'BIDU / 9888.HK', 'stock_market': 'NASDAQ / 港交所',
        'website': 'https://www.baidu.com',
        'tags': ['互联网巨头', 'AI领先', '美股上市', '港股上市'], 'sort_order': 90,
    },
    {
        'name': '京东集团', 'slug': 'jd', 'short_name': 'JD.com',
        'industry': '互联网/科技',
        'description': '京东集团是中国领先的技术驱动型电商公司，由刘强东于1998年在北京创立。京东以自营电商和自建物流为核心竞争力，旗下京东物流是中国最大的自营物流网络之一。业务涵盖零售、物流、健康、保险等领域。京东以正品行货和高效物流服务著称，拥有超过6亿活跃用户，2024年营收超万亿元人民币。',
        'founded_year': 1998, 'headquarters': '北京', 'employee_count': '约400,000人',
        'is_listed': True, 'stock_code': 'JD / 9618.HK', 'stock_market': 'NASDAQ / 港交所',
        'website': 'https://www.jd.com',
        'tags': ['世界500强', '行业龙头', '互联网巨头', '港股上市', '美股上市'], 'sort_order': 90,
    },
    {
        'name': '美团', 'slug': 'meituan', 'short_name': 'Meituan',
        'industry': '互联网/科技',
        'description': '美团是中国领先的生活服务电子商务平台，由王兴于2010年在北京创立。业务涵盖外卖配送、到店餐饮、酒店旅游、社区团购、出行服务等。美团以强大的地推能力和高效的配送体系著称，连接数亿消费者与数百万商家，是本地生活服务领域的绝对领导者，2024年营收超3000亿元。',
        'founded_year': 2010, 'headquarters': '北京', 'employee_count': '约100,000人',
        'is_listed': True, 'stock_code': '3690.HK', 'stock_market': '港交所',
        'website': 'https://www.meituan.com',
        'tags': ['互联网巨头', '行业龙头', '港股上市'], 'sort_order': 85,
    },
    {
        'name': '拼多多', 'slug': 'pinduoduo', 'short_name': 'Pinduoduo',
        'industry': '互联网/科技',
        'description': '拼多多是中国领先的社交电商平台，由黄峥于2015年在上海创立。通过创新的"社交+拼团"模式迅速崛起，旗下Temu在全球市场高速扩张。拼多多以极致性价比和农产品上行战略著称，年活跃买家超9亿。近年来其海外业务Temu成为全球电商增长最快的力量之一，在北美、欧洲等市场快速增长。',
        'founded_year': 2015, 'headquarters': '上海', 'employee_count': '约17,000人',
        'is_listed': True, 'stock_code': 'PDD', 'stock_market': 'NASDAQ',
        'website': 'https://www.pinduoduo.com',
        'tags': ['互联网巨头', '电商平台', '美股上市', '高增长'], 'sort_order': 85,
    },
    {
        'name': '网易', 'slug': 'netease', 'short_name': 'NetEase',
        'industry': '互联网/科技',
        'description': '网易是中国领先的互联网技术公司，由丁磊于1997年在广州创立。业务涵盖在线游戏（《梦幻西游》《蛋仔派对》等）、音乐（网易云音乐）、教育（网易有道）和电商（网易严选）。网易以产品品质和创新精神著称，游戏业务长期位居全球前列，网易云音乐拥有超2亿用户。',
        'founded_year': 1997, 'headquarters': '广州', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': 'NTES / 9999.HK', 'stock_market': 'NASDAQ / 港交所',
        'website': 'https://www.netease.com',
        'tags': ['互联网巨头', '游戏龙头', '港股上市', '美股上市'], 'sort_order': 80,
    },
    {
        'name': '小米集团', 'slug': 'xiaomi', 'short_name': 'Xiaomi',
        'industry': '互联网/科技',
        'description': '小米集团是中国领先的消费电子及智能制造公司，由雷军等于2010年在北京创立。以智能手机为核心，构建了全球最大的消费IoT平台（连接设备超7亿台），业务涵盖手机、智能家居、可穿戴设备、互联网服务，并正式进军智能电动汽车领域（小米SU7）。小米以"感动人心、价格厚道"为理念，在全球100多个市场销售产品。',
        'founded_year': 2010, 'headquarters': '北京', 'employee_count': '约35,000人',
        'is_listed': True, 'stock_code': '1810.HK', 'stock_market': '港交所',
        'website': 'https://www.mi.com',
        'tags': ['世界500强', '消费电子', '智能汽车', '港股上市', 'IoT'], 'sort_order': 85,
    },
    {
        'name': '华为技术有限公司', 'slug': 'huawei', 'short_name': 'Huawei',
        'industry': '互联网/科技',
        'description': '华为是全球领先的信息与通信技术（ICT）解决方案供应商，由任正非于1987年在深圳创立。业务涵盖电信网络、IT、智能终端（手机、平板、PC）和云服务。华为在5G技术领域拥有大量核心专利，是全球最大的通信设备制造商。尽管面临国际制裁，华为坚持自主研发（麒麟芯片、鸿蒙操作系统、昇腾AI芯片），持续引领中国科技创新。',
        'founded_year': 1987, 'headquarters': '深圳', 'employee_count': '约207,000人',
        'is_listed': False, 'stock_code': '', 'stock_market': '',
        'website': 'https://www.huawei.com',
        'tags': ['世界500强', '行业龙头', '5G领导者', '未上市', '自研芯片'], 'sort_order': 100,
    },

    # ==================== 金融 ====================
    {
        'name': '中国工商银行', 'slug': 'icbc', 'short_name': 'ICBC',
        'industry': '金融',
        'description': '中国工商银行（ICBC）是中国最大的商业银行，也是全球资产规模最大的银行之一，成立于1984年。拥有庞大的客户基础（超7亿个人客户）和广泛的服务网络，业务涵盖公司金融、个人金融、资产管理、投资银行等。工商银行连续多年位居全球银行1000强榜首，是A股和港股双重上市的金融旗舰企业。',
        'founded_year': 1984, 'headquarters': '北京', 'employee_count': '约400,000人',
        'is_listed': True, 'stock_code': '601398.SH / 1398.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.icbc.com.cn',
        'tags': ['世界500强', '行业龙头', 'A股上市', '港股上市', '央企'], 'sort_order': 95,
    },
    {
        'name': '中国平安', 'slug': 'pingan', 'short_name': 'Ping An',
        'industry': '金融',
        'description': '中国平安是中国最大的综合金融服务集团，由马明哲于1988年在深圳创立。业务涵盖保险（寿险、产险）、银行、资产管理、金融科技（陆金所）和医疗健康（平安好医生）。平安以科技创新驱动发展，在AI、区块链、云计算领域拥有大量专利。公司连续多年入选世界500强，是中国市值最高的保险公司。',
        'founded_year': 1988, 'headquarters': '深圳', 'employee_count': '约350,000人',
        'is_listed': True, 'stock_code': '601318.SH / 2318.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.pingan.com',
        'tags': ['世界500强', '行业龙头', 'A股上市', '港股上市', '金融科技'], 'sort_order': 95,
    },
    {
        'name': '招商银行', 'slug': 'cmb', 'short_name': 'CMB',
        'industry': '金融',
        'description': '招商银行是中国领先的股份制商业银行，成立于1987年，总部位于深圳。以零售银行和金融科技著称，"招商银行"和"掌上生活"两大App月活超1亿。招行以优质的客户服务和科技创新能力在业内享有盛誉，是中国零售银行的标杆企业，其信用卡业务和个人财富管理业务长期位居行业前列。',
        'founded_year': 1987, 'headquarters': '深圳', 'employee_count': '约100,000人',
        'is_listed': True, 'stock_code': '600036.SH / 3968.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.cmbchina.com',
        'tags': ['行业龙头', '零售银行', 'A股上市', '港股上市'], 'sort_order': 85,
    },
    {
        'name': '蚂蚁集团', 'slug': 'antgroup', 'short_name': 'Ant Group',
        'industry': '金融',
        'description': '蚂蚁集团是中国最大的金融科技公司，起源于2004年成立的支付宝。旗下拥有支付宝（超10亿用户）、余额宝、花呗、借呗、芝麻信用等国民级金融产品。蚂蚁集团以科技驱动普惠金融，在移动支付、数字信贷、保险科技和区块链领域处于全球领先地位。2020年IPO暂停后持续推进合规整改，是未上市金融科技超级独角兽。',
        'founded_year': 2014, 'headquarters': '杭州', 'employee_count': '约25,000人',
        'is_listed': False, 'stock_code': '', 'stock_market': '',
        'website': 'https://www.antgroup.com',
        'tags': ['独角兽', '金融科技', '行业龙头', '未上市', '移动支付'], 'sort_order': 90,
    },
    {
        'name': '中信证券', 'slug': 'citic-securities', 'short_name': 'CITIC Securities',
        'industry': '金融',
        'description': '中信证券是中国最大的综合性证券公司，成立于1995年，总部位于深圳。业务涵盖投资银行（IPO、并购）、经纪业务、资产管理、固定收益、研究等领域。中信证券在A股IPO承销、债券发行等投行业务市场份额长期排名第一，是中国资本市场最核心的中介机构之一，被誉为"券商一哥"。',
        'founded_year': 1995, 'headquarters': '深圳', 'employee_count': '约20,000人',
        'is_listed': True, 'stock_code': '600030.SH / 6030.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.citics.com',
        'tags': ['行业龙头', 'A股上市', '港股上市', '央企'], 'sort_order': 80,
    },

    # ==================== 汽车/新能源 ====================
    {
        'name': '比亚迪', 'slug': 'byd', 'short_name': 'BYD',
        'industry': '汽车/新能源',
        'description': '比亚迪是全球领先的新能源汽车和动力电池制造商，由王传福于1995年在深圳创立。比亚迪从电池起家，现已发展为涵盖汽车（王朝、海洋、腾势、仰望、方程豹品牌）、电池（刀片电池）、半导体、轨道交通的多元化科技巨头。2024年新能源汽车销量全球第一，超过特斯拉。比亚迪是全球唯一掌握电池、电机、电控、芯片全产业链核心技术的车企。',
        'founded_year': 1995, 'headquarters': '深圳', 'employee_count': '约600,000人',
        'is_listed': True, 'stock_code': '002594.SZ / 1211.HK', 'stock_market': '深交所 / 港交所',
        'website': 'https://www.byd.com',
        'tags': ['世界500强', '行业龙头', '新能源', 'A股上市', '港股上市'], 'sort_order': 100,
    },
    {
        'name': '蔚来', 'slug': 'nio', 'short_name': 'NIO',
        'industry': '汽车/新能源',
        'description': '蔚来是中国高端智能电动汽车制造商，由李斌于2014年在上海创立。产品包括ES8、ES6、EC6、ET7、ET5等多款高端智能电动车型。蔚来以换电模式（NIO Power）、NIO House用户社区和智能驾驶辅助系统（NIO Pilot）为差异化竞争力，是中国新能源汽车市场的头部品牌，在全球高端电动车市场具有较强竞争力。',
        'founded_year': 2014, 'headquarters': '上海', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': 'NIO / 9866.HK', 'stock_market': 'NYSE / 港交所',
        'website': 'https://www.nio.com',
        'tags': ['造车新势力', '高端电动', '美股上市', '港股上市'], 'sort_order': 80,
    },
    {
        'name': '理想汽车', 'slug': 'lixiang', 'short_name': 'Li Auto',
        'industry': '汽车/新能源',
        'description': '理想汽车是中国领先的智能电动汽车制造商，由李想于2015年在北京创立。主打家庭用户市场，以增程式电动（EREV）和纯电技术路线并行。理想L9、L8、L7等车型凭借精准的家庭定位和出色的产品体验，长期位居中国新能源SUV销量榜首。公司以高效运营和稳健的财务著称，是造车新势力中率先实现盈利的企业。',
        'founded_year': 2015, 'headquarters': '北京', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': 'LI / 2015.HK', 'stock_market': 'NASDAQ / 港交所',
        'website': 'https://www.lixiang.com',
        'tags': ['造车新势力', '增程电动', '美股上市', '港股上市'], 'sort_order': 80,
    },
    {
        'name': '宁德时代', 'slug': 'catl', 'short_name': 'CATL',
        'industry': '汽车/新能源',
        'description': '宁德时代新能源科技股份有限公司是全球领先的动力电池和储能电池供应商，由曾毓群于2011年在福建宁德创立。连续多年蝉联全球动力电池装机量第一（市占率超35%），客户涵盖特斯拉、宝马、奔驰、蔚来、理想等几乎所有主流车企。宁德时代在钠离子电池、麒麟电池、凝聚态电池等前沿技术领域持续突破，是中国新能源产业链的核心企业。',
        'founded_year': 2011, 'headquarters': '宁德', 'employee_count': '约100,000人',
        'is_listed': True, 'stock_code': '300750.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.catl.com',
        'tags': ['世界500强', '行业龙头', '全球第一', 'A股上市', '新能源'], 'sort_order': 100,
    },

    # ==================== 半导体/芯片 ====================
    {
        'name': '中芯国际', 'slug': 'smic', 'short_name': 'SMIC',
        'industry': '半导体/芯片',
        'description': '中芯国际集成电路制造有限公司是中国大陆规模最大、技术最先进的晶圆代工企业，由张汝京于2000年在上海创立。提供0.35微米到14纳米及更先进制程的集成电路晶圆代工服务，是中国芯片自主可控战略的核心支柱。中芯国际在上海、北京、天津、深圳等地拥有多座晶圆厂，是全球第四大晶圆代工厂。',
        'founded_year': 2000, 'headquarters': '上海', 'employee_count': '约20,000人',
        'is_listed': True, 'stock_code': '688981.SH / 0981.HK', 'stock_market': '上交所（科创板） / 港交所',
        'website': 'https://www.smics.com',
        'tags': ['行业龙头', '芯片制造', '国家战略', 'A股上市', '港股上市'], 'sort_order': 95,
    },
    {
        'name': '海光信息', 'slug': 'hygon', 'short_name': 'Hygon',
        'industry': '半导体/芯片',
        'description': '海光信息技术股份有限公司是中国领先的高端处理器芯片设计公司，主要从事高端通用处理器（CPU）和协处理器的研发与销售。产品基于x86架构，广泛应用于服务器、数据中心等高性能计算场景。海光是中国为数不多的拥有x86授权的高端CPU设计公司，在国产替代浪潮中具有战略地位，是科创板明星芯片企业。',
        'founded_year': 2014, 'headquarters': '天津', 'employee_count': '约2,500人',
        'is_listed': True, 'stock_code': '688041.SH', 'stock_market': '上交所（科创板）',
        'website': 'https://www.hygon.cn',
        'tags': ['芯片设计', 'CPU', '国产替代', 'A股上市'], 'sort_order': 80,
    },
    {
        'name': '韦尔股份', 'slug': 'will-semi', 'short_name': 'Will Semiconductor',
        'industry': '半导体/芯片',
        'description': '上海韦尔半导体股份有限公司是中国领先的半导体设计公司，通过收购豪威科技（OmniVision）成为全球第三大CMOS图像传感器供应商。产品广泛应用于智能手机（华为、小米等）、汽车电子、安防监控、医疗影像等领域。韦尔股份在图像传感器芯片领域具有全球竞争力，是中国半导体设计行业的龙头企业之一。',
        'founded_year': 2007, 'headquarters': '上海', 'employee_count': '约5,000人',
        'is_listed': True, 'stock_code': '603501.SH', 'stock_market': '上交所',
        'website': 'https://www.willsemi.com',
        'tags': ['芯片设计', 'CIS龙头', 'A股上市', '并购成长'], 'sort_order': 80,
    },

    # ==================== 医疗健康 ====================
    {
        'name': '迈瑞医疗', 'slug': 'mindray', 'short_name': 'Mindray',
        'industry': '医疗健康',
        'description': '迈瑞医疗是中国领先的医疗器械和解决方案供应商，由李西廷等于1991年在深圳创立。产品涵盖生命信息与支持（监护仪、呼吸机、除颤仪）、体外诊断（血液分析、化学发光）、医学影像（超声、DR）三大领域。迈瑞在全球190多个国家和地区销售产品，是中国医疗器械行业的绝对龙头，被誉为"医疗界的华为"。',
        'founded_year': 1991, 'headquarters': '深圳', 'employee_count': '约15,000人',
        'is_listed': True, 'stock_code': '300760.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.mindray.com',
        'tags': ['行业龙头', '医疗器械', 'A股上市', '全球化'], 'sort_order': 90,
    },
    {
        'name': '药明康德', 'slug': 'wuxiapptec', 'short_name': 'WuXi AppTec',
        'industry': '医疗健康',
        'description': '药明康德是全球领先的药物研发和生产服务平台（CXO），由李革等于2000年在上海创立。为全球制药和生物技术公司提供从药物发现、临床前研究、临床试验到商业化生产的一站式服务。公司在全球拥有30多个研发和生产基地，客户覆盖几乎所有全球顶级制药企业。药明康德是中国CXO行业的绝对龙头，在化学合成和生物药CDMO领域全球领先。',
        'founded_year': 2000, 'headquarters': '上海', 'employee_count': '约42,000人',
        'is_listed': True, 'stock_code': '603259.SH / 2359.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.wuxiapptec.com',
        'tags': ['行业龙头', 'CXO', 'A股上市', '港股上市', '全球化'], 'sort_order': 90,
    },
    {
        'name': '恒瑞医药', 'slug': 'hengrui', 'short_name': 'Hengrui Medicine',
        'industry': '医疗健康',
        'description': '恒瑞医药是中国领先的创新药研发和生产企业，由孙飘扬于1970年在连云港创立。业务涵盖抗肿瘤药、手术用药、造影剂等领域，是国内最大的抗肿瘤药和手术用药供应商。恒瑞医药坚持以创新驱动发展，研发投入占营收比例超20%，拥有丰富的在研管线，多款创新药已获批上市并走向国际市场，被誉为"中国创新药一哥"。',
        'founded_year': 1970, 'headquarters': '连云港', 'employee_count': '约25,000人',
        'is_listed': True, 'stock_code': '600276.SH', 'stock_market': '上交所',
        'website': 'https://www.hengrui.com',
        'tags': ['行业龙头', '创新药', 'A股上市', '高研投'], 'sort_order': 90,
    },
    {
        'name': '京东健康', 'slug': 'jd-health', 'short_name': 'JD Health',
        'industry': '医疗健康',
        'description': '京东健康是中国领先的在线医疗健康平台，是京东集团的子公司，于2019年独立运营。业务涵盖医药电商（自营+平台）、在线医疗（京东健康互联网医院）、健康管理和智慧医疗。京东健康拥有中国最大的在线零售药房和超过13万名医生入驻的线上问诊平台，是"互联网+医疗健康"领域的领军企业。',
        'founded_year': 2019, 'headquarters': '北京', 'employee_count': '约3,000人',
        'is_listed': True, 'stock_code': '6618.HK', 'stock_market': '港交所',
        'website': 'https://www.jdhealth.com',
        'tags': ['互联网医疗', '行业龙头', '港股上市', '京东系'], 'sort_order': 75,
    },

    # ==================== 通信 ====================
    {
        'name': '中国移动', 'slug': 'chinamobile', 'short_name': 'China Mobile',
        'industry': '通信',
        'description': '中国移动通信集团有限公司是中国最大的电信运营商，成立于2000年，总部位于北京。拥有超过10亿移动用户，基站总数超600万座，是全球网络和客户规模最大的电信运营商。在5G建设和商用领域全球领先，5G基站超200万座。中国移动积极布局算力网络、AI和云计算等新兴业务，推动"连接+算力+能力"的新型信息服务体系。',
        'founded_year': 2000, 'headquarters': '北京', 'employee_count': '约450,000人',
        'is_listed': True, 'stock_code': '600941.SH / 0941.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.10086.cn',
        'tags': ['世界500强', '行业龙头', '央企', 'A股上市', '港股上市'], 'sort_order': 95,
    },
    {
        'name': '中兴通讯', 'slug': 'zte', 'short_name': 'ZTE',
        'industry': '通信',
        'description': '中兴通讯是全球领先的综合通信解决方案提供商，由侯为贵于1985年在深圳创立。业务涵盖无线网络（5G基站、核心网）、有线网络（光传输、路由器）、终端（手机、CPE）、云计算和ICT服务。中兴是全球第四大通信设备商，在5G技术领域拥有大量核心专利，服务全球160多个国家和地区的电信运营商和企业客户。',
        'founded_year': 1985, 'headquarters': '深圳', 'employee_count': '约70,000人',
        'is_listed': True, 'stock_code': '000063.SZ / 0763.HK', 'stock_market': '深交所 / 港交所',
        'website': 'https://www.zte.com.cn',
        'tags': ['通信设备', '5G', '全球领先', 'A股上市', '港股上市'], 'sort_order': 85,
    },

    # ==================== 消费/零售 ====================
    {
        'name': '贵州茅台', 'slug': 'moutai', 'short_name': 'Kweichow Moutai',
        'industry': '消费/零售',
        'description': '贵州茅台酒股份有限公司是中国最著名的高端白酒生产企业，位于贵州省仁怀市茅台镇。核心产品贵州茅台酒是中国白酒第一品牌，被誉为"国酒"。茅台以独特的地理环境、传统酿造工艺和强大的品牌护城河著称，长期占据A股市值第一的位置。公司盈利能力极强，毛利率超90%，是中国消费品行业的绝对王者。',
        'founded_year': 1951, 'headquarters': '仁怀（遵义）', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': '600519.SH', 'stock_market': '上交所',
        'website': 'https://www.moutaichina.com',
        'tags': ['A股之王', '行业龙头', '高端消费', 'A股上市', '国资委'], 'sort_order': 100,
    },
    {
        'name': '海底捞', 'slug': 'haidilao', 'short_name': 'Haidilao',
        'industry': '消费/零售',
        'description': '海底捞国际控股有限公司是中国领先的连锁火锅餐饮品牌，由张勇于1994年在四川简阳创立。以极致的服务体验著称，在全球拥有超过1300家餐厅，覆盖中国及美国、日本、新加坡等多个国家。海底捞以独特的企业文化（师徒制、员工授权）和高客户满意度闻名，是中国餐饮服务行业的标杆企业。',
        'founded_year': 1994, 'headquarters': '北京', 'employee_count': '约100,000人',
        'is_listed': True, 'stock_code': '6862.HK', 'stock_market': '港交所',
        'website': 'https://www.haidilao.com',
        'tags': ['餐饮龙头', '服务标杆', '港股上市', '全球化'], 'sort_order': 75,
    },
    {
        'name': '安踏体育', 'slug': 'anta', 'short_name': 'ANTA Sports',
        'industry': '消费/零售',
        'description': '安踏体育是中国领先的体育用品品牌公司，由丁世忠于1991年在福建晋江创立。通过多品牌战略（安踏、FILA中国、始祖鸟母公司Amer Sports等），已成为中国第一、全球第三的体育用品集团。安踏以"单聚焦、多品牌、全球化"战略持续增长，FILA品牌和Amer Sports的高端户外品牌组合为公司贡献重要增长动能。',
        'founded_year': 1991, 'headquarters': '晋江（泉州）', 'employee_count': '约52,000人',
        'is_listed': True, 'stock_code': '2020.HK', 'stock_market': '港交所',
        'website': 'https://www.anta.com',
        'tags': ['行业龙头', '体育用品', '多品牌战略', '港股上市'], 'sort_order': 85,
    },

    # ==================== 房地产/建筑 ====================
    {
        'name': '万科', 'slug': 'vanke', 'short_name': 'Vanke',
        'industry': '房地产/建筑',
        'description': '万科企业股份有限公司是中国领先的房地产开发商和城市配套服务商，由王石于1984年在深圳创立。业务涵盖住宅开发、物业服务（万物云）、商业运营、长租公寓、物流仓储等。万科以高品质住宅和规范的公司治理著称，是中国房地产行业的标杆企业。近年来持续推动"城乡建设与生活服务商"战略转型。',
        'founded_year': 1984, 'headquarters': '深圳', 'employee_count': '约100,000人',
        'is_listed': True, 'stock_code': '000002.SZ / 2202.HK', 'stock_market': '深交所 / 港交所',
        'website': 'https://www.vanke.com',
        'tags': ['行业龙头', '房地产', 'A股上市', '港股上市'], 'sort_order': 80,
    },
    {
        'name': '碧桂园', 'slug': 'countrygarden', 'short_name': 'Country Garden',
        'industry': '房地产/建筑',
        'description': '碧桂园控股有限公司是中国领先的房地产开发商，由杨国强于1992年在广东佛山创立。以"给您一个五星级的家"为品牌理念，是中国最大的城镇化住宅开发商之一。业务覆盖房地产开发、建筑、物业管理、酒店运营和教育产业。碧桂园还积极布局机器人建造和智慧农业等创新领域，探索第二增长曲线。',
        'founded_year': 1992, 'headquarters': '佛山', 'employee_count': '约80,000人',
        'is_listed': True, 'stock_code': '2007.HK', 'stock_market': '港交所',
        'website': 'https://www.countrygarden.com.cn',
        'tags': ['行业龙头', '房地产', '港股上市'], 'sort_order': 75,
    },

    # ==================== 制造/工业 ====================
    {
        'name': '三一重工', 'slug': 'sany', 'short_name': 'SANY',
        'industry': '制造/工业',
        'description': '三一重工股份有限公司是中国最大的工程机械制造商，由梁稳根等于1989年在湖南创立。产品涵盖挖掘机（销量全球第一）、混凝土机械（全球第一）、起重机、桩工机械等。三一重工积极推进智能化、数字化和国际化战略，在全球拥有多个生产基地和研发中心，是中国高端装备制造业的代表企业。',
        'founded_year': 1989, 'headquarters': '长沙', 'employee_count': '约50,000人',
        'is_listed': True, 'stock_code': '600031.SH', 'stock_market': '上交所',
        'website': 'https://www.sany.com.cn',
        'tags': ['行业龙头', '高端制造', '全球第一', 'A股上市'], 'sort_order': 85,
    },
    {
        'name': '美的集团', 'slug': 'midea', 'short_name': 'Midea',
        'industry': '制造/工业',
        'description': '美的集团是全球领先的智能家居和工业技术解决方案提供商，由何享健于1968年在广东佛山创立。业务涵盖智能家居（空调、冰箱、洗衣机等家电全品类）、机器人与自动化（库卡KUKA）、暖通空调和数字化创新。美的在全球拥有超过200家子公司，产品销往200多个国家和地区，是中国家电行业第一品牌。',
        'founded_year': 1968, 'headquarters': '佛山', 'employee_count': '约160,000人',
        'is_listed': True, 'stock_code': '000333.SZ', 'stock_market': '深交所',
        'website': 'https://www.midea.com',
        'tags': ['世界500强', '行业龙头', '家电第一', 'A股上市', '全球化'], 'sort_order': 95,
    },
    {
        'name': '格力电器', 'slug': 'gree', 'short_name': 'Gree',
        'industry': '制造/工业',
        'description': '珠海格力电器股份有限公司是中国领先的空调制造商和智能装备企业，由朱江洪于1991年在珠海创立。以"格力"品牌家用空调和商用空调为核心产品，全球空调市场份额领先。格力坚持自主创新，掌握压缩机等核心技术，拥有大量发明专利。"好空调，格力造"深入人心，是中国制造业自主品牌的优秀代表。',
        'founded_year': 1991, 'headquarters': '珠海', 'employee_count': '约80,000人',
        'is_listed': True, 'stock_code': '000651.SZ', 'stock_market': '深交所',
        'website': 'https://www.gree.com.cn',
        'tags': ['行业龙头', '空调第一', 'A股上市', '自主创新'], 'sort_order': 85,
    },

    # ==================== 物流 ====================
    {
        'name': '顺丰控股', 'slug': 'sf-express', 'short_name': 'SF Express',
        'industry': '物流',
        'description': '顺丰控股是中国领先的快递物流综合服务商，由王卫于1993年在广东顺德创立。以"快"为核心竞争力，提供时效快递、经济快递、快运、冷运、国际快递和供应链管理等服务。顺丰拥有中国最大的全货机机队（超80架），以高品质服务和强大的航空运力网络著称，是中国时效快递领域的绝对领导者。',
        'founded_year': 1993, 'headquarters': '深圳', 'employee_count': '约700,000人',
        'is_listed': True, 'stock_code': '002352.SZ', 'stock_market': '深交所',
        'website': 'https://www.sf-express.com',
        'tags': ['行业龙头', '快递物流', '航空运力', 'A股上市'], 'sort_order': 85,
    },

    # ==================== 教育 ====================
    {
        'name': '好未来', 'slug': 'tal', 'short_name': 'TAL Education',
        'industry': '教育/培训',
        'description': '好未来教育集团是中国领先的教育科技企业，由张邦鑫于2003年在北京创立。旗下拥有学而思素养、学而思网校、彼芯等品牌。在"双减"政策后，好未来积极转型，聚焦素质教育、教育科技和海外业务。公司持续投入AI+教育研发，推出学而思学习机等智能硬件产品，是中国教育科技创新的代表企业。',
        'founded_year': 2003, 'headquarters': '北京', 'employee_count': '约15,000人',
        'is_listed': True, 'stock_code': 'TAL', 'stock_market': 'NYSE',
        'website': 'https://www.100tal.com',
        'tags': ['教育科技', '美股上市', 'AI教育', '行业龙头'], 'sort_order': 70,
    },

    # ==================== AI/大模型 ====================
    {
        'name': '商汤科技', 'slug': 'sensetime', 'short_name': 'SenseTime',
        'industry': 'AI/大模型',
        'description': '商汤科技是全球领先的人工智能软件公司，由汤晓鸥教授（已故）等于2014年在香港创立。专注于计算机视觉和深度学习技术，推出了"日日新"大语言模型系列。业务涵盖智慧商业、智慧城市、智慧生活（自动驾驶、医疗影像）和智能汽车四大板块。商汤拥有亚洲最大的AI超算中心之一，是港交所AI第一股。',
        'founded_year': 2014, 'headquarters': '香港 / 上海', 'employee_count': '约5,000人',
        'is_listed': True, 'stock_code': '0020.HK', 'stock_market': '港交所',
        'website': 'https://www.sensetime.com',
        'tags': ['AI领先', '计算机视觉', '大模型', '港股上市'], 'sort_order': 80,
    },
    {
        'name': '科大讯飞', 'slug': 'iflytek', 'short_name': 'iFlytek',
        'industry': 'AI/大模型',
        'description': '科大讯飞是中国领先的人工智能公司，由刘庆峰于1999年在合肥创立。以智能语音和自然语言处理技术闻名，在语音识别、语音合成、机器翻译等领域全球领先。推出了星火认知大模型，业务覆盖智慧教育、智慧医疗、智慧城市、智能汽车和消费者产品（讯飞输入法、翻译机）等。公司是科技部认定的首批国家新一代人工智能开放创新平台。',
        'founded_year': 1999, 'headquarters': '合肥', 'employee_count': '约15,000人',
        'is_listed': True, 'stock_code': '002230.SZ', 'stock_market': '深交所',
        'website': 'https://www.iflytek.com',
        'tags': ['AI领先', '语音技术', '大模型', 'A股上市', '国家级平台'], 'sort_order': 85,
    },

    # ==================== 互联网/科技（扩展） ====================
    {
        'name': '快手科技', 'slug': 'kuaishou', 'short_name': 'Kuaishou',
        'industry': '互联网/科技',
        'description': '快手科技是中国领先的内容社区和短视频社交平台，由宿华、程一笑于2011年在北京创立。快手以"拥抱每一种生活"为使命，是全球最大的直播平台之一和第二大短视频平台。平台月活用户超7亿，在电商直播（快手电商GMV超万亿元）、广告和本地生活服务领域高速增长。快手以普惠算法和强社区粘性著称，在下沉市场和北方地区拥有庞大用户基础。',
        'founded_year': 2011, 'headquarters': '北京', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': '1024.HK', 'stock_market': '港交所',
        'website': 'https://www.kuaishou.com',
        'tags': ['互联网巨头', '短视频', '直播电商', '港股上市'], 'sort_order': 85,
    },
    {
        'name': '滴滴出行', 'slug': 'didi', 'short_name': 'DiDi',
        'industry': '互联网/科技',
        'description': '滴滴出行是全球领先的移动出行科技平台，由程维于2012年在北京创立。业务涵盖网约车、出租车召车、顺风车、代驾、共享单车/电单车、货运（滴滴货运）及自动驾驶技术研发。滴滴在全球15个国家和地区运营，年活跃用户超5亿。公司在自动驾驶领域投入大量研发资源，拥有L4级自动驾驶测试牌照，是中国出行领域的绝对领导者。',
        'founded_year': 2012, 'headquarters': '北京', 'employee_count': '约20,000人',
        'is_listed': True, 'stock_code': 'DIDIY', 'stock_market': 'OTC（纽交所退市）',
        'website': 'https://www.didiglobal.com',
        'tags': ['出行龙头', '共享经济', '自动驾驶'], 'sort_order': 80,
    },
    {
        'name': '哔哩哔哩', 'slug': 'bilibili', 'short_name': 'Bilibili',
        'industry': '互联网/科技',
        'description': '哔哩哔哩（B站）是中国领先的年轻人文化社区和视频平台，由徐逸于2009年在上海创立。以弹幕文化和ACG（动画、漫画、游戏）内容起家，已发展为覆盖生活、科技、知识、音乐等多元领域的综合视频社区。B站月活用户超3.4亿，用户日均使用时长超95分钟，是中国Z世代最聚集的在线娱乐平台。公司通过增值服务、广告、游戏和电商多元化变现。',
        'founded_year': 2009, 'headquarters': '上海', 'employee_count': '约10,000人',
        'is_listed': True, 'stock_code': 'BILI / 9626.HK', 'stock_market': 'NASDAQ / 港交所',
        'website': 'https://www.bilibili.com',
        'tags': ['视频社区', 'Z世代', '美股上市', '港股上市'], 'sort_order': 80,
    },
    {
        'name': '携程集团', 'slug': 'tripcom', 'short_name': 'Trip.com',
        'industry': '互联网/科技',
        'description': '携程集团是全球领先的一站式旅行服务提供商，由梁建章等于1999年在上海创立。旗下拥有携程、去哪儿、Trip.com、天巡（Skyscanner）等品牌。提供酒店预订、机票、火车票、旅游度假、商旅管理等全方位旅行服务，在全球200多个国家和地区运营。携程是中国OTA（在线旅游）行业的绝对龙头，市场份额超50%，以高质量服务和强大的供应链整合能力著称。',
        'founded_year': 1999, 'headquarters': '上海', 'employee_count': '约32,000人',
        'is_listed': True, 'stock_code': 'TCOM / 9961.HK', 'stock_market': 'NASDAQ / 港交所',
        'website': 'https://www.trip.com',
        'tags': ['OTA龙头', '旅游科技', '全球化', '港股上市'], 'sort_order': 85,
    },
    {
        'name': '三六零', 'slug': 'qihoo360', 'short_name': 'Qihoo 360',
        'industry': '互联网/科技',
        'description': '三六零安全科技股份有限公司是中国领先的互联网和安全服务提供商，由周鸿祎于2005年创立。以360安全卫士、360浏览器等产品起家，拥有超过5亿PC用户和10亿移动用户。360在网络安全领域拥有深厚积累，近年来聚焦政企安全业务（面向政府、军队、大型企业提供安全解决方案），同时布局智能硬件（IoT）、搜索引擎和AI大模型（360智脑）。',
        'founded_year': 2005, 'headquarters': '北京', 'employee_count': '约8,000人',
        'is_listed': True, 'stock_code': '601360.SH', 'stock_market': '上交所',
        'website': 'https://www.360.cn',
        'tags': ['网络安全', 'AI大模型', 'A股上市'], 'sort_order': 75,
    },
    {
        'name': '唯品会', 'slug': 'vipshop', 'short_name': 'Vipshop',
        'industry': '互联网/科技',
        'description': '唯品会控股有限公司是中国领先的特卖电商平台，由沈亚、洪晓波于2008年在广州创立。以"品牌特卖"模式为核心，提供品牌折扣商品（服装、美妆、母婴等）。唯品会拥有超过4亿注册用户，以正品保障和高效的自营物流体系著称。公司长期保持盈利，是中国电商行业中最稳健的企业之一，在品牌折扣电商细分市场占据绝对优势。',
        'founded_year': 2008, 'headquarters': '广州', 'employee_count': '约12,000人',
        'is_listed': True, 'stock_code': 'VIPS', 'stock_market': 'NYSE',
        'website': 'https://www.vip.com',
        'tags': ['特卖电商', '品牌折扣', '美股上市'], 'sort_order': 70,
    },

    # ==================== 金融（扩展） ====================
    {
        'name': '中国人寿', 'slug': 'chinalife', 'short_name': 'China Life',
        'industry': '金融',
        'description': '中国人寿保险（集团）公司是中国最大的国有商业保险集团，成立于1949年，总部位于北京。业务涵盖寿险、财产险、养老险、资产管理、海外业务等。旗下中国人寿保险股份有限公司是全球市值最高的寿险公司之一，在纽约、香港和上海三地上市。集团总资产超6万亿元人民币，服务个人客户超5亿，是中国保险行业的旗舰企业。',
        'founded_year': 1949, 'headquarters': '北京', 'employee_count': '约180,000人',
        'is_listed': True, 'stock_code': '601628.SH / 2628.HK / LFC', 'stock_market': '上交所 / 港交所 / NYSE',
        'website': 'https://www.chinalife.com.cn',
        'tags': ['世界500强', '保险龙头', '央企', 'A股上市', '港股上市'], 'sort_order': 95,
    },
    {
        'name': '中国建设银行', 'slug': 'ccb', 'short_name': 'CCB',
        'industry': '金融',
        'description': '中国建设银行是中国四大国有商业银行之一，成立于1954年，总部位于北京。以基础设施建设融资和住房金融为传统优势，业务涵盖公司金融、个人金融、资产管理、金融科技等。按资产规模计算为全球第二大银行，拥有超过3亿个人客户和遍布全球的服务网络。建行是A+H股双重上市的金融蓝筹股，在数字化转型和普惠金融领域持续引领行业。',
        'founded_year': 1954, 'headquarters': '北京', 'employee_count': '约350,000人',
        'is_listed': True, 'stock_code': '601939.SH / 0939.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.ccb.com',
        'tags': ['世界500强', '行业龙头', '央企', 'A股上市', '港股上市'], 'sort_order': 90,
    },
    {
        'name': '东方财富', 'slug': 'eastmoney', 'short_name': 'East Money',
        'industry': '金融',
        'description': '东方财富信息股份有限公司是中国领先的互联网金融服务平台，由其实于2005年在上海创立。旗下拥有东方财富网、天天基金网、东方财富证券、Choice数据等核心产品。公司以"金融+科技"双轮驱动，是中国最大的互联网基金销售平台，股吧社区拥有海量活跃投资者用户。东方财富是A股金融科技第一股，以高成长性和互联网基因在传统券商中独树一帜。',
        'founded_year': 2005, 'headquarters': '上海', 'employee_count': '约8,000人',
        'is_listed': True, 'stock_code': '300059.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.eastmoney.com',
        'tags': ['金融科技', '互联网券商', 'A股上市', '高成长'], 'sort_order': 80,
    },
    {
        'name': '中国银行', 'slug': 'boc', 'short_name': 'Bank of China',
        'industry': '金融',
        'description': '中国银行是中国四大国有商业银行之一，成立于1912年，是中国历史最悠久的银行。总部位于北京，是中国国际化程度最高的商业银行，在全球60多个国家和地区设有分支机构。业务涵盖商业银行、投资银行、保险、资产管理等。中国银行是香港和澳门的发钞行之一，在跨境金融、外汇业务和人民币国际化领域具有独特优势。',
        'founded_year': 1912, 'headquarters': '北京', 'employee_count': '约300,000人',
        'is_listed': True, 'stock_code': '601988.SH / 3988.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.boc.cn',
        'tags': ['世界500强', '行业龙头', '央企', 'A股上市', '全球化'], 'sort_order': 90,
    },
    {
        'name': '兴业银行', 'slug': 'cib', 'short_name': 'CIB',
        'industry': '金融',
        'description': '兴业银行是中国领先的全国性股份制商业银行，成立于1988年，总部位于福州。以绿色金融和同业金融为特色，是中国首家"赤道银行"。业务涵盖企业金融、零售金融、金融市场和财富管理。兴业银行在绿色债券、碳金融等可持续发展金融领域领先同业，是国内首家碳中和银行。近年来加快数字化转型，以科技赋能金融服务。',
        'founded_year': 1988, 'headquarters': '福州', 'employee_count': '约60,000人',
        'is_listed': True, 'stock_code': '601166.SH', 'stock_market': '上交所',
        'website': 'https://www.cib.com.cn',
        'tags': ['股份制银行', '绿色金融', 'A股上市'], 'sort_order': 80,
    },
    {
        'name': '华泰证券', 'slug': 'huatai', 'short_name': 'Huatai Securities',
        'industry': '金融',
        'description': '华泰证券是中国领先的综合性券商，成立于1991年，总部位于南京。业务涵盖投资银行、财富管理、机构服务和投资管理。旗下华泰柏瑞基金、华泰联合证券等子公司在各自领域位居前列。华泰证券以"涨乐财富通"App引领行业数字化转型，经纪业务和并购交易市场份额领先，科创板保荐家数和金额均位居行业前列。',
        'founded_year': 1991, 'headquarters': '南京', 'employee_count': '约13,000人',
        'is_listed': True, 'stock_code': '601688.SH / 6886.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.htsc.com.cn',
        'tags': ['头部券商', '金融科技', 'A股上市', '港股上市'], 'sort_order': 80,
    },

    # ==================== 汽车/新能源（扩展） ====================
    {
        'name': '小鹏汽车', 'slug': 'xpeng', 'short_name': 'XPeng',
        'industry': '汽车/新能源',
        'description': '小鹏汽车是中国领先的智能电动汽车制造商，由何小鹏等于2014年在广州创立。产品线包括G3、P7、P5、G9、G6、X9等车型。小鹏以全栈自研的智能驾驶技术（XNGP城市智驾系统）为核心竞争力，是中国首家实现城市NOA落地的车企。公司持续投入飞行汽车和机器人等前沿创新领域，以"未来出行探索者"为品牌定位。',
        'founded_year': 2014, 'headquarters': '广州', 'employee_count': '约15,000人',
        'is_listed': True, 'stock_code': 'XPEV / 9868.HK', 'stock_market': 'NYSE / 港交所',
        'website': 'https://www.xiaopeng.com',
        'tags': ['造车新势力', '智能驾驶', '美股上市', '港股上市'], 'sort_order': 80,
    },
    {
        'name': '长城汽车', 'slug': 'gwm', 'short_name': 'GWM',
        'industry': '汽车/新能源',
        'description': '长城汽车是中国领先的SUV和皮卡制造商，由魏建军于1984年在河北保定创立。旗下拥有哈弗（中国SUV销量第一）、WEY（高端品牌）、欧拉（新能源）、坦克（硬派越野）和长城皮卡五大品牌。长城汽车在SUV和皮卡领域拥有深厚的品牌积淀，坦克300/500系列成为现象级越野车型。公司加速新能源转型，推出Hi4智能电混四驱技术。',
        'founded_year': 1984, 'headquarters': '保定', 'employee_count': '约80,000人',
        'is_listed': True, 'stock_code': '601633.SH / 2333.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.gwm.com.cn',
        'tags': ['SUV龙头', '自主品牌', 'A股上市', '港股上市'], 'sort_order': 85,
    },
    {
        'name': '吉利汽车', 'slug': 'geely', 'short_name': 'Geely',
        'industry': '汽车/新能源',
        'description': '吉利汽车是中国领先的民营汽车制造商，由李书福于1986年在浙江台州创立。旗下拥有吉利、领克、极氪、几何、睿蓝等品牌，并通过收购沃尔沃、入股戴姆勒和雷诺进行全球化扩张。吉利以平台化研发（CMA/BMA/SEA浩瀚架构）和多品牌战略著称，极氪品牌在高端电动车市场高速增长。2024年总销量超200万辆，是自主品牌销量冠军的有力竞争者。',
        'founded_year': 1986, 'headquarters': '杭州', 'employee_count': '约120,000人',
        'is_listed': True, 'stock_code': '0175.HK', 'stock_market': '港交所',
        'website': 'https://www.geely.com',
        'tags': ['自主品牌', '全球化', '港股上市', '车企龙头'], 'sort_order': 90,
    },
    {
        'name': '阳光电源', 'slug': 'sungrow', 'short_name': 'Sungrow',
        'industry': '汽车/新能源',
        'description': '阳光电源股份有限公司是全球领先的光伏逆变器和储能系统供应商，由曹仁贤于1997年在合肥创立。光伏逆变器出货量连续多年全球第一，储能系统出货量位居全球前三。公司产品涵盖光伏逆变器、储能系统、水面光伏系统、新能源汽车驱动系统、充电桩等。阳光电源以电力电子技术为核心，在全球150多个国家和地区提供清洁能源解决方案。',
        'founded_year': 1997, 'headquarters': '合肥', 'employee_count': '约10,000人',
        'is_listed': True, 'stock_code': '300274.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.sungrowpower.com',
        'tags': ['光伏龙头', '逆变器全球第一', 'A股上市', '新能源'], 'sort_order': 85,
    },
    {
        'name': '赛力斯', 'slug': 'seres', 'short_name': 'SERES',
        'industry': '汽车/新能源',
        'description': '赛力斯集团股份有限公司是中国领先的新能源汽车制造商，由张兴海于1986年在重庆创立。通过与华为深度合作，推出AITO问界系列（M5/M7/M9），搭载华为HarmonyOS智能座舱和ADS高阶智驾系统。问界M9连续多月成为中国50万以上SUV销量冠军。赛力斯以"软件定义汽车"理念和华为全栈技术加持，在高端智能电动车市场高速增长。',
        'founded_year': 1986, 'headquarters': '重庆', 'employee_count': '约20,000人',
        'is_listed': True, 'stock_code': '601127.SH', 'stock_market': '上交所',
        'website': 'https://www.seres.com',
        'tags': ['华为合作', '智能汽车', 'A股上市', '高端电动'], 'sort_order': 80,
    },

    # ==================== 半导体/芯片（扩展） ====================
    {
        'name': '北方华创', 'slug': 'nauraray', 'short_name': 'NAURA',
        'industry': '半导体/芯片',
        'description': '北方华创科技集团股份有限公司是中国领先的高端半导体设备制造商，由七星电子和北方微电子于2016年合并成立，总部位于北京。产品涵盖刻蚀机、薄膜沉积设备（PVD/CVD）、清洗设备、热处理设备等半导体制造关键装备。北方华创是中国半导体设备国产化的核心力量，产品广泛应用于逻辑芯片、存储芯片、功率器件等制造领域，是A股半导体设备龙头。',
        'founded_year': 2016, 'headquarters': '北京', 'employee_count': '约8,000人',
        'is_listed': True, 'stock_code': '002371.SZ', 'stock_market': '深交所',
        'website': 'https://www.naura.com',
        'tags': ['半导体设备龙头', '国产替代', 'A股上市'], 'sort_order': 85,
    },
    {
        'name': '中微公司', 'slug': 'ametech', 'short_name': 'AMEC',
        'industry': '半导体/芯片',
        'description': '中微半导体设备（上海）股份有限公司是中国领先的高端半导体微观加工设备公司，由尹志尧等于2004年在上海创立。核心产品包括等离子体刻蚀机和MOCVD设备，在5纳米及更先进制程刻蚀领域达到国际领先水平。中微的CCP刻蚀机已进入台积电5nm产线，MOCVD设备全球市场份额第一。公司是科创板首批上市公司，也是中国半导体设备"双雄"之一。',
        'founded_year': 2004, 'headquarters': '上海', 'employee_count': '约1,800人',
        'is_listed': True, 'stock_code': '688012.SH', 'stock_market': '上交所（科创板）',
        'website': 'https://www.amec-inc.com',
        'tags': ['半导体设备', '刻蚀龙头', '科创板', '全球领先'], 'sort_order': 85,
    },
    {
        'name': '兆易创新', 'slug': 'gigadevice', 'short_name': 'GigaDevice',
        'industry': '半导体/芯片',
        'description': '兆易创新科技集团股份有限公司是中国领先的存储芯片和微控制器（MCU）设计公司，由朱一明于2005年在北京创立。核心产品包括NOR Flash（全球第三）、NAND Flash、DRAM和32位MCU（中国第一）。产品广泛应用于消费电子、工业控制、汽车电子、物联网等领域。兆易创新是中国存储芯片自主可控的重要力量，MCU产品在国产替代浪潮中占据主导地位。',
        'founded_year': 2005, 'headquarters': '北京', 'employee_count': '约2,000人',
        'is_listed': True, 'stock_code': '603986.SH', 'stock_market': '上交所',
        'website': 'https://www.gigadevice.com',
        'tags': ['存储芯片', 'MCU龙头', 'A股上市', '国产替代'], 'sort_order': 80,
    },
    {
        'name': '紫光国微', 'slug': 'unisplendour', 'short_name': 'Unisplendour',
        'industry': '半导体/芯片',
        'description': '紫光国芯微电子股份有限公司是中国领先的综合性芯片设计企业，是紫光集团旗下核心上市公司。核心业务包括智能安全芯片（SIM卡、银行卡、身份证芯片，市占率中国第一）、特种集成电路（FPGA、存储器，用于航空航天和国防）和半导体功率器件。紫光国微在信息安全芯片和特种芯片领域具有战略地位，是中国芯片自主可控的核心企业之一。',
        'founded_year': 2001, 'headquarters': '北京', 'employee_count': '约3,000人',
        'is_listed': True, 'stock_code': '002049.SZ', 'stock_market': '深交所',
        'website': 'https://www.unisplendour.com',
        'tags': ['芯片设计', '安全芯片', '特种IC', 'A股上市'], 'sort_order': 80,
    },
    {
        'name': '华虹半导体', 'slug': 'hua-hong', 'short_name': 'Hua Hong',
        'industry': '半导体/芯片',
        'description': '华虹半导体有限公司是中国领先的特色工艺晶圆代工企业，成立于2003年，总部位于上海。专注于特色工艺平台，包括嵌入式非易失性存储器（eNVM）、功率器件、模拟与电源管理、逻辑与射频等。华虹是中国第二大晶圆代工厂（仅次于中芯国际），在功率半导体和智能卡芯片代工领域全球领先。2023年在科创板上市，成为A+H股两地上市的半导体制造企业。',
        'founded_year': 2003, 'headquarters': '上海', 'employee_count': '约6,000人',
        'is_listed': True, 'stock_code': '688347.SH / 1347.HK', 'stock_market': '上交所（科创板） / 港交所',
        'website': 'https://www.huahonggrace.com',
        'tags': ['晶圆代工', '特色工艺', 'A+H上市', '国产替代'], 'sort_order': 85,
    },

    # ==================== 医疗健康（扩展） ====================
    {
        'name': '百济神州', 'slug': 'beigene', 'short_name': 'BeiGene',
        'industry': '医疗健康',
        'description': '百济神州有限公司是全球领先的抗癌药物研发公司，由王晓东和欧雷强于2010年在北京创立。专注于分子靶向药物和免疫肿瘤药物的研发与商业化，核心产品泽布替尼（百悦泽）是中国首个获得美国FDA批准上市的抗癌新药，年销售额超100亿元。公司拥有丰富的在研管线，在全球40多个国家开展临床试验，是中国创新药国际化的标杆企业。',
        'founded_year': 2010, 'headquarters': '北京', 'employee_count': '约10,000人',
        'is_listed': True, 'stock_code': '688235.SH / 6160.HK / BGNE', 'stock_market': '上交所（科创板） / 港交所 / NASDAQ',
        'website': 'https://www.beigene.com.cn',
        'tags': ['创新药龙头', '国际化', 'A+H+美股三地上市'], 'sort_order': 90,
    },
    {
        'name': '联影医疗', 'slug': 'united-imaging', 'short_name': 'United Imaging',
        'industry': '医疗健康',
        'description': '上海联影医疗科技股份有限公司是中国领先的高端医疗影像设备制造商，由张强等于2011年在上海创立。产品涵盖PET-CT、PET/MR、MRI、CT、X光机和放疗设备。联影是全球少数具备全线高端医疗影像设备自主研发能力的企业之一，PET-CT和PET/MR技术达到国际领先水平。公司打破了GPS（GE、Philips、Siemens）在中国高端影像市场的垄断，被誉为中国医疗器械领域最具创新力的企业之一。',
        'founded_year': 2011, 'headquarters': '上海', 'employee_count': '约7,000人',
        'is_listed': True, 'stock_code': '688271.SH', 'stock_market': '上交所（科创板）',
        'website': 'https://www.united-imaging.com',
        'tags': ['高端影像', '医疗器械', '科创板', '国产替代'], 'sort_order': 85,
    },
    {
        'name': '爱尔眼科', 'slug': 'aier-eye', 'short_name': 'Aier Eye Hospital',
        'industry': '医疗健康',
        'description': '爱尔眼科医院集团是中国最大的眼科医疗连锁机构，由陈邦于2003年在长沙创立。在国内拥有超过700家眼科医院和视光中心，覆盖屈光手术、白内障、视光服务（近视防控/OK镜）、眼底病等全眼科领域。爱尔通过"分级连锁+并购基金"模式实现快速扩张，年门诊量超1500万人次，手术量超120万例，是中国民营医疗服务行业的标杆企业。',
        'founded_year': 2003, 'headquarters': '长沙', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': '300015.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.aierchina.com',
        'tags': ['眼科龙头', '医疗服务', 'A股上市'], 'sort_order': 80,
    },
    {
        'name': '华大基因', 'slug': 'bgi-genomics', 'short_name': 'BGI Genomics',
        'industry': '医疗健康',
        'description': '华大基因是全球领先的生命科学研究和精准医疗服务提供商，由汪建于1999年在北京创立，后总部迁至深圳。业务涵盖基因组学研究、生育健康（NIPT无创产前检测）、肿瘤防控、感染性疾病检测和精准医学。华大运营全球最大的基因测序平台之一，在无创产前基因检测（NIPT）市场全球领先。华大拥有自主可控的国产测序仪（DNBSEQ），是中国基因科技产业的开拓者和领导者。',
        'founded_year': 1999, 'headquarters': '深圳', 'employee_count': '约10,000人',
        'is_listed': True, 'stock_code': '300676.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.bgi.com',
        'tags': ['基因科技', '精准医疗', 'A股上市', '全球领先'], 'sort_order': 80,
    },
    {
        'name': '片仔癀', 'slug': 'pianzaihuang', 'short_name': 'Pian Zai Huang',
        'industry': '医疗健康',
        'description': '漳州片仔癀药业股份有限公司是中国最著名的中药企业之一，成立于1999年（其核心配方可追溯至明朝嘉靖年间），总部位于福建漳州。核心产品片仔癀是国家保密配方（国家一级中药保护品种），具有清热解毒、凉血化瘀等功效，被誉为"药中茅台"。公司业务涵盖中成药、化妆品、日化品等领域。片仔癀以强大的品牌护城河和稀缺性著称，市值长期位居中药行业前列。',
        'founded_year': 1999, 'headquarters': '漳州', 'employee_count': '约3,000人',
        'is_listed': True, 'stock_code': '600436.SH', 'stock_market': '上交所',
        'website': 'https://www.pzh.com.cn',
        'tags': ['中药龙头', '国家保密配方', 'A股上市'], 'sort_order': 85,
    },

    # ==================== 消费/零售（扩展） ====================
    {
        'name': '伊利集团', 'slug': 'yili', 'short_name': 'Yili',
        'industry': '消费/零售',
        'description': '内蒙古伊利实业集团股份有限公司是中国最大的乳制品企业，由潘刚带领团队于1993年改制后在呼和浩特发展壮大。产品涵盖液态奶（安慕希、金典、QQ星）、奶粉、酸奶、冷饮（巧乐兹）等全品类。伊利稳居亚洲乳业第一，全球乳业前5强，年营收超1200亿元。公司以强大的渠道网络（覆盖全国数百万零售终端）和优质奶源基地为核心竞争力。',
        'founded_year': 1993, 'headquarters': '呼和浩特', 'employee_count': '约60,000人',
        'is_listed': True, 'stock_code': '600887.SH', 'stock_market': '上交所',
        'website': 'https://www.yili.com',
        'tags': ['乳业龙头', '亚洲第一', 'A股上市', '消费蓝筹'], 'sort_order': 90,
    },
    {
        'name': '蒙牛乳业', 'slug': 'mengniu', 'short_name': 'Mengniu',
        'industry': '消费/零售',
        'description': '蒙牛乳业（集团）股份有限公司是中国领先的乳制品生产企业，由牛根生于1999年在呼和浩特创立。产品涵盖液态奶（特仑苏、纯甄）、冰淇淋、奶粉、奶酪等。蒙牛是中国第二大乳企，特仑苏是中国高端奶第一品牌。2019年成为中粮集团旗下核心乳业平台。蒙牛在全球布局优质奶源，收购澳洲贝拉米等国际品牌，积极推动国际化战略。',
        'founded_year': 1999, 'headquarters': '呼和浩特', 'employee_count': '约40,000人',
        'is_listed': True, 'stock_code': '2319.HK', 'stock_market': '港交所',
        'website': 'https://www.mengniu.com.cn',
        'tags': ['乳业龙头', '港股上市', '中粮系', '消费蓝筹'], 'sort_order': 85,
    },
    {
        'name': '海天味业', 'slug': 'haitian', 'short_name': 'Haitian',
        'industry': '消费/零售',
        'description': '佛山市海天调味食品股份有限公司是中国最大的调味品生产企业，起源于清朝乾隆年间的佛山古酱园，由庞康带领于1994年改制为股份公司。核心产品包括酱油（市场份额超30%）、蚝油（市占率超40%）、调味酱等调味品全品类。海天以"每一瓶酱油都有阳光的味道"为理念，拥有遍布全国的销售网络和极高的品牌认知度，被誉为"调味品之王"、消费品领域的"酱油茅"。',
        'founded_year': 1994, 'headquarters': '佛山', 'employee_count': '约8,000人',
        'is_listed': True, 'stock_code': '603288.SH', 'stock_market': '上交所',
        'website': 'https://www.haitian-food.com',
        'tags': ['调味品龙头', '行业第一', 'A股上市', '消费蓝筹'], 'sort_order': 85,
    },
    {
        'name': '农夫山泉', 'slug': 'nongfuspring', 'short_name': 'Nongfu Spring',
        'industry': '消费/零售',
        'description': '农夫山泉股份有限公司是中国最大的包装饮用水和饮料企业之一，由钟睒睒于1996年在杭州创立。核心产品包括包装饮用水（农夫山泉，市占率超25%）、茶饮料（东方树叶、茶π）、功能饮料（尖叫）、果汁（NFC）等。农夫山泉以"我们不生产水，我们只是大自然的搬运工"的经典营销和稀缺优质水源资源为核心竞争力，是中国软饮料行业最赚钱的企业之一。',
        'founded_year': 1996, 'headquarters': '杭州', 'employee_count': '约20,000人',
        'is_listed': True, 'stock_code': '9633.HK', 'stock_market': '港交所',
        'website': 'https://www.nongfuspring.com',
        'tags': ['饮料龙头', '港股上市', '消费蓝筹', '高毛利'], 'sort_order': 85,
    },
    {
        'name': '华润啤酒', 'slug': 'crbeer', 'short_name': 'CR Beer',
        'industry': '消费/零售',
        'description': '华润啤酒（控股）有限公司是中国最大的啤酒生产商，成立于1993年，是华润集团旗下核心消费品企业。旗下拥有雪花（全球销量最大的啤酒品牌）、勇闯天涯、马尔斯绿等品牌，并与喜力（Heineken）在中国市场深度合作。华润啤酒通过"3+3+3"战略（高端化、品牌化、数字化）持续推动产品结构升级，在高档啤酒（SuperX、马尔斯绿、喜力）市场不断突破，是中国啤酒行业利润最高的企业之一。',
        'founded_year': 1993, 'headquarters': '北京', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': '0291.HK', 'stock_market': '港交所',
        'website': 'https://www.crbeer.com.cn',
        'tags': ['啤酒龙头', '全球第一', '港股上市', '华润系'], 'sort_order': 80,
    },

    # ==================== 制造/工业（扩展） ====================
    {
        'name': '海尔智家', 'slug': 'haier', 'short_name': 'Haier Smart Home',
        'industry': '制造/工业',
        'description': '海尔智家股份有限公司是全球领先的智能家居解决方案提供商，由张瑞敏于1984年在青岛创立。旗下拥有海尔、卡萨帝（高端）、Leader（年轻化）、GE Appliances（美国）、Fisher & Paykel（新西兰）等七大全球化品牌。海尔在全球拥有10大研发中心、122个制造工厂，产品销往200多个国家和地区。以"人单合一"管理模式和全球化品牌运营著称，连续多年位居全球大家电销量第一。',
        'founded_year': 1984, 'headquarters': '青岛', 'employee_count': '约100,000人',
        'is_listed': True, 'stock_code': '600690.SH / 6690.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.haier.com',
        'tags': ['世界500强', '家电龙头', '全球化', 'A+H上市'], 'sort_order': 95,
    },
    {
        'name': '福耀玻璃', 'slug': 'fuyao', 'short_name': 'Fuyao Glass',
        'industry': '制造/工业',
        'description': '福耀玻璃工业集团股份有限公司是中国最大、全球领先的汽车玻璃制造商，由曹德旺于1987年在福建福清创立。汽车玻璃中国市场占有率超65%，全球市占率超30%，为几乎所有全球主流车企配套（奔驰、宝马、奥迪、特斯拉、丰田等）。福耀在美国、俄罗斯、德国等地设有工厂，是"中国制造"出海的优秀代表。公司以高品质和高研发投入著称，在汽车级浮法玻璃和智能化玻璃领域持续创新。',
        'founded_year': 1987, 'headquarters': '福清（福州）', 'employee_count': '约27,000人',
        'is_listed': True, 'stock_code': '600660.SH / 3606.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.fuyaogroup.com',
        'tags': ['全球第一', '汽车玻璃', 'A+H上市', '中国制造名片'], 'sort_order': 90,
    },
    {
        'name': '大疆创新', 'slug': 'dji', 'short_name': 'DJI',
        'industry': '制造/工业',
        'description': '大疆创新是全球领先的无人机和航拍影像系统制造商，由汪滔于2006年在深圳创立。全球消费级无人机市场份额超过70%，专业级无人机产品广泛应用于影视航拍、农业植保（大疆农业）、测绘巡检、公共安全等领域。大疆以领先的飞控技术、云台稳定技术和图传系统为核心竞争力，员工中超过25%从事研发工作。大疆还布局了运动相机（Osmo Action）、专业电影机（Ronin）等创新品类。',
        'founded_year': 2006, 'headquarters': '深圳', 'employee_count': '约14,000人',
        'is_listed': False, 'stock_code': '', 'stock_market': '',
        'website': 'https://www.dji.com',
        'tags': ['无人机龙头', '全球第一', '未上市', '硬科技'], 'sort_order': 90,
    },
    {
        'name': '京东方', 'slug': 'boe', 'short_name': 'BOE',
        'industry': '制造/工业',
        'description': '京东方科技集团股份有限公司是全球领先的半导体显示技术公司，由王东升于1993年在北京创立。核心产品包括LCD（液晶显示面板，全球出货量第一）、OLED（柔性AMOLED，全球第二仅次于三星）、Mini LED和微显示。京东方为苹果、华为、三星等品牌提供手机和TV屏幕，是中国从"缺芯少屏"到"中国屏"崛起的代表性企业。公司在智慧医疗、物联网等创新领域持续布局。',
        'founded_year': 1993, 'headquarters': '北京', 'employee_count': '约80,000人',
        'is_listed': True, 'stock_code': '000725.SZ / 200725.SZ', 'stock_market': '深交所',
        'website': 'https://www.boe.com',
        'tags': ['面板龙头', 'LCD全球第一', 'A股上市', '高端制造'], 'sort_order': 90,
    },

    # ==================== 能源/电力 ====================
    {
        'name': '国家电网', 'slug': 'state-grid', 'short_name': 'State Grid',
        'industry': '能源',
        'description': '国家电网有限公司是全球最大的公用事业企业，成立于2002年，总部位于北京。负责中国26个省（区、市）的电网建设和运营，供电人口超过11亿。国家电网在特高压输电技术领域全球领先，自主研发的特高压直流输电技术代表世界最高水平。公司经营区覆盖面积占国土面积的88%，年售电量超8万亿千瓦时。国家电网积极推动新型电力系统和能源互联网建设，服务"双碳"目标。',
        'founded_year': 2002, 'headquarters': '北京', 'employee_count': '约870,000人',
        'is_listed': False, 'stock_code': '', 'stock_market': '',
        'website': 'https://www.sgcc.com.cn',
        'tags': ['世界500强', '央企', '全球最大', '特高压', '电网'], 'sort_order': 100,
    },
    {
        'name': '中国石油', 'slug': 'petrochina', 'short_name': 'PetroChina',
        'industry': '能源',
        'description': '中国石油天然气股份有限公司是中国最大的石油和天然气生产商，成立于1999年（母公司中国石油天然气集团公司成立于1988年），总部位于北京。业务涵盖上游（油气勘探开发）、中游（管道运输）和下游（炼油与化工、成品油销售）。中石油拥有全球数一数二的油气储量和产量，运营超过5万公里油气管道。在"一带一路"沿线30多个国家运营油气项目，是中国能源安全的支柱企业。',
        'founded_year': 1999, 'headquarters': '北京', 'employee_count': '约400,000人',
        'is_listed': True, 'stock_code': '601857.SH / 0857.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.petrochina.com.cn',
        'tags': ['世界500强', '油气龙头', '央企', 'AH上市'], 'sort_order': 95,
    },
    {
        'name': '中国石化', 'slug': 'sinopec', 'short_name': 'Sinopec',
        'industry': '能源',
        'description': '中国石油化工股份有限公司是中国最大的炼油和石化产品生产商，成立于2000年，总部位于北京。业务涵盖石油天然气勘探开发、炼油（全球第一的炼油能力）、化工（乙烯产量中国第一）、成品油销售（拥有超过3万座加油站，中国最大）。中石化在氢能、地热、CCUS（碳捕集）等新能源领域积极布局。中石化拥有中国最密集的成品油零售网络，是中国能源化工行业的旗舰企业。',
        'founded_year': 2000, 'headquarters': '北京', 'employee_count': '约350,000人',
        'is_listed': True, 'stock_code': '600028.SH / 0386.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.sinopec.com',
        'tags': ['世界500强', '炼油龙头', '央企', 'AH上市'], 'sort_order': 95,
    },
    {
        'name': '长江电力', 'slug': 'yangtze-power', 'short_name': 'Yangtze Power',
        'industry': '能源',
        'description': '中国长江电力股份有限公司是全球最大的水电上市公司，成立于2002年，总部位于北京。拥有三峡、葛洲坝、溪洛渡、向家坝、乌东德、白鹤滩等世界级水电站（其中白鹤滩是全球第二大水电站）。长江电力总装机容量超7100万千瓦，每年清洁能源发电量超3000亿千瓦时。公司以稳定分红（承诺分红比例不低于70%）和优质资产著称，是A股最具代表性的清洁能源蓝筹股。',
        'founded_year': 2002, 'headquarters': '北京', 'employee_count': '约7,500人',
        'is_listed': True, 'stock_code': '600900.SH', 'stock_market': '上交所',
        'website': 'https://www.cypc.com.cn',
        'tags': ['水电龙头', '全球最大', 'A股上市', '清洁能源'], 'sort_order': 90,
    },
    {
        'name': '隆基绿能', 'slug': 'longi', 'short_name': 'LONGi',
        'industry': '能源',
        'description': '隆基绿能科技股份有限公司是全球领先的太阳能光伏企业，由李振国等于2000年在西安创立。是全球最大的单晶硅片和单晶电池组件制造商，硅片和组件出货量多年位居全球第一。隆基以技术创新驱动发展，是PERC电池技术和双面组件的行业推动者，电池转换效率多次创世界纪录。隆基还积极布局氢能装备，推动"光伏+储能+氢能"的清洁能源生态。',
        'founded_year': 2000, 'headquarters': '西安', 'employee_count': '约60,000人',
        'is_listed': True, 'stock_code': '601012.SH', 'stock_market': '上交所',
        'website': 'https://www.longi.com',
        'tags': ['光伏龙头', '全球第一', 'A股上市', '新能源'], 'sort_order': 95,
    },

    # ==================== 通信（扩展） ====================
    {
        'name': '中国电信', 'slug': 'chinatelecom', 'short_name': 'China Telecom',
        'industry': '通信',
        'description': '中国电信集团有限公司是中国三大电信运营商之一，成立于2002年，总部位于北京。拥有固网、移动通信、卫星通信和互联网接入等全业务牌照，宽带用户超过2亿。中国电信在天翼云（政务云市场第一）、5G定制网、量子通信和卫星通信（承接中国卫通业务）等创新领域领先同业。公司是A+H股上市的央企通信巨头，近年来在产业数字化领域高速增长。',
        'founded_year': 2002, 'headquarters': '北京', 'employee_count': '约400,000人',
        'is_listed': True, 'stock_code': '601728.SH / 0728.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.chinatelecom.com.cn',
        'tags': ['世界500强', '央企', '通信巨头', '云服务', 'A+H上市'], 'sort_order': 90,
    },
    {
        'name': '中国联通', 'slug': 'chinaunicom', 'short_name': 'China Unicom',
        'industry': '通信',
        'description': '中国联合网络通信集团有限公司是中国三大电信运营商之一，成立于1994年，总部位于北京。拥有移动通信（沃品牌）、固网宽带、企业专线和数字化服务等业务。联通以"混改"（百度、阿里、腾讯、京东等互联网企业战略入股）开创央企改革先河。联通在物联网（连接数超4亿）、大数据和5G工业互联网等创新领域积极布局，是与互联网生态融合最深入的电信运营商。',
        'founded_year': 1994, 'headquarters': '北京', 'employee_count': '约240,000人',
        'is_listed': True, 'stock_code': '600050.SH / 0762.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.chinaunicom.com.cn',
        'tags': ['央企', '通信巨头', '混合所有制', 'A+H上市'], 'sort_order': 85,
    },

    # ==================== 物流（扩展） ====================
    {
        'name': '中通快递', 'slug': 'zto', 'short_name': 'ZTO Express',
        'industry': '物流',
        'description': '中通快递（开曼）有限公司是中国领先的快递物流企业，由赖梅松等于2002年在上海创立。以"同建共享"的加盟制模式实现高速扩张，市场份额超过22%，是中国快递业务量第一的企业（年包裹量超300亿件）。中通以成本效率和规模优势为核心竞争力，拥有超过3万个服务网点。公司在纽交所和港交所双重上市，是中国快递行业盈利能力最强的企业之一。',
        'founded_year': 2002, 'headquarters': '上海', 'employee_count': '约30,000人（平台+加盟超200万人）',
        'is_listed': True, 'stock_code': 'ZTO / 2057.HK', 'stock_market': 'NYSE / 港交所',
        'website': 'https://www.zto.com',
        'tags': ['快递龙头', '行业第一', '美股+港股上市'], 'sort_order': 80,
    },
    {
        'name': '京东物流', 'slug': 'jd-logistics', 'short_name': 'JD Logistics',
        'industry': '物流',
        'description': '京东物流股份有限公司是中国领先的技术驱动型供应链解决方案和物流服务商，起源于2007年京东集团自建物流，2017年独立运营。拥有中国最大的自营仓储网络之一（超1500个仓库，仓储面积超3000万平方米），提供仓储、运输、配送、大件物流、冷链和跨境物流等一体化服务。京东物流以"次日达/当日达"的高标准时效服务著称，服务覆盖全国99%以上区县。',
        'founded_year': 2017, 'headquarters': '北京', 'employee_count': '约400,000人',
        'is_listed': True, 'stock_code': '2618.HK', 'stock_market': '港交所',
        'website': 'https://www.jdl.com',
        'tags': ['供应链物流', '京东系', '港股上市', '仓配一体'], 'sort_order': 80,
    },

    # ==================== 传媒/娱乐 ====================
    {
        'name': '分众传媒', 'slug': 'focusmedia', 'short_name': 'Focus Media',
        'industry': '传媒/娱乐',
        'description': '分众传媒信息技术股份有限公司是中国最大的生活圈媒体平台，由江南春于2003年在上海创立。核心业务包括电梯电视媒体（覆盖超260个城市）、电梯海报媒体和影院银幕广告媒体。分众占领了中国城市主流消费人群必经的电梯场景，日均触达超4亿城市主流人群。公司是品牌广告投放的必选渠道之一，以精准触达和强制观看的媒介特性著称，是A股传媒板块市值最大的公司之一。',
        'founded_year': 2003, 'headquarters': '上海', 'employee_count': '约8,000人',
        'is_listed': True, 'stock_code': '002027.SZ', 'stock_market': '深交所',
        'website': 'https://www.focusmedia.cn',
        'tags': ['传媒龙头', '梯媒第一', 'A股上市'], 'sort_order': 75,
    },
    {
        'name': '阅文集团', 'slug': 'yuewen', 'short_name': 'China Literature',
        'industry': '传媒/娱乐',
        'description': '阅文集团是中国最大的数字阅读和文学IP培育平台，由腾讯文学和盛大文学于2015年合并成立，总部位于上海。旗下拥有起点中文网、QQ阅读、红袖添香、潇湘书院等品牌，拥有超过1000万部作品和数百万创作者。阅文是中国最大的文学IP孵化平台，《庆余年》《赘婿》《斗罗大陆》等现象级IP均源自阅文。公司以"内容+IP运营+影视改编"的全产业链模式，推动中国网络文学价值的最大化。',
        'founded_year': 2015, 'headquarters': '上海', 'employee_count': '约2,000人',
        'is_listed': True, 'stock_code': '0772.HK', 'stock_market': '港交所',
        'website': 'https://www.yuewen.com',
        'tags': ['数字阅读龙头', '文学IP', '腾讯系', '港股上市'], 'sort_order': 75,
    },
    {
        'name': '芒果超媒', 'slug': 'mango', 'short_name': 'Mango Excellent Media',
        'industry': '传媒/娱乐',
        'description': '芒果超媒股份有限公司是中国领先的新媒体平台，前身为湖南广播电视台旗下快乐购，2018年重组更名，总部位于长沙。核心资产芒果TV是中国唯一盈利的长视频平台，以自制综艺（《乘风破浪》《披荆斩棘》《歌手》）和剧集为核心竞争力。芒果超媒背靠湖南广电的内容制作优势，在青春、女性、综艺赛道拥有独特竞争壁垒，是A股最具代表性的国有新媒体企业。',
        'founded_year': 2005, 'headquarters': '长沙', 'employee_count': '约5,000人',
        'is_listed': True, 'stock_code': '300413.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.mgtv.com',
        'tags': ['新媒体龙头', '长视频', 'A股上市', '湖南广电'], 'sort_order': 80,
    },
    {
        'name': '光线传媒', 'slug': 'enlightmedia', 'short_name': 'Enlight Media',
        'industry': '传媒/娱乐',
        'description': '北京光线传媒股份有限公司是中国领先的综合性影视内容公司，由王长田于1998年在北京创立。业务涵盖电影投资制作发行、电视剧/网剧制作、艺人经纪和动漫（子公司彩条屋出品了《哪吒之魔童降世》等爆款动画电影）。光线传媒是中国电影行业最具影响力的民营公司之一，累计出品影片超过150部，总票房近500亿元。在动画电影领域，光线是中国最成功的投资方和出品方。',
        'founded_year': 1998, 'headquarters': '北京', 'employee_count': '约1,500人',
        'is_listed': True, 'stock_code': '300251.SZ', 'stock_market': '深交所（创业板）',
        'website': 'https://www.enlightmedia.cn',
        'tags': ['影视龙头', '动画电影', 'A股上市'], 'sort_order': 75,
    },

    # ==================== 游戏 ====================
    {
        'name': '米哈游', 'slug': 'mihoyo', 'short_name': 'miHoYo',
        'industry': '互联网/科技',
        'description': '米哈游（miHoYo）是中国领先的游戏开发与动漫科技公司，由蔡浩宇、刘伟、罗宇皓于2012年在上海创立。以《崩坏》系列、《原神》（全球现象级开放世界RPG，上线两年收入超40亿美元）和《崩坏：星穹铁道》闻名。米哈游以"技术宅拯救世界"为使命，坚持精品路线和全球化策略，是中国游戏行业最成功的内容驱动型企业。《原神》以中国文化元素融入全球流行叙事，是中国文化出海的标志性案例。',
        'founded_year': 2012, 'headquarters': '上海', 'employee_count': '约7,000人',
        'is_listed': False, 'stock_code': '', 'stock_market': '',
        'website': 'https://www.mihoyo.com',
        'tags': ['游戏巨头', '全球爆款', '未上市', '文化出海'], 'sort_order': 90,
    },
    {
        'name': '三七互娱', 'slug': '37games', 'short_name': '37 Interactive',
        'industry': '互联网/科技',
        'description': '三七互娱网络科技集团股份有限公司是中国领先的游戏发行和研发公司，由李逸飞等于2011年在广州创立。业务覆盖移动游戏和网页游戏的研发、发行及运营，在模拟经营、SLG（策略游戏）、MMORPG等多品类具有优势。三七互娱以精准买量和大数据运营著称，在中国和全球市场同时发力，海外收入占比超30%，是中国游戏出海收入规模最大的企业之一。',
        'founded_year': 2011, 'headquarters': '广州', 'employee_count': '约5,000人',
        'is_listed': True, 'stock_code': '002555.SZ', 'stock_market': '深交所',
        'website': 'https://www.37.com',
        'tags': ['游戏发行', '出海领先', 'A股上市'], 'sort_order': 75,
    },
    # ==================== 房地产/建筑（扩展） ====================
    {
        'name': '中国建筑', 'slug': 'cscec', 'short_name': 'CSCEC',
        'industry': '房地产/建筑',
        'description': '中国建筑股份有限公司是中国最大的建筑企业，是全球规模最大的工程承包商之一，由中国建筑工程总公司于2007年整体重组设立。业务涵盖房屋建筑、基础设施建设、房地产开发与投资、勘察设计等。旗下拥有中建一到八局、中海地产等核心子公司。中国建筑在超高层建筑、大型公共建筑和基础设施领域具有世界级实力，承建了深圳平安金融中心、北京中信大厦等地标性建筑。',
        'founded_year': 2007, 'headquarters': '北京', 'employee_count': '约380,000人',
        'is_listed': True, 'stock_code': '601668.SH', 'stock_market': '上交所',
        'website': 'https://www.cscec.com.cn',
        'tags': ['世界500强', '建筑龙头', '央企', 'A股上市'], 'sort_order': 95,
    },
    {
        'name': '保利发展', 'slug': 'poly', 'short_name': 'Poly Developments',
        'industry': '房地产/建筑',
        'description': '保利发展控股集团股份有限公司是中国领先的房地产开发商，成立于1992年，是中国保利集团旗下核心地产平台，总部位于广州。以"和者筑善"为品牌理念，业务涵盖住宅开发、商业运营、物业服务等。保利在行业下行周期中展现了央企稳健优势，排名持续跃升至行业前3。公司以高品质产品和高信用评级著称，是房地产行业中信用资质最优的头部企业之一。',
        'founded_year': 1992, 'headquarters': '广州', 'employee_count': '约60,000人',
        'is_listed': True, 'stock_code': '600048.SH', 'stock_market': '上交所',
        'website': 'https://www.polycn.com',
        'tags': ['央企地产', '行业前三', 'A股上市'], 'sort_order': 80,
    },

    # ==================== 软件/企业服务 ====================
    {
        'name': '用友网络', 'slug': 'yonyou', 'short_name': 'Yonyou',
        'industry': '互联网/科技',
        'description': '用友网络科技股份有限公司是中国最大的企业级管理软件和云服务提供商，由王文京于1988年在北京创立。从财务软件起家，发展为覆盖ERP（企业资源计划）、CRM、HRM、采购、制造等全场景的SaaS和PaaS（用友BIP商业创新平台）服务商。用友服务了中国超过500万家企业客户，在企业数智化转型时代积极推动云端化和平台化战略，是中国企业服务市场的领军企业。',
        'founded_year': 1988, 'headquarters': '北京', 'employee_count': '约20,000人',
        'is_listed': True, 'stock_code': '600588.SH', 'stock_market': '上交所',
        'website': 'https://www.yonyou.com',
        'tags': ['企业服务龙头', 'SaaS', 'A股上市', '企业数智化'], 'sort_order': 80,
    },
    {
        'name': '金山办公', 'slug': 'kingsoft-office', 'short_name': 'Kingsoft Office',
        'industry': '互联网/科技',
        'description': '北京金山办公软件股份有限公司是中国领先的办公软件和云办公服务提供商，由雷军等于1988年创立（WPS Office起源），总部位于北京。核心产品WPS Office拥有超过5亿月活用户，是中国市场上唯一能够与微软Office正面竞争的国产办公套件。金山办公以"云+端"一体化战略，在政企办公国产替代领域占据绝对优势（"信创"核心标的），是中国基础软件自主可控的代表性企业。',
        'founded_year': 1988, 'headquarters': '北京', 'employee_count': '约4,000人',
        'is_listed': True, 'stock_code': '688111.SH', 'stock_market': '上交所（科创板）',
        'website': 'https://www.wps.cn',
        'tags': ['办公软件龙头', '国产替代', '科创板', '信创'], 'sort_order': 85,
    },
    {
        'name': '广联达', 'slug': 'glodon', 'short_name': 'Glodon',
        'industry': '互联网/科技',
        'description': '广联达科技股份有限公司是中国建筑行业信息化和数字化的领军企业，由刁志中于1998年在北京创立。核心产品涵盖工程造价软件（中国市占率第一）、BIM（建筑信息模型）软件、智慧工地和数字建筑平台。广联达以"让每一个工程项目成功"为使命，是中国建筑行业从"CAD图纸"走向"数字化建造"的技术推动者。公司以高研发投入（占营收约30%）和平台化战略，把握建筑业数字化转型的巨大市场。',
        'founded_year': 1998, 'headquarters': '北京', 'employee_count': '约8,000人',
        'is_listed': True, 'stock_code': '002410.SZ', 'stock_market': '深交所',
        'website': 'https://www.glodon.com',
        'tags': ['建筑IT龙头', 'BIM', 'A股上市', '数字化'], 'sort_order': 75,
    },

    # ==================== 化工 ====================
    {
        'name': '万华化学', 'slug': 'wanhua', 'short_name': 'Wanhua Chemical',
        'industry': '化工',
        'description': '万华化学集团股份有限公司是全球领先的化工新材料公司，由丁建生于1978年在山东烟台创立。是全球最大的MDI（聚氨酯关键原料）供应商，全球市场份额超过28%。从MDI起步，万华已发展为涵盖聚氨酯、石化、精细化学和新兴材料（电池材料、半导体化学品）的综合性化工巨头。万华以自主创新为核心驱动力，打破跨国公司MDI技术垄断，被誉为"中国化工界的华为"。',
        'founded_year': 1978, 'headquarters': '烟台', 'employee_count': '约30,000人',
        'is_listed': True, 'stock_code': '600309.SH', 'stock_market': '上交所',
        'website': 'https://www.whchem.com',
        'tags': ['化工龙头', 'MDI全球第一', 'A股上市', '自主创新'], 'sort_order': 90,
    },
    {
        'name': '恒力石化', 'slug': 'hengli', 'short_name': 'Hengli Petrochemical',
        'industry': '化工',
        'description': '恒力石化股份有限公司是中国领先的石化全产业链企业，是恒力集团旗下核心上市平台，起源于1994年成立的吴江化纤织造厂。拥有从"原油-芳烃/烯烃-PTA-聚酯-民用丝/工业丝/薄膜"的完整产业链，是全球最大的PTA（精对苯二甲酸）生产商之一。恒力在大连长兴岛拥有世界级的2000万吨/年炼化一体化装置，是中国民营炼化（大炼化）龙头企业的代表。',
        'founded_year': 1994, 'headquarters': '大连 / 苏州', 'employee_count': '约80,000人（集团）',
        'is_listed': True, 'stock_code': '600346.SH', 'stock_market': '上交所',
        'website': 'https://www.hengliinc.com',
        'tags': ['民营炼化龙头', '全产业链', 'A股上市'], 'sort_order': 85,
    },

    # ==================== 钢铁/金属 ====================
    {
        'name': '宝钢股份', 'slug': 'baosteel', 'short_name': 'Baosteel',
        'industry': '钢铁/金属',
        'description': '宝山钢铁股份有限公司是中国最大、最现代化的钢铁联合企业，是宝武集团（全球第一大钢铁集团）旗下核心上市平台，由最初宝钢总厂于1978年在上海创立。产品涵盖汽车板（中国市场占有率超50%）、硅钢（电工钢，用于变压器和新能源汽车电机）、管线钢、家电用钢等高端钢铁产品。宝钢股份以高端化、智能化和绿色制造引领中国钢铁工业转型升级。',
        'founded_year': 1978, 'headquarters': '上海', 'employee_count': '约80,000人',
        'is_listed': True, 'stock_code': '600019.SH', 'stock_market': '上交所',
        'website': 'https://www.baosteel.com',
        'tags': ['钢铁龙头', '全球第一', 'A股上市', '央企', '高端制造'], 'sort_order': 90,
    },
    {
        'name': '紫金矿业', 'slug': 'zijin', 'short_name': 'Zijin Mining',
        'industry': '钢铁/金属',
        'description': '紫金矿业集团股份有限公司是中国领先的以黄金及基本金属矿产资源勘查和开发为主的矿业集团，由陈景河于1993年在福建龙岩创立。是中国最大的矿产金和矿产铜生产企业之一，铜产量位居中国第一、全球前列。紫金在海外拥有多个世界级矿业项目（刚果（金）卡莫阿铜矿、塞尔维亚佩吉铜金矿等），是走出去最成功的中国矿业企业之一。公司以成本控制能力和找矿勘探核心技术著称。',
        'founded_year': 1993, 'headquarters': '上杭（龙岩）', 'employee_count': '约50,000人',
        'is_listed': True, 'stock_code': '601899.SH / 2899.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.zijinmining.com',
        'tags': ['矿业龙头', '全球化', 'A+H上市', '黄金/铜'], 'sort_order': 85,
    },

    # ==================== 航空航天/军工 ====================
    {
        'name': '中国商飞', 'slug': 'comac', 'short_name': 'COMAC',
        'industry': '航空航天/军工',
        'description': '中国商用飞机有限责任公司是中国实施国家大型客机项目的核心企业，于2008年在上海成立。承担C919干线客机（国产大飞机，已交付运营）、ARJ21支线客机和C929宽体客机（与俄罗斯合作）的研制任务。商飞是中国民用航空工业由大转强的标志性企业，C919打破波音和空客双寡头格局，标志着中国进入全球民用航空制造竞争行列。',
        'founded_year': 2008, 'headquarters': '上海', 'employee_count': '约15,000人',
        'is_listed': False, 'stock_code': '', 'stock_market': '',
        'website': 'https://www.comac.cc',
        'tags': ['大飞机', '国家战略', '未上市', '央企', '高端制造'], 'sort_order': 95,
    },
    {
        'name': '中航沈飞', 'slug': 'avic-shenyang', 'short_name': 'AVIC Shenyang',
        'industry': '航空航天/军工',
        'description': '中航沈飞股份有限公司是中国领先的战斗机研制生产基地，隶属于中国航空工业集团，总部位于沈阳。核心产品包括歼-15舰载战斗机（中国航母主力舰载机）、歼-16多用途战斗机和FC-31"鹘鹰"隐形战斗机。沈飞被誉为"中国歼击机的摇篮"，是中国空军和海军航空兵最核心的装备供应商之一，代表了航空工业主机单位的最高水平。',
        'founded_year': 1951, 'headquarters': '沈阳', 'employee_count': '约15,000人',
        'is_listed': True, 'stock_code': '600760.SH', 'stock_market': '上交所',
        'website': 'https://www.avic.com',
        'tags': ['军工龙头', '战斗机', 'A股上市', '央企'], 'sort_order': 85,
    },
    {
        'name': '航天科技', 'slug': 'casc', 'short_name': 'CASC',
        'industry': '航空航天/军工',
        'description': '中国航天科技集团有限公司是中国航天事业的国家队，承担了载人航天、月球探测（嫦娥工程）、北斗导航系统、火星探测（天问一号）和高分专项等国家重大航天工程任务。是中国长征系列运载火箭的研制单位，也是卫星、空间站和深空探测器的核心研制方。航天科技是"两弹一星"精神和中国航天事业的继承者，在火箭发射次数方面多年来位居全球第一。',
        'founded_year': 1999, 'headquarters': '北京', 'employee_count': '约170,000人',
        'is_listed': True, 'stock_code': '600118.SH（中国卫星等多家上市子公司）', 'stock_market': '上交所等（多家子公司上市）',
        'website': 'https://www.spacechina.com',
        'tags': ['航天龙头', '国家战略', '央企', '高端制造'], 'sort_order': 95,
    },

    # ==================== 环保/新能源 ====================
    {
        'name': '三峡能源', 'slug': 'three-gorges-energy', 'short_name': 'Three Gorges Energy',
        'industry': '能源',
        'description': '中国三峡新能源（集团）股份有限公司是中国领先的清洁能源运营商，是中国长江三峡集团旗下新能源业务上市平台。业务涵盖风电（陆上+海上）、光伏发电和水电的开发和运营。三峡能源海上风电装机规模位居中国第一，总装机容量超3000万千瓦。公司是中国"双碳"战略的核心产业载体之一，持续通过自主开发和并购扩张清洁能源资产规模。',
        'founded_year': 1980, 'headquarters': '北京', 'employee_count': '约8,000人',
        'is_listed': True, 'stock_code': '600905.SH', 'stock_market': '上交所',
        'website': 'https://www.ctgne.com',
        'tags': ['新能源运营商', '海上风电', 'A股上市', '央企'], 'sort_order': 80,
    },
    {
        'name': '通威股份', 'slug': 'tongwei', 'short_name': 'Tongwei',
        'industry': '能源',
        'description': '通威股份有限公司是全球领先的水产饲料和光伏新能源企业，由刘汉元于1982年在四川成都创立。在光伏领域，通威是全球最大的太阳能电池片制造商（产能超90GW）和高纯晶硅生产商之一。同时，通威是全球最大的水产饲料生产企业，在饲料行业拥有领先地位。"渔业+光伏"的"渔光一体"模式是通威的独特创新，实现了土地的高效复合利用。',
        'founded_year': 1982, 'headquarters': '成都', 'employee_count': '约35,000人',
        'is_listed': True, 'stock_code': '600438.SH', 'stock_market': '上交所',
        'website': 'https://www.tongwei.com.cn',
        'tags': ['光伏龙头', '电池片第一', '水产饲料', 'A股上市'], 'sort_order': 85,
    },

    # ==================== 交通运输 ====================
    {
        'name': '中远海控', 'slug': 'cosco', 'short_name': 'COSCO SHIPPING',
        'industry': '交通运输',
        'description': '中远海运控股股份有限公司是中国最大的集装箱航运和码头运营商，是全球第四大集装箱班轮公司。旗下中远海运集运和中远海运港口运营超400艘集装箱船舶，航线覆盖全球。中远海控是中国远洋海运集团旗下的核心上市旗舰，在"一带一路"沿线港口（希腊比雷埃夫斯港等）拥有战略投资布局。公司是全球航运市场最核心的参与者之一，代表中国参与全球海洋运输竞争。',
        'founded_year': 2005, 'headquarters': '上海', 'employee_count': '约100,000人（集团）',
        'is_listed': True, 'stock_code': '601919.SH / 1919.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.coscoshipping.com',
        'tags': ['航运龙头', '央企', '全球化', 'A+H上市'], 'sort_order': 85,
    },
    {
        'name': '中国中车', 'slug': 'crrc', 'short_name': 'CRRC',
        'industry': '交通运输',
        'description': '中国中车股份有限公司是全球最大的轨道交通装备供应商，由中国南车和中国北车于2015年合并成立，总部位于北京。产品涵盖高速动车组（"复兴号"系列）、城轨地铁车辆、机车、货车和轨道交通核心零部件。中车在高铁技术领域拥有完全自主知识产权，代表中国高端制造的全球名片。公司产品出口100多个国家和地区，是"中国制造2025"的核心旗舰企业。',
        'founded_year': 2015, 'headquarters': '北京', 'employee_count': '约170,000人',
        'is_listed': True, 'stock_code': '601766.SH / 1766.HK', 'stock_market': '上交所 / 港交所',
        'website': 'https://www.crrcgc.cc',
        'tags': ['世界500强', '高铁龙头', '央企', 'A+H上市', '中国制造名片'], 'sort_order': 95,
    },
]


# 行业名映射（展示名 → classifier 名）
INDUSTRY_TO_CLASSIFIER = {
    '互联网/科技': '信息传输/软件/IT',
    '金融': '金融业',
    '汽车/新能源': '制造业',
    '半导体/芯片': '制造业',
    '医疗健康': '医疗健康',
    '通信': '信息传输/软件/IT',
    '消费/零售': '批发/零售/电商',
    '房地产/建筑': '房地产/建筑',
    '制造/工业': '制造业',
    '物流': '交通运输/物流',
    '教育/培训': '教育/培训',
    'AI/大模型': '信息传输/软件/IT',
    '能源': '能源/环保',
    '传媒/娱乐': '文化/传媒/娱乐',
    '化工': '制造业',
    '钢铁/金属': '制造业',
    '航空航天/军工': '制造业',
    '交通运输': '交通运输/物流',
}

# 公司名称后缀（用于生成规范化短名称）
_COMPANY_SUFFIXES = [
    '股份有限公司', '有限责任公司', '有限公司', '集团', '控股',
    '技术有限公司', '科技有限公司', '（集团）', '(集团)',
    '国际控股有限公司', '（开曼）有限公司', '(开曼)有限公司',
    '（北京）有限公司', '（上海）有限公司', '（深圳）有限公司',
    '（杭州）有限公司', '（广州）有限公司',
]


def _normalize_company_name(name):
    """从公司全称中提取简短匹配名"""
    result = name
    for suffix in sorted(_COMPANY_SUFFIXES, key=len, reverse=True):
        result = result.replace(suffix, '')
    # 移除末尾的括号内容
    import re
    result = re.sub(r'（[^）]*）$', '', result)
    result = re.sub(r'\([^)]*\)$', '', result)
    return result.strip()


class Command(BaseCommand):
    help = '导入各行业中上及头部企业种子数据（公司介绍含真实信息）'

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0

        for item in COMPANIES_DATA:
            # 自动填充 classifier_industry
            item['classifier_industry'] = INDUSTRY_TO_CLASSIFIER.get(
                item['industry'], item['industry']
            )
            # 自动生成 normalized_name
            item['normalized_name'] = _normalize_company_name(item['name'])

            obj, created = Company.objects.update_or_create(
                slug=item['slug'],
                defaults=item,
            )
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(
                    f'  [NEW] {item["name"]} ({item["industry"]} → {item["classifier_industry"]})'
                ))
            else:
                updated_count += 1
                self.stdout.write(self.style.WARNING(
                    f'  [UPD] {item["name"]} ({item["industry"]} → {item["classifier_industry"]})'
                ))

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Seed data done! Created: {created_count}, Updated: {updated_count}, Total: {len(COMPANIES_DATA)} companies.'
        ))
        self.stdout.write('')
        self.stdout.write('Hint: put company logos to media/companies/logos/')
        self.stdout.write('  Naming: {slug}.png (e.g. alibaba.png, tencent.png)')

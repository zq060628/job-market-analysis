"""
综合企业Logo下载 — 多策略获取真实官网图标
策略: Simple Icons CDN > 直连favicon > HTML解析 > 备用URL > 保留SVG
运行: python manage.py download_real_logos
"""
import os, re, requests
from io import BytesIO
from urllib.parse import urljoin, urlparse
from PIL import Image

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from apps.companies.models import Company

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8',
}

# Simple Icons CDN映射 (slug -> simple-icons slug)
SIMPLE_ICONS_MAP = {
    'alibaba': 'alibabadotcom',
    'baidu': 'baidu',
    'huawei': 'huawei',
    'bytedance': 'bytedance',
    'xiaomi': 'xiaomi',
    'meituan': 'meituan',
    'kuaishou': 'kuaishou',
    'bilibili': 'bilibili',
    'tripcom': 'tripdotcom',
    'dji': 'dji',
    'mihoyo': 'mihoyo',
    'tencent': 'tencentqq',
    'anta': 'anta',
}

# 已验证可用的直连 favicon URL
KNOWN_FAVICONS = {
    'vipshop': 'https://www.vip.com/favicon.ico',
    'jd': 'https://www.jd.com/favicon.ico',
    'pinduoduo': 'https://www.pinduoduo.com/favicon.png',
    'netease': 'https://www.tencent.com/favicon.ico',  # 网易已存在logo
    'boc': 'https://www.boc.cn/favicon.ico',
    'icbc': 'https://www.icbc.com.cn/favicon.ico',
    'ccb': 'https://www.ccb.com/favicon.ico',
    'cib': 'https://www.cib.com.cn/favicon.ico',
    'pingan': 'https://www.pingan.com/favicon.ico',
    'eastmoney': 'https://www.eastmoney.com/favicon.ico',
    'huatai': 'https://www.htsc.com.cn/favicon.ico',
    'petrochina': 'https://www.petrochina.com.cn/favicon.ico',
    'byd': 'https://www.byd.com/static_material/byd/cn/images/favicon.ico',
    'geely': 'https://www.geely.com/favicon.ico',
    'gwm': 'https://www.gwm.com.cn/favicon.ico',
    'xpeng': 'https://www.xiaopeng.com/favicon.ico',
    'sungrow': 'https://www.sungrowpower.com/favicon.ico',
    'longi': 'https://www.longi.com/favicon.ico',
    'midea': 'https://cn-res.midea.com/etc.clientlibs/mideacn-aem/clientlibs/clientlib-site/resources/img/common/favicon.ico',
    'haier': 'https://www.haier.com/favicon.ico',
    'boe': 'https://www.boe.com/favicon.ico',
    'didi': 'https://website.didiglobal.com/DDlogo.ico',
    'moutai': 'https://www.moutaichina.com/mtjt/imageDir/siteIcon.ico',
    'crrc': 'https://www.crrcgc.cc/uiFramework/commonResource/image/siteIcon.ico',
    'comac': 'https://www.comac.cc/favicon.ico',
    'zto': 'https://www.zto.com/favicon.ico',
    'baosteel': 'https://www.baosteel.com/favicon.ico',
    'zijin': 'https://www.zijinmining.com/favicon.ico',
    'focusmedia': 'https://www.focusmedia.cn/favicon.ico',
    'mango': 'https://www.mgtv.com/favicon.ico',
    'aier-eye': 'https://www.aierchina.com/favicon.ico',
    'bgi-genomics': 'https://www.bgi.com/favicon.ico',
    'wps': 'https://www.wps.cn/favicon.ico',  # kingsoft-office
    'glodon': 'https://www.glodon.com/favicon.ico',
    'ametech': 'https://www.amec-inc.com/favicon.ico',
    '37games': 'https://www.37.com/favicon.ico',
}

# 手动搜集的备用URL（需follow redirect或特殊路径）
FALLBACK_URLS = {
    'fuyao': ['https://www.fuyaogroup.com/favicon.ico', 'https://fuyaogroup.com/favicon.ico'],
    'sinopec': ['https://www.sinopecgroup.com/favicon.ico', 'https://sinopec.com/favicon.ico'],
    'cosco': ['https://www.coscoshipping.com/favicon.ico'],
    'tongwei': ['https://www.tongwei.com.cn/favicon.ico', 'https://tongwei.com/favicon.ico'],
    'ctgne': ['https://www.ctgne.com/favicon.ico', 'https://ctgne.com/favicon.ico'],
    'yuewen': ['https://www.yuewen.com/favicon.ico', 'https://yuewen.com/favicon.ico'],
    'yonyou': ['https://www.yonyou.com/favicon.ico', 'https://yonyou.com/favicon.ico'],
    'naura': ['https://www.naura.com/favicon.ico', 'https://naura.com/favicon.ico'],
    'seres': ['https://www.seres.com/favicon.ico', 'https://seres.cn/favicon.ico'],
    'cscec': ['https://www.cscec.com.cn/favicon.ico', 'https://cscec.com/favicon.ico'],
    'poly': ['https://www.polycn.com/favicon.ico', 'https://polycn.com/favicon.ico'],
    'crbeer': ['https://www.crbeer.com.cn/favicon.ico', 'https://crbeer.com/favicon.ico'],
    'chinaunicom': ['https://www.chinaunicom.com.cn/favicon.ico'],
    'chinatelecom': ['https://www.chinatelecom.com.cn/favicon.ico', 'https://189.cn/favicon.ico'],
    'chinalife': ['https://www.chinalife.com.cn/favicon.ico', 'https://echinalife.com/favicon.ico'],
    'state-grid': ['https://www.sgcc.com.cn/favicon.ico'],
    'yangtze-power': ['https://www.cypc.com.cn/favicon.ico'],
    'wanhua': ['https://www.whchem.com/favicon.ico'],
    'hengli': ['https://www.hengliinc.com/favicon.ico'],
    'hua-hong': ['https://www.huahonggrace.com/favicon.ico'],
    'unisplendour': ['https://www.unisplendour.com/favicon.ico'],
    'gigadevice': ['https://www.gigadevice.com/favicon.ico'],
    'beigene': ['https://www.beigene.com.cn/favicon.ico', 'https://beigene.com/favicon.ico'],
    'pianzaihuang': ['https://www.pzh.com.cn/favicon.ico', 'https://zzpzh.com/favicon.ico'],
    'yili': ['https://www.yili.com/favicon.ico', 'https://yili.com/favicon.ico'],
    'mengniu': ['https://www.mengniu.com.cn/favicon.ico'],
    'haitian': ['https://www.haitian-food.com/favicon.ico'],
    'nongfuspring': ['https://www.nongfuspring.com/favicon.ico'],
    'enlightmedia': ['https://www.enlightmedia.cn/favicon.ico'],
    'kingsoft-office': ['https://www.wps.cn/favicon.ico'],
    'avic-shenyang': ['https://www.avic.com/favicon.ico'],
    'casc': ['https://www.spacechina.com/favicon.ico'],
    'jd-logistics': ['https://www.jdl.com/favicon.ico'],
    'three-gorges-energy': ['https://www.ctgne.com/favicon.ico'],
}


def download_raw(url, timeout=12):
    """下载原始图片字节"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if resp.status_code == 200 and len(resp.content) >= 200:
            return resp.content
    except Exception:
        pass
    return None


def content_to_png(raw_bytes):
    """将任意图片格式转为PNG字节"""
    try:
        img = Image.open(BytesIO(raw_bytes))
        buf = BytesIO()
        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGBA')
        else:
            img = img.convert('RGB')
        img.save(buf, 'PNG')
        return buf.getvalue()
    except Exception:
        return raw_bytes


def get_svg_from_simpleicons(si_slug):
    """从Simple Icons CDN下载SVG"""
    url = f'https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/{si_slug}.svg'
    raw = download_raw(url)
    return raw


def find_favicon_in_html(domain):
    """爬取首页HTML解析favicon链接"""
    try:
        resp = requests.get(f'https://www.{domain}/', headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml',
        }, timeout=10, allow_redirects=True)
        if resp.status_code == 200:
            patterns = [
                r'<link[^>]+rel=["\'](?:shortcut\s+)?icon["\'][^>]+href=["\']([^"\']+)',
                r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\'](?:shortcut\s+)?icon["\']',
            ]
            for pattern in patterns:
                m = re.search(pattern, resp.text, re.IGNORECASE)
                if m:
                    return urljoin(resp.url, m.group(1))
    except Exception:
        pass
    return None


class Command(BaseCommand):
    help = '多策略下载真实企业Logo图标'

    def handle(self, *args, **options):
        companies = list(Company.objects.all())
        # 只处理当前是SVG占位图标的（不覆盖已有的真实PNG图标）
        companies = [c for c in companies if c.logo and c.logo.name.endswith('.svg')]
        total = len(companies)
        success = 0

        self.stdout.write(f'Processing {total} companies...')
        self.stdout.write('')

        for company in companies:
            slug = company.slug
            name = company.name
            self.stdout.write(f'[{slug}] {name}', ending='')

            raw = None
            source = ''

            # 策略1: Simple Icons CDN (SVG -> 转PNG)
            if slug in SIMPLE_ICONS_MAP:
                raw = get_svg_from_simpleicons(SIMPLE_ICONS_MAP[slug])
                if raw:
                    raw = content_to_png(raw)
                    source = f'SimpleIcons:{SIMPLE_ICONS_MAP[slug]}'

            # 策略2: 已验证直连URL
            if not raw and slug in KNOWN_FAVICONS:
                raw = download_raw(KNOWN_FAVICONS[slug])
                if raw:
                    raw = content_to_png(raw)
                    source = f'direct:{KNOWN_FAVICONS[slug][:60]}'

            # 策略3: 备用URLs
            if not raw and slug in FALLBACK_URLS:
                for url in FALLBACK_URLS[slug]:
                    raw = download_raw(url)
                    if raw:
                        raw = content_to_png(raw)
                        source = f'fallback:{url[:60]}'
                        break

            # 策略4: 从官网HTML解析favicon
            if not raw and company.website:
                domain = urlparse(company.website).netloc.replace('www.', '')
                if domain:
                    icon_url = find_favicon_in_html(domain)
                    if icon_url:
                        raw = download_raw(icon_url)
                        if raw:
                            raw = content_to_png(raw)
                            source = f'html:{icon_url[:60]}'

            # 策略5: 官网 /favicon.ico
            if not raw and company.website:
                domain = urlparse(company.website).netloc.replace('www.', '')
                if domain:
                    raw = download_raw(f'https://www.{domain}/favicon.ico')
                    if raw:
                        raw = content_to_png(raw)
                        source = f'favicon:{domain}'

            if raw and len(raw) >= 200:
                fname = f'{slug}.png'
                cf = ContentFile(raw, name=fname)
                company.logo.save(fname, cf, save=True)
                success += 1
                self.stdout.write(self.style.SUCCESS(f' [OK] ({len(raw)}B, {source})'))
            else:
                self.stdout.write(self.style.WARNING(' [SKIP] kept SVG placeholder'))

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Done! {success}/{total} companies now have real official logos.'
        ))

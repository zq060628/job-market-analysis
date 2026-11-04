"""
官方公司Logo下载器 — 多策略从官网获取高质量官方图标
策略: Clearbit API > 官网og:image/apple-touch-icon > Google Favicon高分辨率 > 直连favicon
运行: python manage.py fetch_official_logos [--slug=xxx] [--force]
"""
import os, re
from io import BytesIO
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from apps.companies.models import Company

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,*/*',
}

# ===== 策略1: Clearbit Logo API (高分辨率官方Logo) =====
# 格式: https://logo.clearbit.com/{domain}?size=512
CLEARBIT_DOMAINS = {
    'alibaba': 'alibaba.com',
    'baidu': 'baidu.com',
    'tencent': 'tencent.com',
    'bytedance': 'bytedance.com',
    'xiaomi': 'mi.com',
    'meituan': 'meituan.com',
    'pinduoduo': 'pinduoduo.com',
    'jd': 'jd.com',
    'netease': 'netease.com',
    'kuaishou': 'kuaishou.com',
    'bilibili': 'bilibili.com',
    'tripcom': 'trip.com',
    'didi': 'didiglobal.com',
    'huawei': 'huawei.com',
    'vipshop': 'vip.com',
    'qihoo360': '360.cn',
    'byd': 'byd.com',
    'nio': 'nio.com',
    'lixiang': 'lixiang.com',
    'xpeng': 'xiaopeng.com',
    'catl': 'catl.com',
    'geely': 'geely.com',
    'smic': 'smics.com',
    'sensetime': 'sensetime.com',
    'iflytek': 'iflytek.com',
    'mindray': 'mindray.com',
    'wuxiapptec': 'wuxiapptec.com',
    'mihoyo': 'mihoyo.com',
    'dji': 'dji.com',
    'pingan': 'pingan.com',
    'cmb': 'cmbchina.com',
    'eastmoney': 'eastmoney.com',
    'icbc': 'icbc.com.cn',
    'haier': 'haier.com',
    'midea': 'midea.com',
    'gree': 'gree.com.cn',
    'sany': 'sany.com.cn',
    'hengrui': 'hengrui.com',
    'boe': 'boe.com',
    'zte': 'zte.com.cn',
    'sf-express': 'sf-express.com',
    'zto': 'zto.com',
    'anta': 'anta.com',
    'yili': 'yili.com',
    'haidilao': 'haidilao.com',
    'vanke': 'vanke.com',
    'longi': 'longi.com',
}

# ===== 策略2: 中国公司特定Logo CDN URL =====
CN_LOGO_URLS = {
    # 银行
    'ccb': 'https://www.ccb.com/content/dam/ccb/zh_cn/images/logo/ccb-logo.png',
    'boc': 'https://www.boc.cn/images/logo.png',
    'cib': 'https://www.cib.com.cn/cib/images/pc/logo.png',
    # 国企
    'state-grid': 'https://www.sgcc.com.cn/images/header/logo.png',
    'sinopec': 'https://www.sinopecgroup.com/images/logo.png',
    'petrochina': 'https://www.petrochina.com.cn/images/logo.png',
    'chinalife': 'https://www.chinalife.com.cn/images/logo.png',
    'chinamobile': 'https://www.10086.cn/images/logo.png',
    'chinatelecom': 'https://www.chinatelecom.com.cn/images/logo.png',
    'chinaunicom': 'https://www.chinaunicom.com.cn/images/logo.png',
    'comac': 'https://www.comac.cc/images/logo.png',
    'casc': 'https://www.spacechina.com/images/logo.png',
    'crrc': 'https://www.crrcgc.cc/uiFramework/commonResource/image/logo.png',
    'cosco': 'https://www.coscoshipping.com/images/logo.png',
    'cscec': 'https://www.cscec.com.cn/images/logo.png',
    'baosteel': 'https://www.baosteel.com/images/logo.png',
    # 消费
    'moutai': 'https://www.moutaichina.com/images/logo.png',
    'nongfuspring': 'https://www.nongfuspring.com/images/logo.png',
    'mengniu': 'https://www.mengniu.com.cn/images/logo.png',
    'crbeer': 'https://www.crbeer.com.cn/images/logo.png',
    'haitian': 'https://www.haitian-food.com/images/logo.png',
    # 科技
    'kingsoft-office': 'https://www.wps.cn/images/logo.png',
    'glodon': 'https://www.glodon.com/images/logo.png',
    'yonyou': 'https://www.yonyou.com/images/logo.png',
    'hygon': 'https://www.hygon.cn/images/logo.png',
    # 医疗
    'beigene': 'https://www.beigene.com.cn/images/logo.png',
    'aier-eye': 'https://www.aierchina.com/images/logo.png',
    'bgi-genomics': 'https://www.bgi.com/images/logo.png',
    'united-imaging': 'https://www.united-imaging.com/images/logo.png',
    'jd-health': 'https://www.jdhealth.com/images/logo.png',
    # 其他
    'fuyao': 'https://www.fuyaogroup.com/images/logo.png',
    'wanhua': 'https://www.whchem.com/images/logo.png',
    'hengli': 'https://www.hengliinc.com/images/logo.png',
    'zijin': 'https://www.zijinmining.com/images/logo.png',
    'sungrow': 'https://www.sungrowpower.com/images/logo.png',
    'tongwei': 'https://www.tongwei.com.cn/images/logo.png',
    'yangtze-power': 'https://www.cypc.com.cn/images/logo.png',
    'three-gorges-energy': 'https://www.ctgne.com/images/logo.png',
    'seres': 'https://www.seres.com/images/logo.png',
    'gwm': 'https://www.gwm.com.cn/images/logo.png',
    'huatai': 'https://www.htsc.com.cn/images/logo.png',
    'citic-securities': 'https://www.citics.com/images/logo.png',
    'antgroup': 'https://www.antgroup.com/images/logo.png',
    'nauraray': 'https://www.naura.com/images/logo.png',
    'ametech': 'https://www.amec-inc.com/images/logo.png',
    'gigadevice': 'https://www.gigadevice.com/images/logo.png',
    'unisplendour': 'https://www.unisplendour.com/images/logo.png',
    'hua-hong': 'https://www.huahonggrace.com/images/logo.png',
    'will-semi': 'https://www.willsemi.com/images/logo.png',
    'jd-logistics': 'https://www.jdl.com/images/logo.png',
    'focusmedia': 'https://www.focusmedia.cn/images/logo.png',
    'mango': 'https://www.mgtv.com/images/logo.png',
    'yuewen': 'https://www.yuewen.com/images/logo.png',
    'enlightmedia': 'https://www.enlightmedia.cn/images/logo.png',
    '37games': 'https://www.37.com/images/logo.png',
    'tal': 'https://www.100tal.com/images/logo.png',
    'avic-shenyang': 'https://www.avic.com/images/logo.png',
    'poly': 'https://www.polycn.com/images/logo.png',
    'countrygarden': 'https://www.countrygarden.com.cn/images/logo.png',
    'pianzaihuang': 'https://www.pzh.com.cn/images/logo.png',
}


def download(url, timeout=12):
    """下载URL内容"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True, verify=False)
        if resp.status_code == 200 and len(resp.content) >= 256:
            return resp.content
    except Exception:
        pass
    return None


def content_to_png(raw_bytes):
    """将图片转为优化后的PNG（最大256x256）"""
    try:
        img = Image.open(BytesIO(raw_bytes))
        # 限制最大尺寸
        img.thumbnail((256, 256), Image.LANCZOS)
        buf = BytesIO()
        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGBA')
        else:
            img = img.convert('RGB')
        img.save(buf, 'PNG', optimize=True)
        return buf.getvalue()
    except Exception:
        return raw_bytes


def find_logo_in_html(domain):
    """爬取首页HTML，找高分辨率Logo链接"""
    try:
        url = f'https://www.{domain}/'
        resp = requests.get(url, headers={
            **HEADERS,
            'Accept': 'text/html,application/xhtml+xml,*/*',
        }, timeout=10, allow_redirects=True, verify=False)
        if resp.status_code != 200:
            return None

        html = resp.text
        found_urls = []

        # 1. og:image (通常是高质量Logo)
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        if m:
            found_urls.append(urljoin(resp.url, m.group(1)))

        # 2. apple-touch-icon (高清图标)
        m = re.search(r'<link[^>]+rel=["\']apple-touch-icon["\'][^>]+href=["\']([^"\']+)["\']', html, re.I)
        if m:
            found_urls.append(urljoin(resp.url, m.group(1)))

        # 3. logo图片
        for m in re.finditer(r'<img[^>]+src=["\']([^"\']*logo[^"\']*)["\']', html, re.I):
            found_urls.append(urljoin(resp.url, m.group(1)))

        # 4. favicon
        for pat in [
            r'<link[^>]+rel=["\'](?:shortcut\s+)?icon["\'][^>]+href=["\']([^"\']+)["\']',
            r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\'](?:shortcut\s+)?icon["\']',
        ]:
            m = re.search(pat, html, re.I)
            if m:
                found_urls.append(urljoin(resp.url, m.group(1)))
                break

        for img_url in found_urls[:5]:  # 只尝试前5个
            if img_url and img_url.startswith('http'):
                raw = download(img_url)
                if raw and len(raw) >= 512:  # 至少512字节才算有效
                    return raw

        return None
    except Exception:
        return None


def try_logo_download(slug, company):
    """
    多策略下载Logo，返回PNG bytes或None。
    策略: Clearbit > CN特定URL > 官网HTML解析 > Google Favicon高分辨率 > 直连favicon
    """
    name = company.name

    # 策略1: Clearbit Logo API (先尝试)
    domain = CLEARBIT_DOMAINS.get(slug)
    if not domain and company.website:
        domain = urlparse(company.website).netloc.replace('www.', '')
    if domain:
        for size in [512, 256, 128]:
            url = f'https://logo.clearbit.com/{domain}?size={size}&format=png'
            raw = download(url)
            if raw and len(raw) >= 1024:
                return content_to_png(raw), f'Clearbit:{domain}'

    # 策略2: 中国公司特定Logo URL
    if slug in CN_LOGO_URLS:
        raw = download(CN_LOGO_URLS[slug])
        if raw and len(raw) >= 512:
            return content_to_png(raw), f'CN-dedicated:{slug}'

    # 策略3: 官网HTML解析
    if company.website:
        domain = urlparse(company.website).netloc.replace('www.', '')
        if domain:
            raw = find_logo_in_html(domain)
            if raw and len(raw) >= 512:
                return content_to_png(raw), f'HTML-scrape:{domain}'

    # 策略4: Google Favicon API 高分辨率
    if domain:
        for sz in [256, 128, 64]:
            url = f'https://www.google.com/s2/favicons?domain={domain}&sz={sz}'
            raw = download(url)
            if raw and len(raw) >= 512:
                return content_to_png(raw), f'GoogleFavicon:{domain}'

    # 策略5: 直连 /favicon.ico
    if domain:
        for scheme in ['https', 'http']:
            url = f'{scheme}://www.{domain}/favicon.ico'
            raw = download(url)
            if raw and len(raw) >= 256:
                return content_to_png(raw), f'DirectFavicon:{domain}'

    return None, None


class Command(BaseCommand):
    help = '从官网下载高质量官方公司Logo（Clearbit + 官网解析 + Google Favicon）'

    def add_arguments(self, parser):
        parser.add_argument('--slug', type=str, help='仅处理指定公司（按slug）')
        parser.add_argument('--force', action='store_true', help='强制覆盖已有Logo')
        parser.add_argument('--dry-run', action='store_true', help='仅预览不实际保存')

    def handle(self, *args, **options):
        # 禁用SSL警告
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        slug_filter = options['slug']
        force = options['force']
        dry_run = options['dry_run']

        if slug_filter:
            companies = Company.objects.filter(slug=slug_filter)
        else:
            companies = Company.objects.all()

        # 如果不强制，跳过已有高质量PNG的
        if not force and not slug_filter:
            low_quality = []
            for co in companies:
                if not co.logo:
                    low_quality.append(co)
                elif co.logo.name.endswith('.svg'):
                    low_quality.append(co)
                elif co.logo.size and co.logo.size < 5120:  # < 5KB就是低质量
                    low_quality.append(co)
                elif co.logo.size and co.logo.size >= 20480:  # > 20KB跳过
                    continue
                else:
                    low_quality.append(co)
            companies = low_quality

        total = len(companies)
        updated = 0
        skipped = 0

        self.stdout.write(f'Processing {total} companies...')
        self.stdout.write('')

        for company in companies:
            slug = company.slug
            old_size = company.logo.size if company.logo else 0
            old_name = company.logo.name if company.logo else 'none'

            self.stdout.write(f'[{slug}] {company.name}', ending='')

            raw, source = try_logo_download(slug, company)

            if raw and len(raw) >= 512:
                new_size = len(raw)
                if old_size > 0 and new_size <= old_size and not force:
                    self.stdout.write(self.style.WARNING(f' [SKIP] no better ({old_size}B → {new_size}B)'))
                    skipped += 1
                    continue

                if dry_run:
                    self.stdout.write(self.style.SUCCESS(f' [WOULD] {new_size}B via {source}'))
                else:
                    fname = f'{slug}.png'
                    company.logo.save(fname, ContentFile(raw, name=fname), save=True)
                    self.stdout.write(self.style.SUCCESS(f' [OK] {old_size}B→{new_size}B via {source}'))
                updated += 1
            else:
                self.stdout.write(self.style.WARNING(f' [FAIL] no logo found'))
                skipped += 1

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Done! Updated: {updated}, Skipped: {skipped}, Total: {total}'
        ))

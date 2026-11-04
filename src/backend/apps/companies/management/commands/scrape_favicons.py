"""
从各公司官网直接抓取真实 favicon / logo 图标
运行: python manage.py scrape_favicons
策略: 1) 直接下载 /favicon.ico
      2) 解析HTML <link rel="icon"> 获取真实图标URL
      3) 尝试常见图标路径
      4) 全部失败则保留占位SVG（不覆盖已有真实图标）
"""
import os
import re
import requests
from io import BytesIO
from urllib.parse import urljoin, urlparse
from PIL import Image

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.db.models import Q
from apps.companies.models import Company

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
}

# 手动指定部分难以自动发现的真实Logo URL
FALLBACK_URLS = {
    'state-grid': [
        'https://www.sgcc.com.cn/images/header/logo.png',
        'https://www.sgcc.com.cn/favicon.ico',
    ],
    'sinopec': [
        'https://www.sinopec.com/favicon.ico',
        'https://www.sinopecgroup.com/favicon.ico',
    ],
    'petrochina': [
        'https://www.petrochina.com.cn/favicon.ico',
    ],
    'chinalife': [
        'https://www.chinalife.com.cn/favicon.ico',
    ],
    'ccb': [
        'https://www.ccb.com/favicon.ico',
        'https://www.ccb.cn/favicon.ico',
    ],
    'boc': [
        'https://www.boc.cn/favicon.ico',
    ],
    'cib': [
        'https://www.cib.com.cn/favicon.ico',
    ],
    'eastmoney': [
        'https://www.eastmoney.com/favicon.ico',
    ],
    'huatai': [
        'https://www.htsc.com.cn/favicon.ico',
    ],
    'comac': [
        'https://www.comac.cc/favicon.ico',
    ],
    'casc': [
        'https://www.spacechina.com/favicon.ico',
    ],
    'avic-shenyang': [
        'https://www.avic.com/favicon.ico',
    ],
    'crrc': [
        'https://www.crrcgc.cc/favicon.ico',
    ],
    'cosco': [
        'https://www.coscoshipping.com/favicon.ico',
    ],
    'chinatelecom': [
        'https://www.chinatelecom.com.cn/favicon.ico',
    ],
    'chinaunicom': [
        'https://www.chinaunicom.com.cn/favicon.ico',
    ],
    'baosteel': [
        'https://www.baosteel.com/favicon.ico',
    ],
    'zijin': [
        'https://www.zijinmining.com/favicon.ico',
    ],
    'wanhua': [
        'https://www.whchem.com/favicon.ico',
    ],
    'hengli': [
        'https://www.hengliinc.com/favicon.ico',
    ],
    'yili': [
        'https://www.yili.com/favicon.ico',
    ],
    'mengniu': [
        'https://www.mengniu.com.cn/favicon.ico',
    ],
    'haitian': [
        'https://www.haitian-food.com/favicon.ico',
    ],
    'nongfuspring': [
        'https://www.nongfuspring.com/favicon.ico',
    ],
    'crbeer': [
        'https://www.crbeer.com.cn/favicon.ico',
    ],
}


def domain_from_url(url):
    if not url:
        return None
    try:
        return urlparse(url).netloc
    except Exception:
        return None


def download_image(url, timeout=12):
    """下载图片，返回 (bytes, ext) 或 (None, None)"""
    try:
        resp = requests.get(url, headers={**HEADERS, 'Accept': 'image/*'}, timeout=timeout, allow_redirects=True)
        if resp.status_code == 200 and len(resp.content) >= 256:
            ct = resp.headers.get('content-type', '').lower()
            if 'svg' in ct or url.endswith('.svg'):
                return resp.content, '.svg'
            elif 'png' in ct or url.endswith('.png'):
                return resp.content, '.png'
            elif 'icon' in ct or 'ico' in ct or url.endswith('.ico'):
                # Try to convert ico to png
                try:
                    img = Image.open(BytesIO(resp.content))
                    buf = BytesIO()
                    img.convert('RGBA').save(buf, 'PNG')
                    return buf.getvalue(), '.png'
                except Exception:
                    return resp.content, '.ico'
            elif 'jpeg' in ct or 'jpg' in ct or url.endswith(('.jpg', '.jpeg')):
                return resp.content, '.jpg'
            elif 'webp' in ct or url.endswith('.webp'):
                return resp.content, '.webp'
            else:
                # Unknown type, try to open as image
                try:
                    img = Image.open(BytesIO(resp.content))
                    buf = BytesIO()
                    img.convert('RGBA').save(buf, 'PNG')
                    return buf.getvalue(), '.png'
                except Exception:
                    return resp.content, '.png'
    except Exception:
        return None, None


def find_favicon_in_html(html, base_url):
    """从HTML中提取favicon链接"""
    patterns = [
        r'<link[^>]+rel=["\'](?:shortcut\s+)?icon["\'][^>]+href=["\']([^"\']+)["\']',
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\'](?:shortcut\s+)?icon["\']',
        r'<link[^>]+rel=["\']apple-touch-icon["\'][^>]+href=["\']([^"\']+)["\']',
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\']apple-touch-icon["\']',
    ]
    for pattern in patterns:
        match = re.search(pattern, html, re.IGNORECASE)
        if match:
            href = match.group(1)
            return urljoin(base_url, href)
    return None


def get_domain_variants(website):
    """从website获取域名变体"""
    if not website:
        return []
    domain = domain_from_url(website)
    variants = []
    if domain:
        variants.append(domain)
        # 尝试 www 前缀
        if not domain.startswith('www.'):
            variants.append(f'www.{domain}')
    return variants


class Command(BaseCommand):
    help = '从各公司官网爬取真实 favicon/logo 图标'

    def handle(self, *args, **options):
        companies = Company.objects.filter(Q(logo__isnull=True) | Q(logo=''))
        total = companies.count()
        self.stdout.write(f'Target companies: {total}')
        self.stdout.write('')

        success = 0
        for company in companies:
            slug = company.slug
            self.stdout.write(f'[{slug}] {company.name}', ending='')

            logo_data = None
            logo_ext = '.png'
            source = ''

            urls_to_try = []

            # 1) 手动指定的fallback URL
            if slug in FALLBACK_URLS:
                urls_to_try.extend(FALLBACK_URLS[slug])

            # 2) 官网域名 favicon.ico
            domains = get_domain_variants(company.website)
            for d in domains:
                urls_to_try.append(f'https://{d}/favicon.ico')
                urls_to_try.append(f'https://{d}/favicon.png')

            # 3) 解析官网HTML找icon链接
            for d in domains[:1]:  # 只对主域名爬HTML
                try:
                    resp = requests.get(f'https://{d}/', headers=HEADERS, timeout=10, allow_redirects=True)
                    if resp.status_code == 200 and len(resp.text) > 500:
                        icon_url = find_favicon_in_html(resp.text, f'https://{d}/')
                        if icon_url and icon_url not in urls_to_try:
                            urls_to_try.append(icon_url)
                            self.stdout.write(f' [HTML: {icon_url[:60]}]', ending='')
                except Exception:
                    pass

            # 去重并按优先级排序
            seen = set()
            unique_urls = []
            for u in urls_to_try:
                if u not in seen:
                    seen.add(u)
                    unique_urls.append(u)

            # 尝试每个URL
            for url in unique_urls:
                data, ext = download_image(url)
                if data:
                    logo_data = data
                    logo_ext = ext
                    source = url
                    break

            if logo_data:
                fname = f'{slug}{logo_ext}'
                cf = ContentFile(logo_data, name=fname)
                company.logo.save(fname, cf, save=True)
                success += 1
                self.stdout.write(self.style.SUCCESS(f' [OK] ({len(logo_data)}B, {source[:70]})'))
            else:
                self.stdout.write(self.style.ERROR(' [ERR] none found'))

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Done! {success}/{total} real logos downloaded.'
        ))

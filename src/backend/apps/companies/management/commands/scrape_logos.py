"""
官网Logo智能抓取器 — 访问公司首页HTML提取高质量Logo图片
策略: og:image > header logo img > apple-touch-icon > 大尺寸favicon
运行: python manage.py scrape_logos [--slug=xxx]
"""
import re
from io import BytesIO
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image
import urllib3
urllib3.disable_warnings()

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from apps.companies.models import Company

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
}
TIMEOUT = 10


def download(url, session):
    """下载URL内容"""
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True, verify=False)
        if r.status_code == 200 and len(r.content) >= 200:
            return r.content
    except Exception:
        pass
    return None


def fetch_html(domain, session):
    """获取首页HTML"""
    for url in [f'https://www.{domain}/', f'https://{domain}/', f'http://www.{domain}/']:
        try:
            r = session.get(url, timeout=TIMEOUT, allow_redirects=True, verify=False)
            if r.status_code == 200 and len(r.text) > 500:
                return r.text, r.url
        except Exception:
            continue
    return None, None


def extract_logo_urls(html, base_url, domain):
    """从HTML中提取所有可能的Logo URL"""
    candidates = []

    # 1. og:image — 通常是高质量Logo或品牌图
    for m in re.finditer(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I):
        candidates.append(('og:image', urljoin(base_url, m.group(1))))

    # 2. 找Logo图片 (src中包含logo的img标签)
    for m in re.finditer(r'<img[^>]+src=["\']([^"\']*logo[^"\']*)["\']', html, re.I):
        candidates.append(('logo-img', urljoin(base_url, m.group(1))))

    # 3. 找header/nav中的图片
    for m in re.finditer(r'<img[^>]+src=["\']([^"\']*(?:logo|brand|header)[^"\']*)["\']', html, re.I):
        candidates.append(('brand-img', urljoin(base_url, m.group(1))))

    # 4. apple-touch-icon
    for m in re.finditer(r'<link[^>]+rel=["\']apple-touch-icon["\'][^>]*href=["\']([^"\']+)["\']', html, re.I):
        candidates.append(('apple-icon', urljoin(base_url, m.group(1))))
    for m in re.finditer(r'<link[^>]+href=["\']([^"\']+)["\'][^>]*rel=["\']apple-touch-icon["\']', html, re.I):
        candidates.append(('apple-icon', urljoin(base_url, m.group(1))))

    # 5. 带sizes的大图标
    for m in re.finditer(r'<link[^>]+sizes=["\'](\d+)x\1["\'][^>]+href=["\']([^"\']+)["\']', html, re.I):
        sz = int(m.group(1))
        if sz >= 64:
            candidates.append((f'icon-{sz}x{sz}', urljoin(base_url, m.group(2))))

    # 6. shortcut icon / favicon
    for pat in [
        r'<link[^>]+rel=["\'](?:shortcut\s+)?icon["\'][^>]+href=["\']([^"\']+)["\']',
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\'](?:shortcut\s+)?icon["\']',
    ]:
        m = re.search(pat, html, re.I)
        if m:
            candidates.append(('favicon', urljoin(base_url, m.group(1))))
            break

    # 7. 常见logo路径
    common_paths = [
        '/static/img/logo.png', '/images/logo.png', '/static/images/logo.png',
        '/img/logo.png', '/static/img/logo.svg', '/images/logo.svg',
        '/assets/logo.png', '/assets/images/logo.png',
        '/static/media/logo.png', '/img/common/logo.png',
    ]
    for path in common_paths:
        candidates.append(('common-path', f'https://www.{domain}{path}'))

    return candidates


def convert_to_png(raw_bytes):
    """转换为优化PNG，最大300x300保持清晰度"""
    try:
        img = Image.open(BytesIO(raw_bytes))
        # 如果太小（<16px）可能不是Logo
        if img.width < 16 or img.height < 16:
            return None
        img.thumbnail((300, 300), Image.LANCZOS)
        buf = BytesIO()
        mode = 'RGBA' if img.mode in ('RGBA', 'LA', 'P') else 'RGB'
        img.convert(mode).save(buf, 'PNG', optimize=True)
        return buf.getvalue()
    except Exception:
        return None


def score_logo(raw_bytes):
    """评估Logo质量：越大越好，但排除太大的banner图"""
    try:
        img = Image.open(BytesIO(raw_bytes))
        w, h = img.size
        size = len(raw_bytes)
        # 排除明显的banner图（宽高比异常）
        ratio = max(w, h) / max(min(w, h), 1)
        if ratio > 5:
            return -1
        # 排除过小的图标
        if w < 32 or h < 32:
            return 0
        # 理想Logo: 100-500px, 正方形或接近正方形
        score = size / 100  # 基础分
        if 80 <= w <= 400 and 80 <= h <= 400:
            score *= 2  # 尺寸合适加分
        if 0.8 <= w/h <= 1.25:
            score *= 1.5  # 正方形加分
        return score
    except Exception:
        return 0


class Command(BaseCommand):
    help = '从官网首页HTML智能抓取高质量公司Logo'

    def add_arguments(self, parser):
        parser.add_argument('--slug', type=str, help='仅处理指定公司')
        parser.add_argument('--force', action='store_true', help='强制覆盖')

    def handle(self, *args, **options):
        slug_filter = options['slug']
        force = options['force']

        companies = Company.objects.filter(slug=slug_filter) if slug_filter else Company.objects.all()
        total = companies.count()
        updated = 0

        self.stdout.write(f'Scraping logos for {total} companies...')
        self.stdout.write('')

        session = requests.Session()
        session.headers.update(HEADERS)

        for company in companies:
            slug = company.slug
            old_size = company.logo.size if company.logo else 0

            self.stdout.write(f'[{slug:25s}] {company.name[:20]:20s}', ending='')

            # 获取域名
            domain = None
            if company.website:
                try:
                    domain = urlparse(company.website).netloc.replace('www.', '')
                except Exception:
                    pass

            if not domain:
                self.stdout.write(self.style.WARNING(' SKIP (no domain)'))
                continue

            # 获取首页HTML
            html, base_url = fetch_html(domain, session)
            if not html:
                # 直连favicon兜底
                raw = download(f'https://www.{domain}/favicon.ico', session)
                if raw:
                    png = convert_to_png(raw)
                    if png and (force or len(png) > old_size):
                        company.logo.save(f'{slug}.png', ContentFile(png), save=True)
                        updated += 1
                        self.stdout.write(self.style.SUCCESS(f' OK favicon {old_size}B→{len(png)}B'))
                    else:
                        self.stdout.write(self.style.WARNING(f' SKIP (no HTML, favicon no better)'))
                else:
                    self.stdout.write(self.style.ERROR(' FAIL (no connection)'))
                continue

            # 提取候选Logo URLs
            candidates = extract_logo_urls(html, base_url, domain)

            # 去重
            seen = set()
            unique_candidates = []
            for source, url in candidates:
                if url not in seen and url.startswith('http'):
                    seen.add(url)
                    unique_candidates.append((source, url))

            # 尝试每个候选URL，找到最好的
            best = None
            best_score = -1
            for source, url in unique_candidates[:20]:
                raw = download(url, session)
                if raw and len(raw) >= 200:
                    png = convert_to_png(raw)
                    if png and len(png) >= 400:
                        score = score_logo(raw)
                        if score > best_score:
                            best_score = score
                            best = (png, source, url)

            if best:
                png_data, source, url = best
                new_size = len(png_data)

                if not force and old_size > 0 and new_size <= old_size * 0.7:
                    self.stdout.write(self.style.WARNING(
                        f' SKIP ({source}: {old_size}B→{new_size}B, not enough improvement)'
                    ))
                    continue

                company.logo.save(f'{slug}.png', ContentFile(png_data), save=True)
                updated += 1
                self.stdout.write(self.style.SUCCESS(
                    f' OK ({source}: {old_size}B→{new_size}B)'
                ))
            else:
                self.stdout.write(self.style.ERROR(' FAIL (no logo found in HTML)'))

        session.close()
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(f'Done! Updated: {updated}/{total}'))

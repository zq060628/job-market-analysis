"""
生成企业SVG Logo — 本地生成彩色渐变图标
运行: python manage.py generate_logos
"""
import os
import hashlib
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.db.models import Q
from apps.companies.models import Company

# 14组精心搭配的渐变色板
PALETTE = [
    ('#FF6A00', '#FF964C'),   # 橙
    ('#1677FF', '#4096FF'),   # 蓝
    ('#F5222D', '#FF4D4F'),   # 红
    ('#52C41A', '#73D13D'),   # 绿
    ('#722ED1', '#9254DE'),   # 紫
    ('#13C2C2', '#36CFC9'),   # 青
    ('#EB2F96', '#F759AB'),   # 粉
    ('#FA8C16', '#FFA940'),   # 橘
    ('#2F54EB', '#597EF7'),   # 靛蓝
    ('#FA541C', '#FF7A45'),   # 朱红
    ('#A0D911', '#BBE23E'),   # 黄绿
    ('#1890FF', '#69C0FF'),   # 天蓝
    ('#CF1322', '#E84749'),   # 深红
    ('#389E0D', '#52C419'),   # 翠绿
]


def _color_for_slug(slug):
    """根据slug哈希选色"""
    h = int(hashlib.md5(slug.encode()).hexdigest()[:8], 16)
    return PALETTE[h % len(PALETTE)]


def _short_label(name):
    """从公司名提取简短标签（2-4字）"""
    # 常见后缀剔除
    for suffix in ['集团有限公司', '集团', '股份有限公司', '有限公司', '技术有限公司',
                   '控股有限公司', '有限责任公司', '（集团）', '控股', '股份']:
        name = name.replace(suffix, '')
    # 取前2-3个中文字符
    chars = [c for c in name if '一' <= c <= '鿿' or '㐀' <= c <= '䶿']
    if len(chars) >= 4:
        return ''.join(chars[:4])
    return ''.join(chars[:3]) or name[:3]


def _build_svg(label, color1, color2):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="200" height="200">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" style="stop-color:{color1}"/>
      <stop offset="100%" style="stop-color:{color2}"/>
    </linearGradient>
  </defs>
  <rect width="200" height="200" rx="24" fill="url(#g)"/>
  <text x="100" y="118" text-anchor="middle" font-family="'PingFang SC','Microsoft YaHei','Noto Sans SC',sans-serif" font-size="68" font-weight="700" fill="white" letter-spacing="6">{label}</text>
</svg>'''


class Command(BaseCommand):
    help = '为没有Logo的企业生成彩色渐变SVG图标'

    def handle(self, *args, **options):
        companies = Company.objects.filter(Q(logo__isnull=True) | Q(logo=''))

        if not companies.exists():
            self.stdout.write(self.style.SUCCESS('All companies have logos!'))
            return

        self.stdout.write(f'Companies without logo: {companies.count()}')
        created = 0
        for company in companies:
            c1, c2 = _color_for_slug(company.slug)
            label = _short_label(company.name)
            svg = _build_svg(label, c1, c2)
            fname = f'{company.slug}.svg'
            cf = ContentFile(svg.encode('utf-8'), name=fname)
            company.logo.save(fname, cf, save=True)
            created += 1
            self.stdout.write(f'  [{company.slug}] {company.name} -> "{label}" ({c1})')

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(f'Done! Generated {created} SVG logos.'))

"""
批量下载企业Logo — 从 Google Favicons / Clearbit / DuckDuckGo API 获取
运行: python manage.py fetch_logos
"""
import os
import requests
from io import BytesIO
from urllib.parse import urlparse

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.db.models import Q
from apps.companies.models import Company

LOGO_DIR = os.path.join('media', 'companies', 'logos')

# 部分企业手动指定优质Logo URL（Clearbit / 官网直链）
MANUAL_LOGOS = {
    'state-grid': 'https://www.sgcc.com.cn/images/header/logo.png',
    'petrochina': 'https://logo.clearbit.com/petrochina.com.cn',
    'sinopec': 'https://logo.clearbit.com/sinopec.com',
    'yangtze-power': 'https://logo.clearbit.com/cypc.com.cn',
    'longi': 'https://logo.clearbit.com/longi.com',
    'three-gorges-energy': 'https://logo.clearbit.com/ctgne.com',
    'tongwei': 'https://logo.clearbit.com/tongwei.com.cn',
    'chinalife': 'https://logo.clearbit.com/chinalife.com.cn',
    'ccb': 'https://logo.clearbit.com/ccb.com',
    'boc': 'https://logo.clearbit.com/boc.cn',
    'cib': 'https://logo.clearbit.com/cib.com.cn',
    'eastmoney': 'https://logo.clearbit.com/eastmoney.com',
    'huatai': 'https://logo.clearbit.com/htsc.com.cn',
    'kuaishou': 'https://logo.clearbit.com/kuaishou.com',
    'didi': 'https://logo.clearbit.com/didiglobal.com',
    'bilibili': 'https://logo.clearbit.com/bilibili.com',
    'tripcom': 'https://logo.clearbit.com/trip.com',
    'qihoo360': 'https://logo.clearbit.com/360.cn',
    'vipshop': 'https://logo.clearbit.com/vip.com',
    'xpeng': 'https://logo.clearbit.com/xiaopeng.com',
    'gwm': 'https://logo.clearbit.com/gwm.com.cn',
    'geely': 'https://logo.clearbit.com/geely.com',
    'sungrow': 'https://logo.clearbit.com/sungrowpower.com',
    'seres': 'https://logo.clearbit.com/seres.com',
    'nauraray': 'https://logo.clearbit.com/naura.com',
    'ametech': 'https://logo.clearbit.com/amec-inc.com',
    'gigadevice': 'https://logo.clearbit.com/gigadevice.com',
    'unisplendour': 'https://logo.clearbit.com/unisplendour.com',
    'hua-hong': 'https://logo.clearbit.com/huahonggrace.com',
    'beigene': 'https://logo.clearbit.com/beigene.com.cn',
    'united-imaging': 'https://logo.clearbit.com/united-imaging.com',
    'aier-eye': 'https://logo.clearbit.com/aierchina.com',
    'bgi-genomics': 'https://logo.clearbit.com/bgi.com',
    'pianzaihuang': 'https://logo.clearbit.com/pzh.com.cn',
    'yili': 'https://logo.clearbit.com/yili.com',
    'mengniu': 'https://logo.clearbit.com/mengniu.com.cn',
    'haitian': 'https://logo.clearbit.com/haitian-food.com',
    'nongfuspring': 'https://logo.clearbit.com/nongfuspring.com',
    'crbeer': 'https://logo.clearbit.com/crbeer.com.cn',
    'haier': 'https://logo.clearbit.com/haier.com',
    'fuyao': 'https://logo.clearbit.com/fuyaogroup.com',
    'dji': 'https://logo.clearbit.com/dji.com',
    'boe': 'https://logo.clearbit.com/boe.com',
    'chinatelecom': 'https://logo.clearbit.com/chinatelecom.com.cn',
    'chinaunicom': 'https://logo.clearbit.com/chinaunicom.com.cn',
    'zto': 'https://logo.clearbit.com/zto.com',
    'jd-logistics': 'https://logo.clearbit.com/jdl.com',
    'focusmedia': 'https://logo.clearbit.com/focusmedia.cn',
    'yuewen': 'https://logo.clearbit.com/yuewen.com',
    'mango': 'https://logo.clearbit.com/mgtv.com',
    'enlightmedia': 'https://logo.clearbit.com/enlightmedia.cn',
    'mihoyo': 'https://logo.clearbit.com/mihoyo.com',
    '37games': 'https://logo.clearbit.com/37.com',
    'cscec': 'https://logo.clearbit.com/cscec.com.cn',
    'poly': 'https://logo.clearbit.com/polycn.com',
    'yonyou': 'https://logo.clearbit.com/yonyou.com',
    'kingsoft-office': 'https://logo.clearbit.com/wps.cn',
    'glodon': 'https://logo.clearbit.com/glodon.com',
    'wanhua': 'https://logo.clearbit.com/whchem.com',
    'hengli': 'https://logo.clearbit.com/hengliinc.com',
    'baosteel': 'https://logo.clearbit.com/baosteel.com',
    'zijin': 'https://logo.clearbit.com/zijinmining.com',
    'comac': 'https://logo.clearbit.com/comac.cc',
    'avic-shenyang': 'https://logo.clearbit.com/avic.com',
    'casc': 'https://logo.clearbit.com/spacechina.com',
    'cosco': 'https://logo.clearbit.com/coscoshipping.com',
    'crrc': 'https://logo.clearbit.com/crrcgc.cc',
}


class Command(BaseCommand):
    help = '批量下载企业Logo（Google Favicons / Clearbit / DuckDuckGo）'

    def _domain_from_website(self, website):
        if not website:
            return None
        try:
            return urlparse(website).netloc
        except Exception:
            return None

    def _download_logo(self, url, slug):
        """从指定URL下载Logo，返回ContentFile或None"""
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            if resp.status_code == 200 and len(resp.content) > 100:
                ext = 'png'
                content_type = resp.headers.get('content-type', '')
                if 'svg' in content_type:
                    ext = 'svg'
                elif 'ico' in content_type:
                    ext = 'ico'
                return ContentFile(resp.content, name=f'{slug}.{ext}')
        except Exception as e:
            self.stdout.write(self.style.WARNING(f'    Download failed: {url[:80]}... ({e})'))
        return None

    def handle(self, *args, **options):
        os.makedirs(LOGO_DIR, exist_ok=True)

        companies = Company.objects.filter(Q(logo__isnull=True) | Q(logo=''))
        total = companies.count()
        self.stdout.write(f'Companies without logo: {total}')
        self.stdout.write('')

        success = 0
        for company in companies:
            slug = company.slug
            self.stdout.write(f'[{slug}] {company.name}')

            logo_file = None

            # 1) 优先手动指定URL
            if slug in MANUAL_LOGOS:
                logo_file = self._download_logo(MANUAL_LOGOS[slug], slug)
                if logo_file:
                    self.stdout.write(self.style.SUCCESS(f'    -> Clearbit/manual OK'))

            # 2) Clearbit Logo API (domain-based)
            if not logo_file and company.website:
                domain = self._domain_from_website(company.website)
                if domain:
                    cb_url = f'https://logo.clearbit.com/{domain}'
                    logo_file = self._download_logo(cb_url, slug)
                    if logo_file:
                        self.stdout.write(self.style.SUCCESS(f'    -> Clearbit ({domain}) OK'))

            # 3) Google Favicons API
            if not logo_file and company.website:
                domain = self._domain_from_website(company.website)
                if domain:
                    g_url = f'https://www.google.com/s2/favicons?domain={domain}&sz=128'
                    logo_file = self._download_logo(g_url, slug)
                    if logo_file:
                        self.stdout.write(self.style.SUCCESS(f'    -> Google Favicons ({domain}) OK'))

            # 4) DuckDuckGo Favicons API
            if not logo_file and company.website:
                domain = self._domain_from_website(company.website)
                if domain:
                    ddg_url = f'https://icons.duckduckgo.com/ip3/{domain}.ico'
                    logo_file = self._download_logo(ddg_url, slug)
                    if logo_file:
                        self.stdout.write(self.style.SUCCESS(f'    -> DuckDuckGo ({domain}) OK'))

            # Save if downloaded
            if logo_file:
                company.logo.save(logo_file.name, logo_file, save=True)
                success += 1
            else:
                self.stdout.write(self.style.ERROR(f'    -> FAILED (all sources)'))

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Done! {success}/{total} logos downloaded.'
        ))
        self.stdout.write(f'Logos saved to: {os.path.abspath(LOGO_DIR)}')

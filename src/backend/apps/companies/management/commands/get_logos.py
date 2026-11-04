"""
快速官方Logo下载器 — 针对中国网络环境优化
多策略: 已知官方URL > 官网favicon > HTML解析
运行: python manage.py get_logos [--force]
"""
import re
from io import BytesIO
from urllib.parse import urlparse

import requests
from PIL import Image
import urllib3
urllib3.disable_warnings()

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from apps.companies.models import Company

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0.0.0',
}
TIMEOUT = 8

# 所有公司的已知官方Logo URLs（按优先级排列）
COMPANY_LOGO_URLS = {
    'alibaba': ['https://img.alicdn.com/imgextra/i4/O1CN01ZIF1BX1bwjXvMfxH3_!!6000000003531-2-tps-200-200.png'],
    'baidu': ['https://www.baidu.com/img/PCtm_d9c8750bed0b3c7d089fa7d55720d6cf.png'],
    'tencent': ['https://www.tencent.com/img/index/tencent_logo.png'],
    'bytedance': ['https://lf3-static.bytednsdoc.com/obj/eden-cn/yepe7faoj/byte-dance-logo.png'],
    'huawei': ['https://www.huawei.com/minisite/consumerexperience/assets/img/logo/huawei-logo.png'],
    'xiaomi': ['https://cdn.cnbj1.fds.api.mi-img.com/staticsfile/global/v3/img/logo-2022.png'],
    'meituan': ['https://s3plus.meituan.net/v1/mss_e2821d7f0cfe4ac1bf9202ecf9590e67/cdn-prod/file:8a2349c7/meituan-logo-dark.png'],
    'jd': ['https://img1.jd.com/static/jdlogo.png'],
    'pinduoduo': ['https://funimg.pddpic.com/personal/login_logo.png'],
    'netease': ['https://p1.music.126.net/dvB9D5RjicqBXVqoexBWUA==/109951168725247204.png'],
    'kuaishou': ['https://www.kuaishou.com/static/favicon.ico'],
    'bilibili': ['https://www.bilibili.com/favicon.ico'],
    'tripcom': ['https://ak-d.tripcdn.com/images/0AS3s12000bqbr4nn8F57.png'],
    'didi': ['https://static.didiglobal.com/globalweb/dist/images/didi-logo.svg'],
    'vipshop': ['https://a.vpimg3.com/upload/logo/2022.png'],
    'qihoo360': ['https://p6.ssl.qhimg.com/t019e7f1e7c0c0e1e4e.png'],
    'byd': ['https://www.byd.com/sites/byd/files/2023-03/byd-logo-2022_0.png'],
    'catl': ['https://www.catl.com/static/images/logo.png'],
    'nio': ['https://www.nio.com/sites/default/files/2023-06/nio-logo.png'],
    'lixiang': ['https://www.lixiang.com/static/img/logo.svg'],
    'xpeng': ['https://www.xiaopeng.com/static/img/logo.svg'],
    'smic': ['https://www.smics.com/static/images/logo.png'],
    'geely': ['https://www.geely.com/static/img/logo.png'],
    'sensetime': ['https://www.sensetime.com/static/images/logo.svg'],
    'iflytek': ['https://www.iflytek.com/images/logo.png'],
    'mindray': ['https://www.mindray.com/static/images/logo.png'],
    'wuxiapptec': ['https://www.wuxiapptec.com/static/images/logo.svg'],
    'mihoyo': ['https://www.mihoyo.com/favicon.ico'],
    'dji': ['https://www.dji.com/favicon.ico'],
    'pingan': ['https://www.pingan.com/favicon.ico'],
    'icbc': ['https://www.icbc.com.cn/favicon.ico'],
    'cmb': ['https://www.cmbchina.com/favicon.ico'],
    'ccb': ['https://www.ccb.com/favicon.ico'],
    'boc': ['https://www.boc.cn/favicon.ico'],
    'cib': ['https://www.cib.com.cn/favicon.ico'],
    'eastmoney': ['https://www.eastmoney.com/favicon.ico'],
    'huatai': ['https://www.htsc.com.cn/favicon.ico'],
    'citic-securities': ['https://www.citics.com/favicon.ico'],
    'antgroup': ['https://www.antgroup.com/favicon.ico'],
    'chinalife': ['https://www.chinalife.com.cn/favicon.ico'],
    'sinopec': ['https://www.sinopecgroup.com/favicon.ico'],
    'petrochina': ['https://www.petrochina.com.cn/favicon.ico'],
    'state-grid': ['https://www.sgcc.com.cn/favicon.ico'],
    'longi': ['https://www.longi.com/favicon.ico'],
    'sungrow': ['https://www.sungrowpower.com/favicon.ico'],
    'tongwei': ['https://www.tongwei.com.cn/favicon.ico'],
    'yangtze-power': ['https://www.cypc.com.cn/favicon.ico'],
    'three-gorges-energy': ['https://www.ctgne.com/favicon.ico'],
    'wanhua': ['https://www.whchem.com/favicon.ico'],
    'hengli': ['https://www.hengliinc.com/favicon.ico'],
    'baosteel': ['https://www.baosteel.com/favicon.ico'],
    'zijin': ['https://www.zijinmining.com/favicon.ico'],
    'chinamobile': ['https://www.10086.cn/favicon.ico'],
    'chinatelecom': ['https://www.chinatelecom.com.cn/favicon.ico'],
    'chinaunicom': ['https://www.chinaunicom.com.cn/favicon.ico'],
    'zte': ['https://www.zte.com.cn/favicon.ico'],
    'comac': ['https://www.comac.cc/favicon.ico'],
    'casc': ['https://www.spacechina.com/favicon.ico'],
    'crrc': ['https://www.crrcgc.cc/favicon.ico'],
    'cosco': ['https://www.coscoshipping.com/favicon.ico'],
    'avic-shenyang': ['https://www.avic.com/favicon.ico'],
    'cscec': ['https://www.cscec.com.cn/favicon.ico'],
    'midea': ['https://www.midea.com/favicon.ico'],
    'gree': ['https://www.gree.com.cn/favicon.ico'],
    'haier': ['https://www.haier.com/favicon.ico'],
    'boe': ['https://www.boe.com/favicon.ico'],
    'sany': ['https://www.sany.com.cn/favicon.ico'],
    'faw': ['https://www.faw.com/favicon.ico'],
    'dongfeng': ['https://www.dfmc.com.cn/favicon.ico'],
    'changan': ['https://www.changan.com.cn/favicon.ico'],
    'seres': ['https://www.seres.com/favicon.ico'],
    'gwm': ['https://www.gwm.com.cn/favicon.ico'],
    'moutai': ['https://www.moutaichina.com/favicon.ico'],
    'yili': ['https://www.yili.com/favicon.ico'],
    'mengniu': ['https://www.mengniu.com.cn/favicon.ico'],
    'haitian': ['https://www.haitian-food.com/favicon.ico'],
    'nongfuspring': ['https://www.nongfuspring.com/favicon.ico'],
    'crbeer': ['https://www.crbeer.com.cn/favicon.ico'],
    'anta': ['https://www.anta.com/favicon.ico'],
    'haidilao': ['https://www.haidilao.com/favicon.ico'],
    'vanke': ['https://www.vanke.com/favicon.ico'],
    'poly': ['https://www.polycn.com/favicon.ico'],
    'countrygarden': ['https://www.countrygarden.com.cn/favicon.ico'],
    'sf-express': ['https://www.sf-express.com/favicon.ico'],
    'zto': ['https://www.zto.com/favicon.ico'],
    'jd-logistics': ['https://www.jdl.com/favicon.ico'],
    'ucomm': ['https://www.yundaex.com/favicon.ico'],
    'shanghai-airport': ['https://www.shairport.com/favicon.ico'],
    'tal': ['https://www.100tal.com/favicon.ico'],
    'hengrui': ['https://www.hengrui.com/favicon.ico'],
    'beigene': ['https://www.beigene.com.cn/favicon.ico'],
    'aier-eye': ['https://www.aierchina.com/favicon.ico'],
    'bgi-genomics': ['https://www.bgi.com/favicon.ico'],
    'mindray-medical': ['https://www.mindray.com/favicon.ico'],
    'united-imaging': ['https://www.united-imaging.com/favicon.ico'],
    'jd-health': ['https://www.jdhealth.com/favicon.ico'],
    'pianzaihuang': ['https://www.pzh.com.cn/favicon.ico'],
    'kingsoft-office': ['https://www.wps.cn/favicon.ico'],
    'glodon': ['https://www.glodon.com/favicon.ico'],
    'yonyou': ['https://www.yonyou.com/favicon.ico'],
    'hygon': ['https://www.hygon.cn/favicon.ico'],
    'nauraray': ['https://www.naura.com/favicon.ico'],
    'ametech': ['https://www.amec-inc.com/favicon.ico'],
    'gigadevice': ['https://www.gigadevice.com/favicon.ico'],
    'unisplendour': ['https://www.unisplendour.com/favicon.ico'],
    'hua-hong': ['https://www.huahonggrace.com/favicon.ico'],
    'will-semi': ['https://www.willsemi.com/favicon.ico'],
    'focusmedia': ['https://www.focusmedia.cn/favicon.ico'],
    'mango': ['https://www.mgtv.com/favicon.ico'],
    'yuewen': ['https://www.yuewen.com/favicon.ico'],
    'enlightmedia': ['https://www.enlightmedia.cn/favicon.ico'],
    '37games': ['https://www.37.com/favicon.ico'],
    'fuyao': ['https://www.fuyaogroup.com/favicon.ico'],
}


def convert_to_png(raw_bytes):
    """转换图片为PNG，最大256x256"""
    try:
        img = Image.open(BytesIO(raw_bytes))
        img.thumbnail((256, 256), Image.LANCZOS)
        buf = BytesIO()
        mode = 'RGBA' if img.mode in ('RGBA', 'LA', 'P') else 'RGB'
        img.convert(mode).save(buf, 'PNG', optimize=True)
        return buf.getvalue()
    except Exception:
        return None


def download_url(url, session):
    """下载单个URL"""
    if not url or not url.startswith('http'):
        return None
    try:
        resp = session.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True, verify=False)
        if resp.status_code == 200 and len(resp.content) >= 200:
            return resp.content
    except Exception:
        pass
    return None


def get_favicon_urls(company):
    """为一家公司生成所有可能的favicon URLs"""
    urls = []
    # 优先使用已知URL
    if company.slug in COMPANY_LOGO_URLS:
        urls.extend(COMPANY_LOGO_URLS[company.slug])

    # 官网favicon
    if company.website:
        try:
            domain = urlparse(company.website).netloc
            if domain:
                # 所有可能的favicon路径
                urls.extend([
                    f'https://{domain}/favicon.ico',
                    f'https://{domain}/favicon.png',
                    f'https://{domain}/favicon.svg',
                ])
                # 不带www
                if domain.startswith('www.'):
                    bare = domain[4:]
                    urls.extend([
                        f'https://{bare}/favicon.ico',
                        f'https://{bare}/favicon.png',
                    ])
                else:
                    urls.extend([
                        f'https://www.{domain}/favicon.ico',
                        f'https://www.{domain}/favicon.png',
                    ])
        except Exception:
            pass

    return urls


class Command(BaseCommand):
    help = '快速下载官方公司Logo（针对中国网络优化）'

    def add_arguments(self, parser):
        parser.add_argument('--slug', type=str, help='仅处理指定公司')
        parser.add_argument('--force', action='store_true', help='强制覆盖（即使新图更小）')

    def handle(self, *args, **options):
        slug_filter = options['slug']
        force = options['force']

        companies = Company.objects.filter(slug=slug_filter) if slug_filter else Company.objects.all()
        total = companies.count()
        updated = 0
        skipped = 0

        self.stdout.write(f'Processing {total} companies (timeout={TIMEOUT}s)...')
        self.stdout.write('')

        session = requests.Session()
        session.headers.update(HEADERS)

        for company in companies:
            slug = company.slug
            old_size = company.logo.size if company.logo else 0

            self.stdout.write(f'[{slug:25s}] {company.name[:20]:20s}', ending=' ')

            # 收集候选URL
            candidate_urls = get_favicon_urls(company)
            found = None

            for url in candidate_urls[:8]:  # 每个公司最多试8个URL
                raw = download_url(url, session)
                if raw and len(raw) >= 200:
                    png_data = convert_to_png(raw)
                    if png_data and len(png_data) >= 300:
                        found = (png_data, url)
                        break

            if found:
                png_data, source_url = found
                new_size = len(png_data)

                # 质量判断（除非force，否则不替换更大文件）
                if old_size > 0 and new_size < old_size * 0.8 and not force:
                    # 新图太小，再试试其他URL
                    for url in candidate_urls[8:16]:
                        raw = download_url(url, session)
                        if raw and len(raw) >= 500:
                            alt_png = convert_to_png(raw)
                            if alt_png and len(alt_png) >= new_size:
                                png_data, source_url = alt_png, url
                                new_size = len(alt_png)
                                break

                if old_size > 0 and new_size <= old_size * 0.5 and not force:
                    self.stdout.write(self.style.WARNING(f'SKIP (too small: {old_size}B→{new_size}B)'))
                    skipped += 1
                    continue

                if old_size > 0 and new_size <= old_size and not force:
                    self.stdout.write(self.style.WARNING(f'SKIP (no better: {old_size}B→{new_size}B)'))
                    skipped += 1
                    continue

                # 保存
                fname = f'{slug}.png'
                cf = ContentFile(png_data, name=fname)
                company.logo.save(fname, cf, save=True)
                self.stdout.write(self.style.SUCCESS(f'OK {old_size}B→{new_size}B'))
                updated += 1
            else:
                self.stdout.write(self.style.ERROR(f'FAIL (no logo found)'))
                skipped += 1

        session.close()
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Done! Updated: {updated}, Skipped: {skipped}, Total: {total}'
        ))

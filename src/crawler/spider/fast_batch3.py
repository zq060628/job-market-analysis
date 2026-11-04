"""
Fast batch 3: speed-optimized for 73 cities
- Reduced delays (still safe for anti-crawl)
- 12 diverse keywords covering all major professions
- 2 pages each (enough for small cities)
- Resume support
"""
import csv, json, os, sys, time, random, logging
from collections import Counter
from urllib.parse import quote
import requests
from DrissionPage import ChromiumPage

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# Fast settings
MAX_PAGES = 2
PAGE_DELAY = (1.0, 2.0)      # was (2,4)
KW_DELAY = (1.5, 2.5)        # was (2,4)
CITY_DELAY = (4, 7)          # was (8,15)
COOKIE_REFRESH = 10          # was 6

BOSS_CITIES = {
    '全国': 100010000, '北京': 101010100, '上海': 101020100, '天津': 101030100, '重庆': 101040100,
    '哈尔滨': 101050100, '齐齐哈尔': 101050200, '牡丹江': 101050300, '佳木斯': 101050400,
    '绥化': 101050500, '黑河': 101050600, '伊春': 101050700, '大庆': 101050800,
    '长春': 101060100, '吉林': 101060200, '四平': 101060300, '通化': 101060400,
    '沈阳': 101070100, '大连': 101070200, '鞍山': 101070300, '丹东': 101070600,
    '呼和浩特': 101080100, '包头': 101080200, '赤峰': 101080500,
    '石家庄': 101090100, '保定': 101090200, '张家口': 101090300, '唐山': 101090500,
    '廊坊': 101090600, '邯郸': 101091000, '秦皇岛': 101091100, '沧州': 101090700,
    '太原': 101100100, '大同': 101100200, '西安': 101110100, '咸阳': 101110200,
    '济南': 101120100, '青岛': 101120200, '淄博': 101120300, '烟台': 101120500,
    '潍坊': 101120600, '济宁': 101120700, '泰安': 101120800, '临沂': 101120900,
    '威海': 101121300, '聊城': 101121700, '日照': 101121500, '德州': 101120400,
    '乌鲁木齐': 101130100, '西宁': 101150100, '兰州': 101160100, '天水': 101160900,
    '银川': 101170100,
    '郑州': 101180100, '洛阳': 101180900, '南阳': 101180700, '新乡': 101180300,
    '开封': 101180800, '许昌': 101180400, '安阳': 101180200,
    '南京': 101190100, '苏州': 101190400, '无锡': 101190200, '常州': 101191100,
    '南通': 101190500, '徐州': 101190800, '扬州': 101190600, '镇江': 101190300,
    '盐城': 101190700, '淮安': 101190900, '泰州': 101191200,
    '武汉': 101200100, '宜昌': 101200900, '襄阳': 101200200, '荆州': 101200800,
    '杭州': 101210100, '宁波': 101210400, '温州': 101210700, '嘉兴': 101210300,
    '湖州': 101210200, '绍兴': 101210500, '金华': 101210900, '台州': 101210600,
    '合肥': 101220100, '芜湖': 101220300, '蚌埠': 101220200, '马鞍山': 101220500,
    '福州': 101230100, '厦门': 101230200, '泉州': 101230500, '莆田': 101230400,
    '南昌': 101240100, '九江': 101240200, '赣州': 101240700,
    '长沙': 101250100, '株洲': 101250300, '湘潭': 101250200, '衡阳': 101250400,
    '岳阳': 101251000, '常德': 101250600,
    '贵阳': 101260100, '遵义': 101260200,
    '成都': 101270100, '绵阳': 101270400, '宜宾': 101271100, '南充': 101270500,
    '泸州': 101271000, '德阳': 101271700,
    '广州': 101280100, '深圳': 101280600, '东莞': 101281600, '佛山': 101280800,
    '珠海': 101280700, '惠州': 101280300, '中山': 101281700, '汕头': 101280500,
    '江门': 101281100, '湛江': 101281000,
    '昆明': 101290100, '曲靖': 101290200,
    '南宁': 101300100, '桂林': 101300500, '柳州': 101300300,
    '海口': 101310100, '三亚': 101310200, '拉萨': 101140100,
}

# 12 diverse keywords covering all major professions
KEYWORDS = [
    'Java开发', '会计', '护士', '教师', '销售',
    '行政专员', '客服专员', '物流专员', '机械工程师',
    '平面设计', '人事专员', '采购专员',
]

CSV_HEADERS = ['job_name','job_place','job_company','job_scale','job_salary',
    'job_education','job_experience','job_label','job_skill','job_welfare',
    'city','type','industry_category','industry_sub','data_source']

BASE_URL = 'https://www.zhipin.com'
API_URL = 'https://www.zhipin.com/wapi/zpgeek/search/joblist.json'
PROGRESS_FILE = 'fast_batch3_progress.json'
OUTPUT = 'batch3_cities.csv'

CITIES = [
    '齐齐哈尔','牡丹江','佳木斯','绥化','黑河','伊春','大庆','四平','通化','鞍山','丹东',
    '呼和浩特','包头','赤峰','保定','唐山','邯郸','沧州','大同','咸阳','淄博','烟台',
    '济宁','临沂','威海','日照','德州','天水','银川','新乡','开封','许昌','安阳',
    '扬州','镇江','盐城','淮安','泰州','宜昌','襄阳','荆州','温州','嘉兴','金华','台州',
    '蚌埠','马鞍山','泉州','莆田','九江','赣州','湘潭','衡阳','岳阳','常德','遵义',
    '宜宾','南充','德阳','中山','汕头','江门','湛江','曲靖','桂林','柳州','三亚','拉萨',
    '沈阳','佛山','昆明','福州','厦门',
]

class Progress:
    def __init__(self, fp=PROGRESS_FILE):
        self.fp = fp
        self.done = set()
        if os.path.isfile(fp):
            try:
                with open(fp) as f:
                    self.done = set((i['city'],i['keyword']) for i in json.load(f).get('done',[]))
            except: pass
    def save(self):
        with open(self.fp,'w') as f:
            json.dump({'done':[{'city':c,'keyword':k} for c,k in sorted(self.done)],'count':len(self.done)}, f)
    def is_done(self, c, k): return (c,k) in self.done
    def mark(self, c, k): self.done.add((c,k)); self.save()

class FastCrawler:
    def __init__(self):
        self.browser = None
        self.session = None
        self.total = 0
        self.combo = 0
        self.progress = Progress()

    def _refresh_cookies(self):
        if self.browser:
            try: self.browser.quit()
            except: pass
        self.browser = ChromiumPage()
        self.session = requests.Session()
        try:
            self.browser.get('https://www.zhipin.com/web/geek/job?city=101010100&query=Java')
            time.sleep(2.5)
            cookies = {}
            raw = self.browser.cookies() if hasattr(self.browser, 'cookies') else []
            for c in (raw if isinstance(raw, list) else []):
                n = c.get('name','') if isinstance(c,dict) else getattr(c,'name','')
                v = c.get('value','') if isinstance(c,dict) else getattr(c,'value','')
                if n: cookies[n] = v
            for n, v in cookies.items():
                self.session.cookies.set(n, v, domain='.zhipin.com')
        except Exception as e:
            logger.warning(f'Cookie error: {e}')

    def _search(self, city, keyword):
        code = BOSS_CITIES.get(city, 100010000)
        jobs = []
        for page in range(1, MAX_PAGES + 1):
            kw = quote(keyword)
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
                'Accept': 'application/json, text/plain, */*',
                'Referer': f'{BASE_URL}/web/geek/job?city={code}&query={kw}&page={page}',
                'Origin': BASE_URL,
            }
            params = {'scene':'1','query':keyword,'city':str(code),'page':str(page),'pageSize':'30'}
            ok = False
            for _ in range(3):
                try:
                    resp = self.session.get(API_URL, params=params, headers=headers, timeout=15)
                    if resp.status_code == 200:
                        d = resp.json()
                        if d.get('code') == 0:
                            jl = d.get('zpData',{}).get('jobList',[])
                            if not jl: ok = True; break
                            jobs.extend(jl); ok = True
                            if len(jl) < 30: break
                            break
                        else: time.sleep(1)
                    elif resp.status_code == 403: return None, []
                    else: time.sleep(0.5)
                except: time.sleep(1)
            if not ok: break
            time.sleep(random.uniform(*PAGE_DELAY))
        return len(jobs), jobs

    def _parse(self, jobs, city, keyword):
        rows = []
        for j in jobs:
            rows.append([
                j.get('jobName',''), j.get('areaDistrict',''), j.get('brandName',''),
                j.get('brandScaleName',''), j.get('salaryDesc',''), j.get('jobDegree',''),
                j.get('jobExperience',''), ','.join(j.get('jobLabels',[])),
                ','.join(j.get('skills',[])), ','.join(j.get('welfareList',[])),
                j.get('cityName',city), keyword, '','','BOSS直聘',
            ])
        return rows

    def _save(self, rows):
        if not rows: return
        exists = os.path.isfile(OUTPUT)
        with open(OUTPUT, 'a' if exists else 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            if not exists: w.writerow(CSV_HEADERS)
            w.writerows(rows)
        self.total += len(rows)

    def run(self):
        logger.info(f'Fast Batch 3: {len(CITIES)} cities x {len(KEYWORDS)} keywords x {MAX_PAGES}p')
        self._refresh_cookies()
        try:
            for ci, city in enumerate(CITIES):
                if ci > 0: time.sleep(random.uniform(*CITY_DELAY))
                logger.info(f'[{ci+1}/{len(CITIES)}] {city}')
                city_total = 0
                for kw in KEYWORDS:
                    if self.progress.is_done(city, kw): continue
                    if self.combo > 0 and self.combo % COOKIE_REFRESH == 0:
                        self._refresh_cookies(); time.sleep(2)
                    tc, jobs = self._search(city, kw)
                    if jobs:
                        rows = self._parse(jobs, city, kw)
                        self._save(rows); self.combo += 1; city_total += len(rows)
                        self.progress.mark(city, kw)
                    elif tc == 0:
                        self.progress.mark(city, kw)
                    else:
                        self._refresh_cookies(); time.sleep(3)
                        tc2, jobs2 = self._search(city, kw)
                        if jobs2:
                            rows = self._parse(jobs2, city, kw)
                            self._save(rows); self.combo += 1; city_total += len(rows)
                            self.progress.mark(city, kw)
                    time.sleep(random.uniform(*KW_DELAY))
                logger.info(f'  {city}: {city_total} | Total: {self.total}')
        except KeyboardInterrupt:
            logger.info('Interrupted - progress saved')
        finally:
            if self.browser:
                try: self.browser.quit()
                except: pass
        logger.info(f'Done! {self.total} records -> {OUTPUT}')
        return self.total

if __name__ == '__main__':
    FastCrawler().run()

"""Publisher RSS only. No stored stories or replacement text."""
import datetime as dt,email.utils,re,time
from urllib.parse import urlparse
from urllib.request import Request,urlopen
from html.parser import HTMLParser
import xml.etree.ElementTree as ET
from news import clean,topic_of,sentences,draft

feeds={'ESS News':'https://www.ess-news.com/feed/',
'pv magazine India':'https://www.pv-magazine-india.com/feed/',
'pv magazine USA':'https://www.pv-magazine-usa.com/feed/',
'pv magazine Australia':'https://www.pv-magazine-australia.com/feed/',
'RenewEconomy':'https://reneweconomy.com.au/feed/',
'Power Technology':'https://www.power-technology.com/feed/',
'Offshore Energy':'https://www.offshore-energy.biz/feed/',
'Mercom India':'https://www.mercomindia.com/feed/',
'IEEE Spectrum':'https://spectrum.ieee.org/feeds/feed.rss',
'Oilprice':'https://oilprice.com/rss/main','TechCrunch':'https://techcrunch.com/feed/',
'Energy Storage News':'https://www.energy-storage.news/feed/',
'pv magazine':'https://www.pv-magazine.com/feed/',
'ThinkGeoEnergy':'https://www.thinkgeoenergy.com/feed/',
'Utility Dive':'https://www.utilitydive.com/feeds/news/',
'ThinkGeoEnergy AI':'https://www.thinkgeoenergy.com/tag/ai/feed/',
'ThinkGeoEnergy ML':'https://www.thinkgeoenergy.com/tag/artificial-intelligence/feed/',
'pv magazine AI':'https://www.pv-magazine.com/tag/artificial-intelligence/feed/',
'Drilling Contractor':'https://www.drillingcontractor.org/feed'}

class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows=[]
        self.p=None
        self.article=False
    def handle_starttag(self,tag,attrs):
        if tag=='article':self.article=True
        if tag=='p' and self.article:self.p=[]
    def handle_data(self,text):
        if self.p is not None:self.p.append(text)
    def handle_endtag(self,tag):
        if tag=='article':self.article=False
        if tag=='p' and self.p is not None:
            s=clean(''.join(self.p))
            if len(s.split())>=6:self.rows.append(s)
            self.p=None
def get(url):
    with urlopen(Request(url,headers={'User-Agent':'PulseEnergyReader/2.0'}),timeout=9) as f:
        return f.read(4000000)
def fresh(ts,hours=168):
    return 0 <= time.time()-ts < hours*3600

def parse(data,name):
    rows=[]
    for item in ET.fromstring(data).iter('item'):
        try:
            raw=item.findtext('pubDate') or item.findtext('{http://purl.org/dc/elements/1.1/}date','')
            try:published=email.utils.parsedate_to_datetime(raw)
            except ValueError:published=dt.datetime.fromisoformat(raw.replace('Z','+00:00'))
            if not published.tzinfo or not fresh(published.timestamp()):continue
            title=clean(item.findtext('title',''))
            url=item.findtext('link','').strip()
            port=urlparse(url)
            if port.scheme not in ('http','https') or not port.hostname or '\\' in url or not 2<len(title)<180:continue
            body=max([clean(item.findtext(tag,'') or '') for tag in ('description','{http://purl.org/rss/1.0/modules/content/}encoded')],key=len)[:24000]
            body=re.split(r' The post .+ appeared first',body)[0].strip()
            if not topic_of(title+' '+body):continue
            rows.append(dict(title=title,url=url,origin=name,body=body,ts=published.timestamp(),date=published.astimezone().strftime('%d %b %Y, %H:%M %Z')))
        except (TypeError,ValueError,OverflowError,AttributeError):continue
    return rows
def fetch(name):
    try:
        rows=parse(get(feeds[name]),name)
        return rows,f'{name} · {len(rows)} matches'
    except Exception as exc:
        print(name,exc,flush=True)
        return [],name+' · unavailable'
def prepare(r):
    body=r['body']
    host=urlparse(r['url']).hostname
    domain=urlparse(feeds[r['origin']]).hostname.removeprefix('www.')
    if len(body.split())<34 and (host==domain or host.endswith('.'+domain)):
        try:
            page=Paragraphs()
            page.feed(get(r['url']).decode('utf8','replace'))
            full=' '.join(page.rows)[:24000]
            if len(full)>len(body) and topic_of(r['title']+' '+full):body=full
        except Exception as exc:print('Article unavailable:',exc,flush=True)
    try:
        script=draft(r['title'],body)
        if len(' '.join(script[1:-1]).split())<25:return None
        return dict(r,body=body,topic=topic_of(r['title']+' '+body))
    except ValueError:return None

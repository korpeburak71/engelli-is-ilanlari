from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Dict, List, Tuple
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36","Accept-Language":"tr-TR,tr;q=0.9"}
TIMEOUT=(2.5,4.5)


def get_html(url:str)->str|None:
    try:
        r=requests.get(url,headers=HEADERS,timeout=TIMEOUT,allow_redirects=True)
        r.raise_for_status()
        return r.text
    except requests.RequestException:
        return None


def unique(items:List[Dict])->List[Dict]:
    seen=set(); out=[]
    for item in items:
        url=item.get("url","")
        if url and url not in seen:
            seen.add(url); out.append(item)
    return out


def scrape_kariyer()->List[Dict]:
    html=get_html("https://www.kariyer.net/is-ilanlari/engelli")
    if not html:return []
    soup=BeautifulSoup(html,"html.parser"); out=[]
    for a in soup.find_all("a",href=re.compile(r"/is-ilani/")):
        href=a.get("href",""); href=href if href.startswith("http") else "https://www.kariyer.net"+href
        title=re.sub(r"\s+"," ",(a.get("title") or a.get("aria-label") or a.get_text(" ",strip=True) or "")).strip()
        if len(title)>=3: out.append({"title":title,"company":"","location":"","url":href.split("?")[0],"source":"kariyer.net"})
    return unique(out)


def scrape_yenibiris()->List[Dict]:
    html=get_html("https://www.yenibiris.com/is-ilanlari/engelli")
    if not html:return []
    soup=BeautifulSoup(html,"html.parser"); out=[]
    for a in soup.find_all("a",href=re.compile(r"/is-ilani/")):
        href=a.get("href",""); href=href if href.startswith("http") else "https://www.yenibiris.com"+href
        title=re.sub(r"\s+"," ",(a.get("title") or a.get_text(" ",strip=True) or "")).strip()
        if len(title)>=3: out.append({"title":title,"company":"","location":"","url":href.split("?")[0],"source":"yenibiris.com"})
    return unique(out)


def scrape_linkedin()->List[Dict]:
    url="https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?"+urlencode({"keywords":"engelli","location":"Türkiye","start":0})
    html=get_html(url)
    if not html:return []
    soup=BeautifulSoup(html,"html.parser"); out=[]
    for card in soup.find_all("div",class_=re.compile("base-search-card")):
        link=card.find("a",class_=re.compile("base-card__full-link")); title_el=card.find("h3",class_=re.compile("base-search-card__title"))
        if not link or not title_el:continue
        title=title_el.get_text(" ",strip=True); company_el=card.find("h4",class_=re.compile("base-search-card__subtitle")); loc_el=card.find("span",class_=re.compile("job-search-card__location"))
        company=company_el.get_text(" ",strip=True) if company_el else ""; location=loc_el.get_text(" ",strip=True) if loc_el else ""
        if "engel" not in f"{title} {company}".casefold():continue
        href=link.get("href","").split("?")[0]
        if href: out.append({"title":title,"company":company,"location":location,"url":href,"source":"linkedin.com"})
    return unique(out)


def scrape_all()->Tuple[List[Dict],Dict[str,Dict]]:
    funcs={"Kariyer.net":scrape_kariyer,"Yenibiriş":scrape_yenibiris,"LinkedIn":scrape_linkedin}
    combined=[]; states={}
    pool=ThreadPoolExecutor(max_workers=3)
    futures={pool.submit(fn):name for name,fn in funcs.items()}
    done,not_done=wait(futures,timeout=9)
    for future in done:
        name=futures[future]
        try:
            items=future.result(); combined.extend(items)
            states[name]={"ok":True,"count":len(items),"message":"İlan bulundu" if items else "Otomatik sonuç alınamadı"}
        except Exception as exc:
            states[name]={"ok":False,"count":0,"message":str(exc)}
    for future in not_done:
        name=futures[future]; future.cancel(); states[name]={"ok":False,"count":0,"message":"Zaman aşımı"}
    pool.shutdown(wait=False,cancel_futures=True)
    states["İŞKUR"]={"ok":True,"count":0,"message":"Resmî arama düğmesiyle açılır"}
    return combined,states

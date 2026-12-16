"""URL safety, link parsing, file classification, and search-provider helpers."""
import asyncio
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
import json
import httpx
from functools import lru_cache
from datetime import date, datetime, timezone
from html import unescape
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

CONTENT_TYPES = {"application/pdf": ".pdf", "application/zip": ".zip", "application/x-iso9660-image": ".iso", "application/octet-stream": ""}


@lru_cache(maxsize=512)
def _public_host(host, port, allow_local_fixture):
    if allow_local_fixture and host in {"localhost", "127.0.0.1", "::1"}: return True
    try: addresses = {row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except socket.gaierror: return False
    try: return bool(addresses) and all(ipaddress.ip_address(value).is_global for value in addresses)
    except ValueError: return False

def public_url(url, allow_local_fixture=False):
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        return False
    host = p.hostname.rstrip(".").lower()
    return _public_host(host, p.port or 443, allow_local_fixture)


def file_extension(url, headers=None):
    headers = headers or {}
    path = unquote(urlsplit(url).path).lower()
    match = re.search(r"(\.[a-z0-9]{1,12})$", path)
    if match:
        return match.group(1)
    disposition = headers.get("content-disposition", "")
    named = re.search(r"filename\*?=(?:UTF-8''|\"?)([^;\"]+)", disposition, re.I)
    if named:
        match = re.search(r"(\.[a-z0-9]{1,12})$", unquote(named.group(1)).lower())
        if match:
            return match.group(1)
    return CONTENT_TYPES.get(headers.get("content-type", "").split(";", 1)[0].lower(), "")


def extract_links(html, base):
    soup = BeautifulSoup(html, "html.parser")
    return [urljoin(base, tag["href"]) for tag in soup.select("a[href]")]


def page_metadata(html, policy):
    soup = BeautifulSoup(html, "html.parser")
    names = ("uploaddate", "datecreated") if policy == "upload_only" else ("uploaddate", "datecreated", "datepublished", "datemodified", "modified_time")
    for tag in soup.select("meta, time"):
        key = " ".join(str(tag.get(a, "")) for a in ("name", "property", "itemprop")).lower()
        value = tag.get("content") or tag.get("datetime")
        if value and any(name in key for name in names):
            label = "upload" if ("upload" in key or "created" in key) else ("published" if "published" in key else "modified")
            return value.strip(), label
    # Public Google Drive preview pages expose the filename in og:title; no date is invented.
    title = soup.find("meta", attrs={"property": "og:title"})
    return "", "" if title else ""


def date_in_range(value, start, end):
    if not value:
        return start is None and end is None
    try:
        text = value.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None: parsed = parsed.replace(tzinfo=timezone.utc)
        parsed = parsed.astimezone(timezone.utc)
    except ValueError:
        match = re.search(r"\d{4}-\d{2}-\d{2}", value)
        if not match: return start is None and end is None
        parsed = datetime.combine(date.fromisoformat(match.group(0)), datetime.min.time(), timezone.utc)
    if isinstance(start, date) and not isinstance(start, datetime): start = datetime.combine(start, datetime.min.time(), timezone.utc)
    if isinstance(end, date) and not isinstance(end, datetime): end = datetime.combine(end, datetime.max.time(), timezone.utc)
    return (start is None or parsed >= start) and (end is None or parsed <= end)


def drive_download(url):
    parsed = urlsplit(url)
    if (parsed.hostname or '').lower() != "drive.google.com":
        return url
    ident = parse_qs(parsed.query).get("id", [None])[0] or re.search(r"/d/([\w-]+)", parsed.path)
    ident = ident.group(1) if hasattr(ident, "group") else ident
    return f"https://drive.google.com/uc?export=download&id={ident}" if ident else url

def jsonld_file_metadata(html, file_url, policy):
    """Return date evidence only when a JSON-LD asset explicitly names this URL."""
    soup = BeautifulSoup(html, "html.parser")
    wanted = file_url.rstrip("/")
    for script in soup.select('script[type="application/ld+json"]'):
        try: data = json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError): continue
        pending=[data];nodes=[]
        while pending and len(nodes)<10000:
            value=pending.pop()
            if isinstance(value,dict):
                nodes.append(value);pending.extend(v for v in value.values() if isinstance(v,(dict,list)))
            elif isinstance(value,list):pending.extend(value)
        for node in nodes:
            if not isinstance(node, dict): continue
            kind = node.get("@type", "")
            if isinstance(kind, list): kind = " ".join(kind)
            if "MediaObject" not in kind and "DataDownload" not in kind: continue
            urls = [node.get("contentUrl"), node.get("url")]
            if not any(isinstance(value, str) and value.rstrip("/") == wanted for value in urls): continue
            for key, source in (("uploadDate", "upload"), ("dateCreated", "upload"), ("datePublished", "published"), ("dateModified", "modified")):
                if key in node and (policy != "upload_only" or source == "upload"):
                    return str(node[key]), source
    return "", ""

def drive_preview_extension(html, url):
    if urlsplit(url).hostname.lower() != "drive.google.com": return ""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.find("meta", attrs={"property": "og:title"})
    return file_extension(title.get("content", "")) if title else ""


async def search_urls(client, provider, term, extensions, brave_api_key=None, google_search_api_key=None):
    query=term.strip()
    if extensions and not re.search(r'\b(?:filetype|ext):',query,re.I):
        types=' OR '.join(f"filetype:{x.lstrip('.')}" for x in extensions)
        query=f'({query}) ({types})' if query else f'({types})'
    if provider == 'google_serper':
        if not google_search_api_key:raise ValueError('Google search requires a Serper API key. Add it in crawler setup.')
        for attempt in range(3):
            try:
                response=await client.post('https://google.serper.dev/search',headers={'X-API-KEY':google_search_api_key},json={'q':query.strip(),'num':10})
            except (httpx.TimeoutException,httpx.NetworkError) as exc:
                if attempt==2:raise RuntimeError('Serper search is temporarily unreachable after 3 attempts. The crawler will retry on its next cycle.') from exc
                await asyncio.sleep(2**attempt);continue
            if response.status_code not in (500,502,503,504):break
            if attempt==2:raise RuntimeError(f'Serper returned a temporary server error (HTTP {response.status_code}) after 3 attempts. The crawler will retry on its next cycle.')
            await asyncio.sleep(2**attempt)
        if response.status_code in (401,403):raise RuntimeError('Serper rejected the API key or access. Check the key in crawler setup.')
        if response.status_code==429:raise RuntimeError('Serper search quota or rate limit reached. Check your Serper dashboard.')
        response.raise_for_status()
        return [item['link'] for item in response.json().get('organic',[]) if item.get('link')]
    if provider == "brave":
        if not brave_api_key:
            raise ValueError("Brave search requires brave_api_key")
        response = await client.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": 20}, headers={"Accept": "application/json", "X-Subscription-Token": brave_api_key})
        response.raise_for_status()
        return [item["url"] for item in response.json().get("web", {}).get("results", []) if item.get("url")]
    if provider == "bing":
        return await _bing_rss(client, query)
    response = await client.get("https://html.duckduckgo.com/html/", params={"q": query})
    blocked = response.status_code in (202, 403, 429) or "captcha" in response.text.lower() or "anomaly" in response.text.lower()
    if not blocked:
        response.raise_for_status()
        urls = [a.get("href") for a in BeautifulSoup(response.text, "html.parser").select("a.result__a[href]")]
        if urls: return urls
    # This is an ordinary public RSS endpoint, used only after DDG's public HTML
    # page is challenged or empty.  It does not authenticate or solve challenges.
    try:
        return await _bing_rss(client, query)
    except Exception as exc:
        reason = "blocked" if blocked else "returned no result links"
        raise RuntimeError(f"DuckDuckGo {reason}; Bing RSS fallback unavailable: {exc}") from exc


async def _bing_rss(client, query):
    response = await client.get("https://www.bing.com/search", params={"format": "rss", "q": query})
    response.raise_for_status()
    try:
        root = ET.fromstring(response.content)
    except ET.ParseError as exc:
        raise RuntimeError("Bing RSS returned invalid XML") from exc
    urls = [node.text.strip() for node in root.findall("./channel/item/link") if node.text and node.text.strip()]
    if not urls: raise RuntimeError("Bing RSS returned no result links")
    return urls

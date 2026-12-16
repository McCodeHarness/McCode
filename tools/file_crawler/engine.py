"""Bounded, polite crawler which records public file metadata only."""
import asyncio
import re
import time
from fnmatch import fnmatchcase
from datetime import date, datetime, time as clock_time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import urlsplit, unquote

import httpx

from .discovery import date_in_range, drive_download, extract_links, file_extension, public_url, search_urls, jsonld_file_metadata, drive_preview_extension, page_metadata


def validate_config(config):
    raw = dict(config or {})
    terms = [str(x).strip() for x in raw.get("terms", []) if str(x).strip()]
    extensions = [str(x).strip().lower() for x in raw.get("extensions", []) if str(x).strip()]
    extensions = [x if x.startswith(".") else "." + x for x in extensions]
    seeds = [str(x).strip() for x in raw.get("seeds", []) if str(x).strip()]
    file_name = str(raw.get('file_name') or '').strip()
    web_text = str(raw.get('web_text') or '').strip()
    policy = raw.get("date_policy") or "upload_only"
    if policy not in ("upload_only", "published_or_modified"):
        raise ValueError("date_policy must be upload_only or published_or_modified")
    def parse(name):
        value = raw.get(name) or None
        if value:
            try: return date.fromisoformat(value)
            except ValueError: raise ValueError(f"{name} must be YYYY-MM-DD")
    start, end = parse("start_date"), parse("end_date")
    if start and end and start > end: raise ValueError("start_date must be before end_date")
    provider = raw.get("search_provider") or "bing"
    if provider not in ("duckduckgo", "bing", "brave", "google_serper"): raise ValueError("Choose DuckDuckGo, Bing, Brave, or Google (Serper)")
    if provider == 'google_serper' and not raw.get('google_search_api_key'):raise ValueError('Google search requires a Serper API key. Add it in crawler setup.')
    if provider == "brave" and not raw.get("brave_api_key"): raise ValueError("Brave search requires brave_api_key")
    try: ZoneInfo(raw.get("timezone", "UTC"))
    except ZoneInfoNotFoundError: raise ValueError("timezone must be a valid IANA timezone")
    # Keep UI-owned settings (for example a Sheets destination) intact while
    # normalizing the crawler's own contract fields.
    def number(name,default):return default if raw.get(name) in (None,'') else int(raw[name])
    normalized = dict(raw)
    normalized.update(file_name=file_name, web_text=web_text)
    normalized.update({"terms": terms, "extensions": sorted(set(extensions)), "seeds": seeds, "start_date": start.isoformat() if start else None, "end_date": end.isoformat() if end else None, "rolling_24h": bool(start and end and start == end), "date_policy": policy, "repeat_seconds": number("repeat_seconds",300), "concurrency": number("concurrency",2), "max_pages_per_cycle": number("max_pages_per_cycle",100), "search_provider": provider, "brave_api_key": raw.get("brave_api_key", ""), "allow_local_fixture": bool(raw.get("allow_local_fixture", False))})
    if normalized["repeat_seconds"] < 60: raise ValueError("repeat_seconds must be at least 60")
    if not 1 <= normalized["concurrency"] <= 4: raise ValueError("concurrency must be 1 through 4")
    if not 1 <= normalized["max_pages_per_cycle"] <= 1000: raise ValueError("max_pages_per_cycle must be 1 through 1000")
    return normalized


class Crawler:
    def __init__(self, store, config_dict):
        self.store, self.config = store, validate_config(config_dict)
        self.status = {"running": False, "pages_checked": 0, "files_found": 0, "cycles": 0, "last_error": "", "last_cycle_at": None}
        self._host_seen = {}
        self._robots = {}

    def _name_matches(self, url, headers=None, name=''):
        pattern = self.config['file_name'].casefold()
        if not pattern: return True
        disposition = (headers or {}).get('content-disposition', '')
        match = re.search(r"filename\*?=(?:UTF-8''|\"?)([^;\"]+)", disposition, re.I)
        candidate = unquote(name or (match.group(1) if match else urlsplit(url).path.rsplit('/', 1)[-1])).casefold()
        return fnmatchcase(candidate, pattern) if any(c in pattern for c in '*?') else pattern in candidate

    def _file_matches(self, url, headers=None, name=''):
        ext = file_extension(name or url, headers)
        return bool(ext and ext not in ('.html', '.htm', '.php', '.asp', '.aspx') and
                    (not self.config['extensions'] or ext in self.config['extensions']) and
                    self._name_matches(url, headers, name))

    def _queries(self):
        extras = ' '.join(x for x in (self.config['file_name'].replace('*', ' ').replace('?', ' ').strip(), self.config['web_text']) if x)
        if self.config['terms']: return [' '.join(x for x in (term, extras) if x) for term in self.config['terms']]
        if extras: return [extras]
        return [f"filetype:{ext.lstrip('.')}" for ext in self.config['extensions']]

    async def run(self, stop_event):
        self.status["running"] = True
        try:
            while not stop_event.is_set():
                cycle=asyncio.create_task(self.cycle(stop_event))
                stopped=asyncio.create_task(stop_event.wait())
                try:
                    await asyncio.wait((cycle,stopped),return_when=asyncio.FIRST_COMPLETED)
                    if stopped.done() and not cycle.done():cycle.cancel()
                    await asyncio.gather(cycle,return_exceptions=False)
                except asyncio.CancelledError:
                    if not stop_event.is_set():raise
                finally:
                    cycle.cancel();stopped.cancel()
                    await asyncio.gather(cycle,stopped,return_exceptions=True)
                if stop_event.is_set(): break
                try: await asyncio.wait_for(stop_event.wait(), self.config["repeat_seconds"])
                except asyncio.TimeoutError: pass
        finally:
            self.status["running"] = False

    async def cycle(self, stop_event):
        self.status["last_error"] = ""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=8), follow_redirects=False, trust_env=False, headers={"User-Agent": "McCodeFileCrawler/1.0 (+metadata-only)"}) as client:
                for seed in self.config["seeds"]: self.store.enqueue(seed)
                queries = self._queries()
                for term in queries:
                    if stop_event.is_set(): break
                    options={'google_search_api_key':self.config.get('google_search_api_key','')} if self.config['search_provider']=='google_serper' else {}
                    try:
                        urls=await search_urls(client,self.config['search_provider'],term,self.config['extensions'],self.config['brave_api_key'],**options)
                        for url in urls:self.store.enqueue(url,term)
                    except (httpx.HTTPError,RuntimeError) as exc:
                        self.status['last_error']=self._safe_error(exc)
                left = self.config["max_pages_per_cycle"]
                while left > 0 and not stop_event.is_set():
                    batch = self.store.next_links(min(self.config["concurrency"], left))
                    if not batch: break
                    await asyncio.gather(*(self._visit(client, item, stop_event) for item in batch))
                    left -= len(batch)
        except Exception as exc:
            self.status["last_error"] = self._safe_error(exc)
        finally:
            self.status["cycles"] += 1
            self.status["last_cycle_at"] = time.time()

    async def _visit(self, client, item, stop_event):
        url = item["url"]
        try:
            if not await asyncio.to_thread(public_url,url,self.config['allow_local_fixture']): return
            host = urlsplit(url).hostname.lower()
            if not await self._robots_allowed(client, url): return
            wait = max(0, .2 - (time.monotonic() - self._host_seen.get(host, 0)))
            if wait: await asyncio.sleep(wait)
            if stop_event.is_set(): return
            response = await client.head(url)
            if response.status_code in (405, 501): response = await self._bounded_get(client, url)
            # HEAD identifies ordinary files cheaply.  Pages need a bounded GET because
            # their links and declared dates are deliberately never inferred from HTTP.
            elif "html" in response.headers.get("content-type", "").lower():
                response = await self._bounded_get(client, url)
            self._host_seen[host] = time.monotonic(); self.status["pages_checked"] += 1
            if response.is_redirect:
                target = str(response.headers.get("location", ""))
                from urllib.parse import urljoin
                target = urljoin(url, target)
                if await asyncio.to_thread(public_url,target,self.config['allow_local_fixture']): self.store.enqueue(target, item["search_term"], item["depth"])
                return
            if response.status_code in (403, 429): raise RuntimeError(f"{host} blocked request ({response.status_code}); will retry later")
            response.raise_for_status()
            ext = file_extension(str(response.url), response.headers)
            if 'html' not in response.headers.get('content-type', '').lower() and self._file_matches(str(response.url), response.headers):
                # A file response has no website HTML in which to verify a source-text filter.
                if self.config['web_text']: return
                value, source = "", ""
                if self.config['date_policy']=='published_or_modified' and response.headers.get('last-modified'):
                    from email.utils import parsedate_to_datetime
                    try:value=parsedate_to_datetime(response.headers['last-modified']).isoformat();source='HTTP modified'
                    except (ValueError,TypeError,OverflowError):pass
                if date_in_range(value, *self._date_bounds()):
                    displayed = f"{value} ({source})" if value and source != "upload" else value
                    if self.store.add_result({"search_term": item["search_term"], "hosting_site_url": f"{urlsplit(str(response.url)).scheme}://{urlsplit(str(response.url)).netloc}", "date_uploaded": displayed, "file_url": drive_download(str(response.url)), "date_source": source, "found_at": ""}): self.status["files_found"] += 1
                return
            if "html" in response.headers.get("content-type", "").lower():
                html = response.text[:1048576]
                text_matches = not self.config['web_text'] or self.config['web_text'].casefold() in html.casefold()
                start, end = self._date_bounds()
                if text_matches and not self.config['extensions'] and not self.config['file_name']:
                    value, source = page_metadata(html, self.config['date_policy'])
                    if date_in_range(value, start, end):
                        if self.store.add_result({'search_term': item['search_term'] or self.config['web_text'], 'hosting_site_url': str(response.url), 'date_uploaded': value, 'file_url': str(response.url), 'date_source': source, 'found_at': ''}): self.status['files_found'] += 1
                drive_ext = drive_preview_extension(html, str(response.url))
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html, "html.parser")
                title = soup.find('meta', attrs={'property':'og:title'})
                drive_name = title.get('content', '') if title else ''
                if text_matches and drive_ext and self._file_matches(str(response.url), name=drive_name) and date_in_range("", start, end):
                    self.store.add_result({"search_term": item["search_term"], "hosting_site_url": f"{urlsplit(str(response.url)).scheme}://{urlsplit(str(response.url)).netloc}", "date_uploaded": "", "file_url": drive_download(str(response.url)), "date_source": "", "found_at": ""})
                for tag in soup.select("a[href]"):
                    from urllib.parse import urljoin
                    link = urljoin(str(response.url), tag["href"])
                    is_public = await asyncio.to_thread(public_url,link,self.config['allow_local_fixture'])
                    if is_public and item['depth'] < 4: self.store.enqueue(link, item["search_term"], item["depth"] + 1)
                    # Strict matching requires metadata attached to this specific file link.
                    # A page's own creation date says nothing about when every linked asset arrived.
                    declared_date = tag.get("data-upload-date") or tag.get("data-date-created") or ""
                    declared_source = "upload" if declared_date else ""
                    if not declared_date:
                        declared_date, declared_source = jsonld_file_metadata(html, link, self.config["date_policy"])
                    if text_matches and is_public and self._file_matches(link) and date_in_range(declared_date, start, end):
                        shown = declared_date
                        if self.store.add_result({"search_term": item["search_term"], "hosting_site_url": f"{urlsplit(str(response.url)).scheme}://{urlsplit(str(response.url)).netloc}", "date_uploaded": shown, "file_url": drive_download(link), "date_source": declared_source, "found_at": ""}): self.status["files_found"] += 1
        except (httpx.HTTPError, RuntimeError) as exc:
            self.status["last_error"] = self._safe_error(exc)
            self.store.finish_link(url, retry=False)
        finally:
            self.store.finish_link(url)

    async def _robots_allowed(self, client, url):
        """Honor the simple, common Disallow form for this crawler's user agent."""
        parts = urlsplit(url); origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            try:
                response = await self._bounded_get(client, origin + "/robots.txt", 262144)
                rules, active = [], False
                if response.status_code in (401, 403):
                    self._robots[origin] = ["/"]
                elif response.status_code == 200:
                    for raw in response.text[:262144].splitlines():
                        key, _, value = raw.partition(":")
                        key, value = key.strip().lower(), value.strip()
                        if key == "user-agent": active = value in ("*", "mccodefilecrawler")
                        elif key == "disallow" and active and value: rules.append(value)
                    self._robots[origin] = rules
                else:
                    self._robots[origin] = []
            except httpx.HTTPError:
                # Network failure is not permission to evade access controls: defer this URL.
                self._robots[origin] = ["/"]
        return not any(parts.path.startswith(prefix) for prefix in self._robots[origin])

    def _safe_error(self, exc):
        message = str(exc)
        for field in ('brave_api_key','google_search_api_key'):
            key=self.config.get(field,'')
            if key:message=message.replace(key,'[redacted]')
        return message

    async def _bounded_get(self, client, url, limit=1048576):
        """Read at most one HTML-sized response; never trust Range to be honored."""
        async with client.stream("GET", url, headers={"Range": f"bytes=0-{limit - 1}"}) as raw:
            body = bytearray()
            async for chunk in raw.aiter_bytes():
                body.extend(chunk[:limit-len(body)])
                if len(body) >= limit: break
            # aiter_bytes has already decoded gzip/deflate. Keeping the wire
            # encoding header makes Response try to decompress the HTML again.
            headers=raw.headers.copy()
            for name in ('content-encoding','content-length','transfer-encoding'):
                headers.pop(name,None)
            return httpx.Response(raw.status_code, headers=headers, content=bytes(body), request=raw.request)

    def _date_bounds(self):
        if self.config.get("rolling_24h"):
            now = datetime.now(timezone.utc)
            return now - timedelta(hours=24), now
        zone = ZoneInfo(self.config.get("timezone", "UTC"))
        start = datetime.combine(date.fromisoformat(self.config["start_date"]), clock_time.min, zone).astimezone(timezone.utc) if self.config["start_date"] else None
        end = datetime.combine(date.fromisoformat(self.config["end_date"]), clock_time.max, zone).astimezone(timezone.utc) if self.config["end_date"] else None
        return start, end

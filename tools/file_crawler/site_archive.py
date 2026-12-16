"""Local, anonymous, same-origin public reading archive for File Scout."""
import asyncio
from collections import deque
from datetime import datetime, timezone
from hashlib import sha256
import ipaddress
import json
from pathlib import Path
import re
import secrets
import socket
from urllib.parse import urljoin, urlsplit, unquote
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import httpx

AGENT = "McCodeArchive"
MIB = 1024 * 1024
MEDIA = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
         "image/gif": ".gif", "application/pdf": ".pdf", "image/avif": ".avif"}
HTML = {"text/html", "application/xhtml+xml"}
DELAY = 0.6


def clean(value, base=""):
    """Only retain ordinary public links, stripping fragments and tracking parameters."""
    try:
        if len(value) > 2048 or "\\" in value:
            return None
        url = httpx.URL(urljoin(base, value))
        if url.scheme not in ("http", "https") or not url.host or url.userinfo or url.port is not None:
            return None
        if re.search(r"(?i)(?:token|secret|password|sessionid|api[-_]?key|/logout|/signout)", unquote(url.path)):
            return None
        query = [(k, v) for k, v in url.params.multi_items()
                 if k in {"page", "p", "id", "offset", "year", "month"} and re.fullmatch(r"\d{1,10}", v)]
        return str(url.copy_with(fragment=None, query=str(httpx.QueryParams(query)).encode() if query else None))
    except (ValueError, httpx.InvalidURL):
        return None


async def resolve(host):
    rows = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(row[4][0]) for row in rows]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise ValueError("Enter a public website address.")
    return str(min(addresses, key=lambda ip: ip.version))


async def fetch(client, url, address, cap):
    # Pin the validated address throughout a run, retaining the site's TLS name.
    target = httpx.URL(url)
    client.cookies.clear()
    async with client.stream("GET", target.copy_with(host=address),
                             headers={"Host": target.netloc.decode("ascii")},
                             extensions={"sni_hostname": target.raw_host.decode("ascii")}) as response:
        headers = response.headers
        if response.status_code != 200:
            return response.status_code, headers, b""
        data = bytearray()
        async for chunk in response.aiter_bytes(65536):
            if len(data) + len(chunk) > cap:
                raise ValueError("File exceeds size limit")
            data.extend(chunk)
        return 200, headers, bytes(data)


def parse_page(data, url, directives):
    soup = BeautifulSoup(data, "html.parser")
    tags = {str(tag.get("name", "")).lower(): tag.get("content", "") for tag in soup.find_all("meta")}
    rules = (directives + "," + tags.get("robots", "")).lower()
    if "noarchive" in rules or "noindex" in rules or "none" in rules.split(","):
        raise ValueError("Page opted out")
    for tag in soup.select("script, style, form, template, [hidden], noscript"):
        tag.decompose()
    base = soup.find("base", href=True)
    root = clean(base["href"], url) if base else url
    links, images = {}, {}
    if "nofollow" not in rules:
        for tag in soup.find_all(["a", "img"], limit=3000):
            image = tag.name == "img"
            link = clean(tag.get("src" if image else "href", ""), root or url)
            if link and link != url and "nofollow" not in tag.get("rel", []):
                (images if image else links)[link] = (tag.get("alt", "") if image else tag.get_text(" ", strip=True))[:200]
    meta = {"title": soup.title.get_text(" ", strip=True)[:512] if soup.title else "",
            "description": tags.get("description", "")[:1024],
            "headings": [h.get_text(" ", strip=True)[:500] for h in soup.find_all(re.compile("^h[1-6]$"), limit=300)],
            "links": links, "images": images}
    return meta, soup.get_text("\n", strip=True).encode("utf-8")


class Archive:
    def __init__(self):
        self.task = None
        self.status = {"running": False, "state": "Ready", "folder": str(Path.home() / "Documents" / "Site archives")}

    def start(self, config):
        if self.task and not self.task.done():
            raise ValueError("A site archive is already running.")
        url = clean(str(config.get("url", "")).strip())
        if not url:
            raise ValueError("Enter a public homepage beginning with https:// or http:// on its standard port.")
        folder = Path(str(config.get("folder", "")).strip())
        if not folder.is_absolute() or folder.drive.startswith("\\\\"):
            raise ValueError("Use an absolute local folder path.")
        limit = int(config.get("limit", 500))
        if not 1 <= limit <= 5000:
            raise ValueError("Choose between 1 and 5,000 URLs.")
        dest = folder / (datetime.now().strftime("site-%Y%m%d-%H%M%S-") + secrets.token_hex(3))
        dest.mkdir(parents=True)
        self.status = dict(running=True, state="Checking robots.txt", url=url, output=str(dest),
                           folder=str(folder), limit=limit, checked=0, saved=0, skipped=0, size=0,
                           started=datetime.now(timezone.utc).isoformat(), media=config.get("media") is True)
        self.task = asyncio.create_task(self.run(dest))

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.status.update(running=False, state="Stopped")

    async def run(self, dest):
        s = self.status
        try:
            address = await asyncio.wait_for(resolve(urlsplit(s["url"]).hostname), 15)
            async with httpx.AsyncClient(timeout=12, trust_env=False,
                                         headers={"User-Agent": AGENT + "/1.0", "Accept-Encoding": "identity"}) as client:
                await self.crawl(client, address, dest)
        except asyncio.CancelledError:
            s["state"] = "Stopped"
            raise
        except ValueError as exc:
            s["state"] = str(exc)
        except Exception as exc:
            s["state"] = f"Archive interrupted ({type(exc).__name__}). Check the homepage and output folder."
        finally:
            s["running"] = False
            try:
                (dest / "summary.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
            except OSError:
                s["state"] = "Could not write summary. Check available disk space."

    async def crawl(self, client, address, dest):
        s = self.status
        seed = s["url"]
        origin = urlsplit(seed)[:2]
        rules = RobotFileParser()
        code, _, body = await asyncio.wait_for(fetch(client, urljoin(seed, "/robots.txt"), address, MIB), 20)
        if code not in (200, 404, 410):
            raise ValueError(f"Cannot verify robots.txt (HTTP {code}). Check the site's final homepage address.")
        rules.parse(body.decode("utf-8-sig", "replace").splitlines())
        rate = rules.request_rate(AGENT)
        delay = max(DELAY, rules.crawl_delay(AGENT) or 0, rate.seconds / max(rate.requests, 1) if rate else 0)
        queue, assets, seen = deque([seed]), deque(), {seed}
        limited = False

        def enqueue(link, asset=False):
            nonlocal limited
            if not link or link in seen or urlsplit(link)[:2] != origin:
                return
            if len(seen) >= 2 * s["limit"] + 1000:
                limited = True
                return
            seen.add(link)
            (assets if asset else queue).append(link)

        s["state"] = "Archiving"
        with (dest / "manifest.jsonl").open("x", encoding="utf-8", buffering=1) as manifest:
            while (queue or assets) and s["checked"] < s["limit"]:
                url = (queue or assets).popleft()
                s["checked"] += 1
                record = {"url": url}
                try:
                    if not rules.can_fetch(AGENT, url):
                        raise ValueError("Excluded by robots.txt")
                    await asyncio.sleep(delay)
                    code, headers, data = await asyncio.wait_for(fetch(client, url, address, 8 * MIB), 30)
                    record["status"] = code
                    if code in (301, 302, 303, 307, 308):
                        target = clean(headers.get("location", ""), url)
                        if target:
                            record["redirect"] = target
                            enqueue(target)
                    if code != 200:
                        raise ValueError(f"HTTP {code}")
                    mime = headers.get("content-type", "").split(";")[0].lower().strip()
                    record["type"] = mime
                    directives = headers.get("x-robots-tag", "").lower()
                    if "noarchive" in directives or "noindex" in directives:
                        raise ValueError("Page opted out")
                    if mime in HTML:
                        meta, data = await asyncio.to_thread(parse_page, data, url, directives)
                        record.update(meta)
                        for link in meta["links"]:
                            enqueue(link)
                        if s["media"]:
                            for link in meta["images"]:
                                enqueue(link, True)
                        ext = ".txt"
                    elif mime in MEDIA and s["media"]:
                        ext = MEDIA[mime]
                    elif mime == "text/plain":
                        ext = ".txt"
                    else:
                        raise ValueError("Skipped file type")
                    name = f'{s["checked"]:05d}{ext}'
                    record.update(file=name, sha256=sha256(data).hexdigest(), bytes=len(data))
                    (dest / name).write_bytes(data)
                    s["size"] += len(data)
                    s["saved"] += 1
                except (ValueError, httpx.HTTPError, TimeoutError) as exc:
                    record["reason"] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                    s["skipped"] += 1
                row = json.dumps(record, ensure_ascii=False) + "\n"
                manifest.write(row)
                s["size"] += len(row.encode("utf-8"))
                if record.get("status") in (429, 503):
                    s["state"] = "Site requested a pause. Retry later."
                    return
                if s["size"] >= 500 * MIB:
                    s["state"] = "Stopped at the 500 MiB threshold"
                    return
        s["state"] = "URL limit reached" if queue or assets or limited else "Complete"
        if not s["saved"]:
            s["state"] = "Nothing saved. Check manifest.jsonl for skipped URLs and redirects."

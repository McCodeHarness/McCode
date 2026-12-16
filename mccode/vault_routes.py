"""Local vault profile fields and Chrome/Google bookmark export import."""
from html.parser import HTMLParser
from urllib.parse import urlsplit

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from . import vault


def desktop_only(request: Request):
    if request.headers.get("X-McCode-Source") == "phone" or request.headers.get("X-McCode") != "1":
        raise HTTPException(403, "Open the vault in McCode on this computer.")


router = APIRouter(prefix="/api/vault")


@router.post("/profiles")
async def profile_status(request: Request):
    desktop_only(request)
    return vault.profile_status()


@router.post("/profiles/{kind}")
async def update_profile(kind: str, request: Request):
    desktop_only(request)
    try:
        return vault.save_profile(kind, await request.json())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/profiles/{kind}/{key}")
async def reveal_field(kind: str, key: str, request: Request):
    desktop_only(request)
    try:
        return JSONResponse({"value": vault.profile_field(kind, key)}, headers={"Cache-Control": "no-store"})
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


class ChromeBookmarks(HTMLParser):
    """Parse Netscape bookmark HTML, keeping folders without running markup."""

    def __init__(self):
        super().__init__()
        self.entries = []
        self.stack = []
        self.folder = ""
        self.capturing = ""
        self.title = []
        self.href = ""
        self.skipped = 0

    def handle_starttag(self, tag, attrs):
        if tag == "dl":
            if len(self.stack) >= 64:
                raise ValueError("Bookmark folders are nested too deeply.")
            self.stack.append(self.folder)
            self.folder = ""
        elif tag in ("a", "h3"):
            self.capturing = tag
            self.title = []
            self.href = (dict(attrs).get("href") or "").strip()

    def handle_data(self, text):
        if self.capturing:
            self.title.append(text)

    def handle_endtag(self, tag):
        if tag == "dl" and self.stack:
            self.stack.pop()
        if tag != self.capturing:
            return
        self.capturing = ""
        title = "".join(self.title).strip()[:1024]
        if tag == "h3":
            self.folder = title
        elif tag == "a":
            try:
                vault.origin(self.href)
                parsed = urlsplit(self.href)
                if parsed.username is not None or len(self.href) > 16384 or "\\" in self.href:
                    raise ValueError
            except ValueError:
                self.skipped += 1
                return
            folders = [part for part in self.stack if part]
            self.entries.append(dict(url=self.href, title=title or self.href, folders=folders))


def import_bookmarks(content, account):
    parser = ChromeBookmarks()
    parser.feed(content.decode("utf-8-sig"))
    parser.close()
    if not parser.entries:
        raise ValueError("No web bookmarks found. Choose a Chrome or Google Takeout bookmarks HTML export.")
    return {**vault.save_bookmarks(account.strip() or "Google", parser.entries), "skipped": parser.skipped}


@router.post("/bookmarks/import")
def import_html(request: Request, file: UploadFile = File(...), account: str = Form("")):
    desktop_only(request)
    limit = 16 * 1024 * 1024
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "Choose a bookmark export up to 16 MiB.")
    try:
        return import_bookmarks(content, account)
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/bookmarks")
def bookmarks(request: Request):
    desktop_only(request)
    return JSONResponse(vault.bookmark_profiles(), headers={"Cache-Control": "no-store"})

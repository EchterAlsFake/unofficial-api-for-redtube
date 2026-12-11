"""Authenticated RedTube requests and account listing formats."""

import json
import re
from collections.abc import Mapping
from copy import copy
from http.cookiejar import CookieJar
from urllib.parse import urljoin, urlsplit

from base_api import BaseCore, LoginFailed, PageInfo
from base_api.modules.urls import FetchedText
from curl_cffi.requests import Cookies
from selectolax.lexbor import LexborHTMLParser

from .consts import extract_video_cards, extractor_playlist_json


ORIGIN = "https://www.redtube.com"
SessionCookies = CookieJar | Mapping[str, str]
_SITE = re.compile(r"(?:(?:www|[a-z]{2})\.)?redtube\.com")


def site_url(base, path):
    if not isinstance(path, str) or not path:
        raise ValueError("RedTube omitted an account URL")
    url = urljoin(base, path)
    parts = urlsplit(url)
    if parts.scheme != "https" or not _SITE.fullmatch(parts.netloc):
        raise ValueError("Unexpected RedTube account URL")
    return url


class AccountReader:
    def __init__(self, core: BaseCore, cookies: SessionCookies):
        self._core = core
        self._cookies = Cookies()
        if isinstance(cookies, CookieJar):
            for cookie in cookies:
                if _SITE.fullmatch(cookie.domain.lstrip(".").lower()) and not cookie.is_expired():
                    scoped = copy(cookie)
                    scoped.secure = True
                    self._cookies.jar.set_cookie(scoped)
        elif isinstance(cookies, Mapping):
            for name, value in cookies.items():
                self._cookies.set(name, value, domain=".redtube.com", secure=True)
        if not self._cookies:
            raise LoginFailed("Supply cookies from a signed-in RedTube account.")

    def copy_cookies(self):
        jar = CookieJar()
        for cookie in self._cookies.jar:
            jar.set_cookie(copy(cookie))
        return jar

    def clear(self):
        self._cookies.clear()

    def __getattr__(self, name):
        return getattr(self._core, name)

    async def fetch_text(self, url, *, method="GET"):
        if not _SITE.fullmatch(urlsplit(url).netloc):
            # External media hosts use the public transport.
            return await self._core.fetch_text(url, method=method)
        self._core.initialize_session()
        for _ in range(6):
            site_url(ORIGIN, url)
            if not self._cookies:
                raise LoginFailed("The RedTube account session has been cleared.")
            await self._core.enforce_delay()
            response = await self._core.session.request(
                method, url, cookies=self._cookies, discard_cookies=True, allow_redirects=False,
            )
            if response.status_code in {301, 302, 303, 307, 308}:
                url = site_url(url, response.headers["Location"])
                continue
            if response.status_code == 401:
                raise LoginFailed("RedTube rejected the account session.")
            response.raise_for_status()
            return FetchedText(response.text, url=response.url)
        raise ValueError("Too many RedTube account redirects")


def signed_in(content):
    parser = LexborHTMLParser(content)
    if parser.css_first("a.tm_sign_out") is None:
        raise LoginFailed("RedTube did not recognize the session. Refresh the login cookies.")
    return parser


def profile_url(content):
    link = signed_in(content).css_first("a.tm_logged_user_name[href]")
    if link is None:
        raise ValueError("RedTube omitted the signed-in profile link")
    return site_url(content.url, link.attributes["href"])


def dashboard_endpoints(content):
    signed_in(content)
    block = re.search(r'\bfetchUrls\s*:\s*\{([^}]+)\}', content)
    if not block:
        raise ValueError("RedTube omitted its dashboard endpoints")
    return {tab: site_url(content.url, json.loads(path))
            for tab, path in re.findall(r'\b(videos|playlists|pornstars|channels)\s*:\s*("[^"]+")', block[1])}


def recent_rows(content):
    container = signed_in(content).css_first("#watch_history_wrap")
    if container is None:
        raise ValueError("RedTube did not return the recent videos page")
    cards = container.css("ul#previously_watched_list li[data-video-id]")
    return extract_video_cards(cards, content.url)


def dashboard(content):
    block = json.loads(content)["data"]
    if block["success"] is not True:
        raise ValueError("RedTube could not load the requested account list")
    return block


def dashboard_page(content, page, rows):
    return PageInfo(total_pages=int(dashboard(content)["pagination"]["totalPages"]))


def dashboard_rows(content, *, tab):
    for row in dashboard(content)["data"]:
        url = site_url(content.url, row["url"])
        if tab == "videos":
            yield {"url": url, "video_id": str(row["id"]), "title": row["title"],
                   "thumbnail": row.get("imageThumbnail"), "duration": row.get("duration"),
                   "views": str(row["views"]) if row.get("views") is not None else None,
                   "rating_percent": f"{row['rating']}%" if row.get("rating") is not None else None}
        elif tab == "playlists":
            yield from extractor_playlist_json([row], base_url=content.url)
        else:
            yield {"url": url, "name": row.get("name") or row["channelName"],
                   "avatar_url": row.get("image") or row.get("channelLogoPc")}

"""Live comparisons with the signed-in RedTube website. Set REDTUBE_TEST_BRAVE=1 to run."""

import json
import os
import re
from urllib.parse import urljoin, urlsplit

import pytest
from base_api import LoginFailed
from selectolax.lexbor import LexborHTMLParser

from redtube_api import Amateur, Channel, Client, Playlist, Pornstar, Video


@pytest.fixture
def cookies():
    if os.environ.get("REDTUBE_TEST_BRAVE") != "1":
        pytest.skip("Set REDTUBE_TEST_BRAVE=1 to use the signed-in Brave profile.")
    import browser_cookie3
    return browser_cookie3.brave(domain_name="redtube.com")


@pytest.mark.asyncio
@pytest.mark.parametrize(("path", "method"), [("history", "get_history"), ("liked_videos", "get_liked_videos")])
async def test_recent(cookies, path, method):
    async with Client() as client:
        account = client.get_account(cookies)
        await account.verify_session()
        response = await client.core.session.get(
            "https://www.redtube.com/recently_viewed/" + path, cookies=account.copy_session_cookies(),
            discard_cookies=True,
        )
        tree = LexborHTMLParser(response.content)
        assert tree.css_first("a.tm_sign_out") is not None
        listing = tree.css_first("#watch_history_wrap")
        cards = listing.css("#previously_watched_list li[data-video-id]")
        videos = [result.unwrap() async for result in getattr(account, method)()]
        assert all(isinstance(video, Video) for video in videos)
        assert [video.video_id for video in videos] == [n.attributes["data-video-id"] for n in cards]


@pytest.mark.asyncio
@pytest.mark.parametrize(("tab", "selection", "method", "model"), [
    ("videos", "favorited", "get_favorites", Video),
    ("playlists", "my", "get_playlists", Playlist),
    ("pornstars", "recent", "get_subscriptions", (Pornstar, Amateur)),
    ("channels", "recent", "get_subscriptions", Channel),
])
async def test_dashboard(cookies, tab, selection, method, model):
    async with Client() as client:
        session = client.core.session
        previous = dict(session.cookies)
        account = client.get_account(cookies)
        options = dict(cookies=account.copy_session_cookies(), discard_cookies=True)
        home = await session.get("https://www.redtube.com/", **options)
        node = LexborHTMLParser(home.content).css_first("a.tm_logged_user_name")
        assert node is not None, "A signed-in RedTube session is required."
        profile = await session.get(urljoin(home.url, node.attributes["href"]), **options)
        path = json.loads(re.search(r'\b' + tab + r':\s*("[^"]+-data")', profile.text)[1])
        response = await session.get(urljoin(profile.url, path), params={"f": selection, "page": 1}, **options)
        block = response.json()["data"]
        assert block["success"] is True
        listing = getattr(account, method)
        filters = {"kind": tab} if method == "get_subscriptions" else {}
        actual = [result.unwrap() async for result in listing(**filters)]
        assert all(isinstance(item, model) for item in actual)
        assert [urlsplit(item.url).path for item in actual] == [urlsplit(row["url"]).path for row in block["data"]]
        for item, row in zip(actual, block["data"]):
            if tab == "pornstars":
                assert isinstance(item, Amateur if "/amateur/" in row["url"] else Pornstar)
            if tab == "playlists":
                assert item.title == row["title"]
        beyond = max(2, block["pagination"]["totalPages"] + 1)
        assert not [r.unwrap() async for r in listing(start_page=beyond, **filters)]
        assert dict(session.cookies) == previous


@pytest.mark.asyncio
async def test_cookie_header_and_clear(cookies):
    values = {c.name: c.value for c in cookies if c.domain.lstrip(".") == "redtube.com"}
    async with Client() as client:
        account = client.get_account(values)
        await account.verify_session()
        account.clear_session()
        assert not list(account.copy_session_cookies())
        with pytest.raises(LoginFailed):
            await account.verify_session()


@pytest.mark.asyncio
async def test_signed_out():
    async with Client() as client:
        account = client.get_account({"platform": "pc"})
        with pytest.raises(LoginFailed):
            await account.verify_session()


@pytest.mark.asyncio
async def test_nested_video_lists(cookies):
    from base_api import make_iterator_config

    config = make_iterator_config(load_specific_sources=())
    async with Client() as client:
        account = client.get_account(cookies)
        for listing in (account.get_playlists, account.get_subscriptions):
            async for result in listing():
                container = result.unwrap()
                async with container.get_videos(iterator_config=config) as videos:
                    async for entry in videos:
                        assert isinstance(entry.unwrap(), Video)

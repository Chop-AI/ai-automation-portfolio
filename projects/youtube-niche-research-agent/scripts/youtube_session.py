import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image
from playwright.sync_api import sync_playwright

from yt_parse import (
    extract_json_object,
    looks_like_views,
    parse_age_days,
    parse_count,
    parse_duration,
    parse_video_count,
    text_of,
    walk,
)

CONSENT_BUTTONS = [
    "Alle akzeptieren",
    "Accept all",
    "Zaakceptuj wszystko",
    "Tout accepter",
    "Aceptar todo",
    "Принять все",
]

DEAD_MARKERS = (
    "connection closed while reading from the driver",
    "target closed",
    "target crashed",
    "page crashed",
    "target page, context or browser has been closed",
    "browser has been closed",
    "spawn eperm",
    "has been closed",
    "crashed",
)

# Полный Chromium на этой машине стабильнее chrome-headless-shell.
LAUNCH_OPTIONS = (
    {"headless": True, "channel": "chromium"},
    {"headless": True, "channel": "chromium"},
    {"headless": True},
    {"headless": True, "channel": "chromium"},
    {"headless": True},
    {"headless": True, "channel": "chromium"},
)


class Cancelled(Exception):
    pass


def browser_died(exc):
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(marker in text for marker in DEAD_MARKERS)


def resilient(method):
    def wrapper(self, *args, **kwargs):
        last = None
        for attempt in range(3):
            try:
                return method(self, *args, **kwargs)
            except Cancelled:
                raise
            except Exception as exc:
                last = exc
                if not browser_died(exc) or attempt == 2:
                    raise
                if "page crashed" in str(exc).lower() and self.context is not None:
                    try:
                        if self.page is not None:
                            self.page.close()
                    except Exception:
                        pass
                    try:
                        self.page = self.context.new_page()
                        time.sleep(0.8)
                        continue
                    except Exception:
                        pass
                self.close()
                time.sleep(1.2)
                self.start()
                self.training_lost = True
        raise last

    wrapper.__name__ = method.__name__
    wrapper.__doc__ = method.__doc__
    return wrapper


class YouTubeSession:
    def __init__(self, market, cancel_event, cache_dir):
        self.market = market
        self.cancel_event = cancel_event
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None
        self.training_lost = False
        self.trained_videos = []
        self._consent_done = False
        self._http_lock = threading.Lock()
        self._http = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=20)
        self._http.mount("https://", adapter)
        self._http.mount("http://", adapter)
        self._http.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": f"{self.market['hl']}-{self.market['gl']},{self.market['hl']};q=0.9",
        })
        self._cookies_synced = False
        self._cached_similar = {}

    def check(self):
        if self.cancel_event.is_set():
            raise Cancelled()

    def start(self):
        last = None
        for attempt, options in enumerate(LAUNCH_OPTIONS, start=1):
            self.check()
            self.close()
            try:
                self._pw = sync_playwright().start()
                self.browser = self._pw.chromium.launch(**options)
                self.context = self.browser.new_context(
                    locale=f"{self.market['hl']}-{self.market['gl']}",
                    viewport={"width": 1400, "height": 900},
                )
                self.page = self.context.new_page()
                self.open(f"https://www.youtube.com/?hl={self.market['hl']}&gl={self.market['gl']}")
                self.sync_http_cookies()
                return
            except Cancelled:
                self.close()
                raise
            except Exception as exc:
                last = exc
                self.close()
                if attempt < len(LAUNCH_OPTIONS):
                    time.sleep(min(1.2 * attempt, 4))
        raise RuntimeError(
            "Не удалось открыть браузер для YouTube. Подождите несколько секунд и нажмите «Старт» ещё раз."
        ) from last

    def close(self):
        for closer in (self.context, self.browser):
            try:
                if closer:
                    closer.close()
            except Exception:
                pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self.context = None
        self.browser = None
        self._pw = None
        self.page = None
        self._consent_done = False
        self._cookies_synced = False

    def sync_http_cookies(self):
        if self.context is None:
            return
        try:
            cookies = self.context.cookies(["https://www.youtube.com"])
        except Exception:
            return
        with self._http_lock:
            for item in cookies or []:
                name = item.get("name")
                value = item.get("value")
                if name and value is not None:
                    self._http.cookies.set(
                        name,
                        value,
                        domain=item.get("domain") or ".youtube.com",
                        path=item.get("path") or "/",
                    )
            self._cookies_synced = True

    def _http_get_text(self, url, timeout=15):
        self.check()
        try:
            response = self._http.get(url, timeout=timeout)
            if response.status_code != 200 or "consent." in (response.url or ""):
                return ""
            return response.text or ""
        except Cancelled:
            raise
        except Exception:
            return ""

    def _fetch_html(self, url):
        if self._cookies_synced:
            text = self._http_get_text(url, timeout=15)
            if text:
                return text
        if self.page is None or not hasattr(self.page, "request"):
            return ""
        self.check()
        try:
            hl = self.market["hl"]
            gl = self.market["gl"]
            response = self.page.request.get(
                url,
                headers={"Accept-Language": f"{hl}-{gl},{hl};q=0.9"},
                timeout=18000,
            )
            if not response.ok or "consent." in (response.url or ""):
                return ""
            return response.text() or ""
        except Cancelled:
            raise
        except Exception:
            return ""

    def open(self, url):
        self.check()
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:
            if "ERR_ABORTED" not in str(exc) and "frame was detached" not in str(exc):
                raise
            self.page.wait_for_timeout(1200)
        if not self._consent_done or "consent." in self.page.url:
            self.page.wait_for_timeout(1000)
            self.accept_consent()
            self.dismiss_consent_bump()
            if "consent." in self.page.url:
                self.page.wait_for_timeout(1200)
                self.accept_consent()
            if url.split("?")[0] not in self.page.url and "youtube.com" in url:
                try:
                    self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
                except Exception as exc:
                    if "ERR_ABORTED" not in str(exc) and "frame was detached" not in str(exc):
                        raise
                    self.page.wait_for_timeout(1200)
                self.accept_consent()
                self.dismiss_consent_bump()
            if "consent." not in self.page.url:
                self._consent_done = True
            self.page.wait_for_timeout(450)
        else:
            self.page.wait_for_timeout(200)
            self.dismiss_consent_bump()
        self.check()

    def dismiss_consent_bump(self):
        lightbox = self.page.locator("ytd-consent-bump-v2-lightbox")
        try:
            if lightbox.count() == 0:
                return
        except Exception:
            return
        clicked = self.page.evaluate("""() => {
            const box = document.querySelector('ytd-consent-bump-v2-lightbox');
            if (!box) return false;
            const buttons = [...box.querySelectorAll('button')];
            const hit = buttons.find(el => /Alle akzeptieren|Accept all|Zaakceptuj wszystko|Tout accepter|Aceptar todo|Принять все/i.test(el.innerText || ''));
            if (!hit) return false;
            hit.click();
            return true;
        }""")
        if clicked:
            self.page.wait_for_timeout(900)
            return
        try:
            self.page.keyboard.press("Escape")
            self.page.wait_for_timeout(400)
        except Exception:
            pass

    def accept_consent(self):
        if "consent." not in self.page.url:
            return
        for name in CONSENT_BUTTONS:
            button = self.page.get_by_role("button", name=name)
            if button.count():
                button.first.click()
                self.page.wait_for_timeout(1800)
                return

    def initial_data(self):
        raw = self._page_json("ytInitialData")
        return json.loads(raw) if raw else None

    def player_response(self):
        raw = self._page_json("ytInitialPlayerResponse")
        return json.loads(raw) if raw else None

    def _page_json(self, marker):
        last = None
        for _ in range(4):
            self.check()
            try:
                html = self.page.content()
                return extract_json_object(html, marker)
            except Exception as exc:
                last = exc
                if browser_died(exc):
                    raise
                if "navigating" not in str(exc) and "changing the content" not in str(exc):
                    raise
                self.page.wait_for_timeout(500)
        raise RuntimeError("YouTube меняет страницу; данные не удалось прочитать") from last

    @resilient
    def search(self, query, limit, accept=None, scroll_passes=8):
        from urllib.parse import quote_plus

        videos = []
        by_id = {}
        passed_ids = set()
        # Сначала ролики за месяц, затем за год. Листаем, пока не наберём подходящие ролики.
        for sp in ("EgIIBA%3D%3D", "EgIIBQ%3D%3D"):
            self.check()
            url = (
                "https://www.youtube.com/results?search_query="
                + quote_plus(query)
                + f"&hl={self.market['hl']}&gl={self.market['gl']}&sp={sp}"
            )
            self.open(url)
            try:
                self.page.wait_for_selector(
                    "ytd-search ytd-video-renderer, ytd-search yt-lockup-view-model",
                    timeout=6000,
                )
            except Exception:
                pass
            initial_cards = self._initial_search_cards()
            stagnant = 0
            for scroll_index in range(max(1, scroll_passes)):
                self.check()
                before = len(by_id)
                batch = (initial_cards if scroll_index == 0 else []) + self._dom_video_cards()
                for parsed in batch:
                    if not parsed or not parsed.get("video_id"):
                        continue
                    video_id = parsed["video_id"]
                    if video_id not in by_id:
                        by_id[video_id] = dict(parsed)
                        videos.append(by_id[video_id])
                    else:
                        merged = by_id[video_id]
                        for key, value in parsed.items():
                            if merged.get(key) in (None, "") and value not in (None, ""):
                                merged[key] = value
                        if merged.get("published") and merged.get("age_days") is None:
                            merged["age_days"] = parse_age_days(merged["published"])
                    card = by_id[video_id]
                    if video_id not in passed_ids and (accept is None or accept(card)):
                        passed_ids.add(video_id)
                    if len(passed_ids) >= limit:
                        return videos
                if len(by_id) == before:
                    stagnant += 1
                    if stagnant >= 2:
                        break
                else:
                    stagnant = 0
                self.page.mouse.wheel(0, 3400)
                self.page.wait_for_timeout(550)
        return videos

    def _initial_search_cards(self):
        data = self.initial_data() or {}
        found = {}
        cards = []
        # Берём только прямые карточки результатов поиска из itemSectionRenderer,
        # игнорируя рекомендательные полки YouTube («Для вас», «Также смотрят» — shelfRenderer).
        sections = []
        walk(data, "itemSectionRenderer", sections)
        for section in sections:
            for entry in (section.get("contents") or []):
                if not isinstance(entry, dict):
                    continue
                if "videoRenderer" in entry:
                    parsed = self._from_video_renderer(entry["videoRenderer"])
                    if parsed:
                        cards.append(parsed)
                elif "lockupViewModel" in entry:
                    parsed = self._from_lockup(entry["lockupViewModel"])
                    if parsed:
                        cards.append(parsed)
        if not cards:
            renderers = []
            walk(data, "videoRenderer", renderers)
            for item in renderers:
                parsed = self._from_video_renderer(item)
                if parsed:
                    cards.append(parsed)
            locks = []
            walk(data, "lockupViewModel", locks)
            for lock in locks:
                parsed = self._from_lockup(lock)
                if parsed:
                    cards.append(parsed)
        for parsed in cards:
            video_id = parsed["video_id"]
            if video_id not in found:
                found[video_id] = parsed
                continue
            merged = dict(found[video_id])
            for key, value in parsed.items():
                if merged.get(key) in (None, "") and value not in (None, ""):
                    merged[key] = value
            if merged.get("published") and merged.get("age_days") is None:
                merged["age_days"] = parse_age_days(merged["published"])
            found[video_id] = merged
        return list(found.values())

    def _search_cards(self):
        # Объединяет ytInitialData и живой DOM текущей страницы поиска.
        found = {}
        for parsed in self._initial_search_cards() + self._dom_video_cards():
            if not parsed:
                continue
            video_id = parsed["video_id"]
            if video_id not in found:
                found[video_id] = parsed
                continue
            merged = dict(found[video_id])
            for key, value in parsed.items():
                if merged.get(key) in (None, "") and value not in (None, ""):
                    merged[key] = value
            if merged.get("published") and merged.get("age_days") is None:
                merged["age_days"] = parse_age_days(merged["published"])
            found[video_id] = merged
        return list(found.values())

    def _dom_video_cards(self):
        if self.page is None:
            return []
        try:
            rows = self.page.evaluate(
                """() => {
                    const scope = document.querySelector('ytd-search:not([hidden])') || document;
                    const nodes = [...scope.querySelectorAll('ytd-video-renderer, yt-lockup-view-model')].filter(
                        el => !el.closest('[hidden], ytd-shelf-renderer, ytd-reel-shelf-renderer, ytd-horizontal-card-list-renderer, ytd-secondary-search-container-renderer')
                    );
                    return nodes.map(el => {
                        const titleEl = el.querySelector('a#video-title, a#video-title-link, a.yt-lockup-metadata-view-model__title, h3 a[href*="/watch?v="]');
                        const linkEl = titleEl || el.querySelector('a[href*="/watch?v="]');
                        const headingEl = el.querySelector('h3, .yt-lockup-metadata-view-model__title, #video-title');
                        const channel = el.querySelector('ytd-channel-name a, #channel-name a, a[href^="/@"], a[href^="/channel/"]');
                        const spans = [...el.querySelectorAll('#metadata-line span, .yt-content-metadata-view-model__metadata-text, span.inline-metadata-item')].map(node => (node.textContent || '').trim()).filter(Boolean);
                        const badge = el.querySelector('ytd-thumbnail-overlay-time-status-renderer span, .badge-shape-wiz__text, .yt-badge-shape__text, badge-shape .yt-badge-shape__text');
                        return {
                            href: linkEl ? linkEl.href : '',
                            title: titleEl ? (titleEl.getAttribute('title') || titleEl.textContent || '').trim() : (headingEl ? (headingEl.textContent || '').trim() : ''),
                            aria: titleEl ? (titleEl.getAttribute('aria-label') || '') : '',
                            channel_href: channel ? channel.href : '',
                            channel: channel ? (channel.textContent || '').trim() : '',
                            spans,
                            duration: badge ? (badge.textContent || '').trim() : ''
                        };
                    });
                }"""
            )
        except Exception:
            return []
        return self._parse_dom_rows(rows)

    def _parse_dom_rows(self, rows):
        found = []
        seen = set()
        for row in rows or []:
            href = row.get("href") or ""
            if "/shorts/" in href:
                continue
            match = re.search(r"[?&]v=([A-Za-z0-9_-]{11})", href)
            if not match:
                continue
            video_id = match.group(1)
            if video_id in seen:
                continue
            seen.add(video_id)
            spans = row.get("spans") or []
            aria = row.get("aria") or ""
            published = next((span for span in spans if parse_age_days(span) is not None), "")
            if not published and parse_age_days(aria) is not None:
                published = aria
            views = None
            for span in spans:
                if looks_like_views(span):
                    views = parse_count(span)
                    break
            channel_url = row.get("channel_href") or ""
            if channel_url.startswith("/"):
                channel_url = "https://www.youtube.com" + channel_url
            found.append({
                "video_id": video_id,
                "title": row.get("title") or "",
                "channel": row.get("channel") or "",
                "channel_url": channel_url.split("?")[0],
                "views": views,
                "published": published,
                "age_days": parse_age_days(published),
                "duration_sec": parse_duration(row.get("duration") or ""),
                "url": f"https://www.youtube.com/watch?v={video_id}",
            })
        return found

    def _initial_channel_videos(self, data):
        videos = []
        seen = set()
        rich_items = []
        walk(data or {}, "richItemRenderer", rich_items)
        sources = rich_items if rich_items else [data or {}]
        for node in sources:
            locks = []
            walk(node, "lockupViewModel", locks)
            for lock in locks:
                parsed = self._from_lockup(lock)
                if parsed and parsed["video_id"] not in seen:
                    seen.add(parsed["video_id"])
                    videos.append(parsed)
            for key in ("videoRenderer", "gridVideoRenderer"):
                renderers = []
                walk(node, key, renderers)
                for item in renderers:
                    parsed = self._from_video_renderer(item)
                    if parsed and parsed["video_id"] not in seen:
                        seen.add(parsed["video_id"])
                        videos.append(parsed)
        return videos

    def _dom_channel_videos(self):
        if self.page is None:
            return []
        try:
            rows = self.page.evaluate(
                """() => {
                    const browse = document.querySelector('ytd-browse[page-subtype="channels"]:not([hidden]), ytd-browse[role="main"]:not([hidden])') || document;
                    const grid = browse.querySelector('ytd-rich-grid-renderer, ytd-grid-renderer') || browse;
                    const nodes = [...grid.querySelectorAll('ytd-rich-item-renderer, ytd-grid-video-renderer')].filter(el => !el.closest('[hidden]'));
                    return nodes.map(el => {
                        const titleEl = el.querySelector('a#video-title-link, a#video-title, a.yt-lockup-metadata-view-model__title, h3 a[href*="/watch?v="]');
                        const linkEl = titleEl || el.querySelector('a[href*="/watch?v="]');
                        const headingEl = el.querySelector('h3, .yt-lockup-metadata-view-model__title, #video-title');
                        const spans = [...el.querySelectorAll('#metadata-line span, .yt-content-metadata-view-model__metadata-text, span.inline-metadata-item')].map(node => (node.textContent || '').trim()).filter(Boolean);
                        const badge = el.querySelector('ytd-thumbnail-overlay-time-status-renderer span, .badge-shape-wiz__text, .yt-badge-shape__text, badge-shape .yt-badge-shape__text');
                        return {
                            href: linkEl ? linkEl.href : '',
                            title: titleEl ? (titleEl.getAttribute('title') || titleEl.textContent || '').trim() : (headingEl ? (headingEl.textContent || '').trim() : ''),
                            aria: titleEl ? (titleEl.getAttribute('aria-label') || '') : '',
                            channel_href: '',
                            channel: '',
                            spans,
                            duration: badge ? (badge.textContent || '').trim() : ''
                        };
                    });
                }"""
            )
        except Exception:
            return []
        return self._parse_dom_rows(rows)

    def _parse_channel_snapshot_html(self, base, fast_html, scan_limit=20, include_joined=False):
        if not fast_html:
            return None
        raw_initial = extract_json_object(fast_html, "ytInitialData")
        if not raw_initial:
            return None
        try:
            fast_data = json.loads(raw_initial)
        except Exception:
            return None
        if not isinstance(fast_data, dict):
            return None
        fast_header = self._channel_header(fast_data, allow_dom=False)
        fast_cid = self._channel_id_from_page(fast_html)
        fast_vids = self._initial_channel_videos(fast_data)
        fast_subs = fast_header.get("subscribers")
        fast_vcount = fast_header.get("video_count")
        fast_hidden = (
            fast_subs is None
            and bool(fast_header.get("header_parsed"))
            and not fast_header.get("has_subscriber_field")
        )
        qualifying_fast = sum(
            1 for v in fast_vids
            if v.get("duration_sec") is not None and 480 <= v["duration_sec"] <= 3600
        )
        has_grid = "richGridRenderer" in fast_html or "gridRenderer" in fast_html or "tabRenderer" in fast_html
        enough_vids = (
            len(fast_vids) >= min(scan_limit, 15)
            or qualifying_fast >= 5
            or (fast_vcount is not None and len(fast_vids) >= fast_vcount)
            or (fast_subs is not None and fast_subs < 10000)
            or (len(fast_vids) == 0 and has_grid)
        )
        if not (fast_cid and (fast_subs is not None or fast_hidden) and enough_vids):
            return None
        title_match = re.search(r"<title>(.*?)</title>", fast_html, re.S | re.I)
        raw_title = title_match.group(1) if title_match else ""
        import html as html_lib
        fast_title = html_lib.unescape(raw_title).replace(" - YouTube", "").strip()
        joined = self.channel_joined(base) if include_joined else ""
        return {
            "title": fast_title or base,
            "url": f"https://www.youtube.com/channel/{fast_cid}",
            "channel_id": fast_cid,
            "subscribers": fast_subs,
            "subscribers_hidden": fast_hidden,
            "video_count": fast_vcount,
            "verified": bool(fast_header.get("verified")),
            "joined": joined,
            "videos": fast_vids[:scan_limit],
        }

    def channel_snapshot_fast(self, channel_url, scan_limit=20):
        """Потокобезопасный быстрый снимок канала только через HTTP (без Playwright)."""
        base = channel_url.split("?")[0].rstrip("/")
        if not base.startswith("http"):
            base = "https://www.youtube.com" + base
        videos_url = base + f"/videos?hl={self.market['hl']}&gl={self.market['gl']}"
        fast_html = self._http_get_text(videos_url, timeout=14)
        return self._parse_channel_snapshot_html(base, fast_html, scan_limit=scan_limit, include_joined=False)

    @resilient
    def channel_snapshot(self, channel_url, scan_limit=20, scroll_passes=6, include_joined=False):
        base = channel_url.split("?")[0].rstrip("/")
        if not base.startswith("http"):
            base = "https://www.youtube.com" + base
        videos_url = base + f"/videos?hl={self.market['hl']}&gl={self.market['gl']}"

        # Быстрый путь: читаем HTML /videos через cookies текущей сессии без рендера вкладки
        # (не засоряет историю браузера и работает в ~10 раз быстрее).
        fast_html = self._fetch_html(videos_url)
        fast_snap = self._parse_channel_snapshot_html(base, fast_html, scan_limit=scan_limit, include_joined=include_joined)
        if fast_snap is not None:
            return fast_snap

        self.open(videos_url)
        try:
            self.page.wait_for_selector(
                "ytd-rich-item-renderer, ytd-grid-video-renderer, yt-lockup-view-model",
                timeout=5000,
            )
        except Exception:
            pass
        html = self.page.content()
        title = self.page.title().replace(" - YouTube", "").strip()
        data = self.initial_data() or {}
        header = self._channel_header(data)
        subscribers = header.get("subscribers")
        video_count = header.get("video_count")
        verified = bool(header.get("verified"))
        channel_id = self._channel_id_from_page(html)
        videos = []
        by_id = {}

        def ingest(items):
            added = 0
            for parsed in items:
                if not parsed or not parsed.get("video_id"):
                    continue
                video_id = parsed["video_id"]
                if video_id not in by_id:
                    if len(videos) >= scan_limit:
                        break
                    by_id[video_id] = dict(parsed)
                    videos.append(by_id[video_id])
                    added += 1
                else:
                    merged = by_id[video_id]
                    for key, value in parsed.items():
                        if merged.get(key) in (None, "") and value not in (None, ""):
                            merged[key] = value
                    if merged.get("published") and merged.get("age_days") is None:
                        merged["age_days"] = parse_age_days(merged["published"])
            return added

        ingest(self._initial_channel_videos(data))
        stagnant = 0
        for _ in range(max(1, scroll_passes)):
            self.check()
            added = ingest(self._dom_channel_videos())
            if len(videos) >= scan_limit:
                break
            if added == 0:
                stagnant += 1
                if stagnant >= 2:
                    break
            else:
                stagnant = 0
            self.page.mouse.wheel(0, 3200)
            self.page.wait_for_timeout(550)

        joined = self.channel_joined(base) if include_joined else ""
        canonical = f"https://www.youtube.com/channel/{channel_id}" if channel_id else base
        subscribers_hidden = (
            subscribers is None
            and bool(header.get("header_parsed"))
            and not header.get("has_subscriber_field")
        )
        return {
            "title": title,
            "url": canonical,
            "channel_id": channel_id or "",
            "subscribers": subscribers,
            "subscribers_hidden": subscribers_hidden,
            "video_count": video_count,
            "verified": verified,
            "joined": joined,
            "videos": videos[:scan_limit],
        }

    def _channel_header(self, data=None, allow_dom=True):
        sub_pattern = re.compile(r"Abonn|subskry|abonn|abonné|suscrip|subscriber|подписч", re.I)
        verified_pattern = re.compile(r"verified|bestätigt|zweryfik|vérifi|verificad|подтвержд", re.I)
        structured_labels = []
        structured_verified = False

        headers = []
        walk(data or {}, "pageHeaderViewModel", headers)

        def collect_metadata_labels(node):
            if isinstance(node, list):
                for child in node:
                    collect_metadata_labels(child)
            elif isinstance(node, dict):
                parts = node.get("metadataParts")
                if parts is None:
                    parts = node.get("content") if node.get("type") == "metadataRow" else []
                if isinstance(parts, dict):
                    parts = [parts]
                for part in parts or []:
                    if isinstance(part, list):
                        collect_metadata_labels(part)
                        continue
                    if not isinstance(part, dict):
                        continue
                    for candidate in (
                        part.get("accessibilityLabel"),
                        text_of(part.get("text")),
                        part.get("text") if isinstance(part.get("text"), str) else "",
                    ):
                        if candidate and candidate not in structured_labels:
                            structured_labels.append(candidate)

        for header in headers[:1]:
            rows = []
            walk((header.get("metadata") or {}), "metadataRows", rows)
            collect_metadata_labels(rows)
            header_text = json.dumps(header.get("title") or {}, ensure_ascii=False)
            if "CHECK_CIRCLE_FILLED" in header_text or verified_pattern.search(header_text):
                structured_verified = True

        legacy_headers = []
        walk(data or {}, "c4TabbedHeaderRenderer", legacy_headers)
        for legacy in legacy_headers[:1]:
            for key in ("subscriberCountText", "videosCountText"):
                val = text_of(legacy.get(key))
                if val and val not in structured_labels:
                    structured_labels.append(val)
            badges_json = json.dumps(legacy.get("badges") or [], ensure_ascii=False)
            if "BADGE_STYLE_TYPE_VERIFIED" in badges_json or verified_pattern.search(badges_json):
                structured_verified = True

        dom_labels = []
        dom_verified = False
        dom_header_present = False
        if allow_dom and self.page is not None:
            try:
                header_data = self.page.evaluate(
                    """() => {
                        const root = document.querySelector('ytd-browse[page-subtype="channels"]:not([hidden]) yt-page-header-renderer, ytd-browse[page-subtype="channels"]:not([hidden]) #page-header, yt-page-header-renderer, #page-header, ytd-c4-tabbed-header-renderer');
                        if (!root) return {present: false, labels: [], verified: false};
                        const ariaLabels = [...root.querySelectorAll('[aria-label]')].map(el => (el.getAttribute('aria-label') || '').trim()).filter(Boolean);
                        const metaTexts = [...root.querySelectorAll('yt-content-metadata-view-model span, #subscriber-count, #videos-count, .yt-content-metadata-view-model__metadata-text')].map(el => (el.textContent || '').trim()).filter(Boolean);
                        const text = (root.innerText || '') + ' ' + ariaLabels.join(' ');
                        return {
                            present: true,
                            labels: [...metaTexts, ...ariaLabels],
                            verified: /verified|bestätigt|zweryfik|vérifi|verificad|подтвержд/i.test(text)
                        };
                    }"""
                ) or {}
                dom_header_present = bool(header_data.get("present"))
                dom_labels = header_data.get("labels") or []
                dom_verified = bool(header_data.get("verified"))
            except Exception:
                dom_labels = []

        # Объединяем структурированные данные и DOM с приоритетом структурированных,
        # чтобы посторонние aria-label в DOM не перекрывали реальные метаданные канала.
        combined_labels = []
        for label in structured_labels + dom_labels:
            if label and label not in combined_labels:
                combined_labels.append(label)

        html_fallback_labels = []
        if allow_dom and not combined_labels and self.page is not None:
            try:
                html = self.page.content()
                html_fallback_labels = re.findall(r'"accessibilityLabel":"([^"]+)"', html)
            except Exception:
                html_fallback_labels = []

        all_labels = combined_labels or html_fallback_labels
        subscribers = None
        video_count = None
        has_subscriber_field = False
        for label in all_labels:
            if sub_pattern.search(label):
                has_subscriber_field = True
                parsed = parse_count(label)
                if parsed is not None:
                    subscribers = parsed
                    video_count = parse_video_count(label) or video_count
                    break
        if video_count is None:
            for label in all_labels:
                video_count = parse_video_count(label)
                if video_count is not None:
                    break
        header_parsed = bool(structured_labels) or (
            dom_header_present and (video_count is not None or any(label.startswith("@") for label in dom_labels))
        )
        return {
            "subscribers": subscribers,
            "video_count": video_count,
            "verified": structured_verified or dom_verified,
            "header_parsed": header_parsed,
            "has_subscriber_field": has_subscriber_field,
        }

    def _channel_id_from_page(self, html):
        match = re.search(r'"channelId":"(UC[\w-]{22})"', html) or re.search(r'"externalId":"(UC[\w-]{22})"', html)
        return match.group(1) if match else ""

    def channel_joined_fast(self, channel_url):
        """Потокобезопасное чтение даты создания канала только через HTTP (без Playwright)."""
        base = (channel_url or "").split("?")[0].rstrip("/")
        if not base:
            return ""
        if not base.startswith("http"):
            base = "https://www.youtube.com" + base
        about_url = base + f"/about?hl={self.market['hl']}&gl={self.market['gl']}"
        try:
            html = self._http_get_text(about_url, timeout=12)
            if not html:
                return ""
            match = re.search(r'joinedDateText":\{"content":"([^"]+)"', html)
            if match:
                return match.group(1)
            match = re.search(r'joinedDateText":"([^"]+)"', html)
            return match.group(1) if match else ""
        except Cancelled:
            raise
        except Exception:
            return ""

    def channel_joined(self, channel_url):
        base = (channel_url or "").split("?")[0].rstrip("/")
        if not base:
            return ""
        if not base.startswith("http"):
            base = "https://www.youtube.com" + base
        return self._joined_date(base)

    def _joined_date(self, base):
        about_url = base + f"/about?hl={self.market['hl']}&gl={self.market['gl']}"
        try:
            html = self._fetch_html(about_url)
            if not html:
                self.open(about_url)
                html = self.page.content()
            match = re.search(r'joinedDateText":\{"content":"([^"]+)"', html)
            if match:
                return match.group(1)
            match = re.search(r'joinedDateText":"([^"]+)"', html)
            return match.group(1) if match else ""
        except Cancelled:
            raise
        except Exception:
            return ""

    def _parse_player_details(self, video_id, player, include_captions=False):
        details = player.get("videoDetails") or {}
        playability = (player.get("playabilityStatus") or {}).get("status") or ""
        if details.get("videoId") != video_id:
            if playability in ("UNPLAYABLE", "LOGIN_REQUIRED", "ERROR"):
                return {
                    "video_id": video_id,
                    "unavailable": True,
                    "playability_status": playability,
                    "title": "",
                    "description": "",
                    "views": None,
                    "duration_sec": None,
                    "channel": "",
                    "channel_id": "",
                    "published": "",
                    "captions": "",
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                }
            return None
        micro = (
            player.get("microformat", {})
            .get("playerMicroformatRenderer", {})
        )
        captions = self._caption_text(player) if include_captions else ""
        caption_tracks = (
            player.get("captions", {})
            .get("playerCaptionsTracklistRenderer", {})
            .get("captionTracks", [])
        )
        return {
            "video_id": video_id,
            "unavailable": playability in ("UNPLAYABLE", "LOGIN_REQUIRED", "ERROR"),
            "title": details.get("title") or "",
            "description": details.get("shortDescription") or "",
            "views": parse_count(details.get("viewCount")),
            "duration_sec": parse_count(details.get("lengthSeconds")),
            "channel": details.get("author") or "",
            "channel_id": details.get("channelId") or "",
            "published": micro.get("publishDate") or micro.get("uploadDate") or "",
            "captions": captions,
            "_caption_tracks": caption_tracks,
            "url": f"https://www.youtube.com/watch?v={video_id}",
        }

    def video_details_fast(self, video_id):
        """Потокобезопасное чтение метаданных ролика через HTTP (без Playwright и без субтитров)."""
        watch_url = f"https://www.youtube.com/watch?v={video_id}&hl={self.market['hl']}&gl={self.market['gl']}"
        fast_html = self._http_get_text(watch_url, timeout=14)
        if not fast_html:
            return None
        raw_player = extract_json_object(fast_html, "ytInitialPlayerResponse")
        if not raw_player:
            return None
        try:
            player = json.loads(raw_player)
        except Exception:
            return None
        return self._parse_player_details(video_id, player, include_captions=False)

    def video_details_batch(self, video_ids, max_workers=6):
        """Параллельная предзагрузка метаданных нескольких роликов через HTTP."""
        unique = [vid for vid in dict.fromkeys(video_ids or []) if vid]
        if not unique:
            return {}
        results = {}
        workers = min(max_workers, len(unique))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(self.video_details_fast, vid): vid for vid in unique}
            for fut, vid in futs.items():
                try:
                    res = fut.result()
                    if res is not None:
                        results[vid] = res
                except Cancelled:
                    raise
                except Exception:
                    continue
        return results

    def load_video_captions(self, details, http_only=False):
        """Загружает субтитры на языке страны только для ролика-доказательства."""
        if not isinstance(details, dict):
            return ""
        if details.get("captions"):
            return details["captions"]
        tracks = details.get("_caption_tracks")
        if not tracks:
            return ""
        text = self._caption_text({"captions": {"playerCaptionsTracklistRenderer": {"captionTracks": tracks}}}, http_only=http_only)
        details["captions"] = text
        return text

    @resilient
    def video_details(self, video_id, include_captions=False):
        watch_url = f"https://www.youtube.com/watch?v={video_id}&hl={self.market['hl']}&gl={self.market['gl']}"
        player = {}
        # Быстрый путь: читаем ytInitialPlayerResponse через HTTP с cookies сессии,
        # не открывая плеер в браузере и не загрязняя историю рекомендаций непрошедшими роликами.
        fast_html = self._fetch_html(watch_url)
        if fast_html:
            raw_player = extract_json_object(fast_html, "ytInitialPlayerResponse")
            if raw_player:
                try:
                    parsed_player = json.loads(raw_player)
                    if (
                        (parsed_player.get("videoDetails") or {}).get("videoId") == video_id
                        or (parsed_player.get("playabilityStatus") or {}).get("status") in ("UNPLAYABLE", "LOGIN_REQUIRED", "ERROR")
                    ):
                        player = parsed_player
                except Exception:
                    pass
        if (player.get("videoDetails") or {}).get("videoId") != video_id and (player.get("playabilityStatus") or {}).get("status") not in ("UNPLAYABLE", "LOGIN_REQUIRED", "ERROR"):
            for nav_attempt in range(2):
                self.open(watch_url)
                # Чтение метаданных не является обучающим просмотром.
                try:
                    self.page.evaluate("() => { const v = document.querySelector('video'); if (v) v.pause(); }")
                except Exception:
                    pass
                for _ in range(3):
                    player = self.player_response() or {}
                    if (player.get("videoDetails") or {}).get("videoId") == video_id:
                        break
                    try:
                        live = self.page.evaluate("() => window.ytInitialPlayerResponse || null")
                        if isinstance(live, dict) and (live.get("videoDetails") or {}).get("videoId") == video_id:
                            player = live
                            break
                    except Exception:
                        pass
                    self.page.wait_for_timeout(500)
                if (player.get("videoDetails") or {}).get("videoId") == video_id:
                    break
                status = (player.get("playabilityStatus") or {}).get("status") or ""
                if status in ("UNPLAYABLE", "LOGIN_REQUIRED", "ERROR"):
                    break
        parsed = self._parse_player_details(video_id, player, include_captions=include_captions)
        if parsed is None:
            raise RuntimeError("YouTube не вернул данные запрошенного ролика")
        return parsed

    def thumbnail(self, video_id):
        path = self.cache_dir / f"{video_id}_thumb.jpg"
        response = self._http.get(f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg", timeout=20)
        response.raise_for_status()
        path.write_bytes(response.content)
        return self._shrink(path)

    @resilient
    def frames(self, video_id, duration_sec, per_segment, segment_seconds=70):
        self.open(f"https://www.youtube.com/watch?v={video_id}&hl={self.market['hl']}&gl={self.market['gl']}")
        if not self.wait_out_ads():
            return []
        self._ensure_playing()
        duration = duration_sec or self._video_duration() or 0
        if duration < 30:
            return []
        segment = min(int(segment_seconds or 70), max(20, duration // 6))
        windows = [
            (2, min(duration - 2, 2 + segment)),
            (max(2, duration / 2 - segment / 2), min(duration - 2, duration / 2 + segment / 2)),
            (max(2, duration - segment - 2), max(3, duration - 3)),
        ]
        points = []
        for start, end in windows:
            if end <= start:
                continue
            for index in range(per_segment):
                share = (index + 1) / (per_segment + 1)
                points.append(start + (end - start) * share)
        saved = []
        for index, second in enumerate(points):
            self.check()
            target_sec = int(second)
            ready = False
            # Сначала быстрая перемотка в том же открытом плеере (~1.5с вместо полной перезагрузки).
            try:
                self.page.evaluate(
                    """(sec) => {
                        const v = document.querySelector('video');
                        if (!v) return;
                        v.muted = true;
                        v.currentTime = sec;
                        const p = v.play();
                        if (p && p.catch) p.catch(() => {});
                    }""",
                    target_sec,
                )
                self.page.wait_for_function(
                    """(sec) => {
                        const v = document.querySelector('video');
                        const ad = !!document.querySelector('.html5-video-player.ad-showing');
                        return !ad && v && v.readyState >= 2 && !v.seeking && Number.isFinite(v.currentTime) && Math.abs(v.currentTime - sec) <= 10;
                    }""",
                    arg=target_sec,
                    timeout=4000,
                )
                ready = True
            except Exception:
                ready = False
            # Запасной путь: если плеер застрял на seek, загружаем участок через start= в той же вкладке.
            if not ready:
                self.open(
                    f"https://www.youtube.com/watch?v={video_id}&start={target_sec}"
                    f"&hl={self.market['hl']}&gl={self.market['gl']}"
                )
                if not self.wait_out_ads():
                    return saved
                self._ensure_playing()
                try:
                    self.page.wait_for_function(
                        "() => { const v = document.querySelector('video'); return v && v.readyState >= 2 && Number.isFinite(v.currentTime); }",
                        timeout=12000,
                    )
                    ready = True
                except Exception:
                    ready = False
            if not ready:
                continue
            path = self.cache_dir / f"{video_id}_frame_{index}.jpg"
            try:
                self.page.locator("video").first.screenshot(path=str(path), type="jpeg", quality=70)
            except Exception:
                continue
            if path.exists() and path.stat().st_size > 2000:
                saved.append(self._shrink(path))
        # Возвращаем плеер в начало и ставим на паузу, чтобы видео не дошло до конца (ended)
        # пока ИИ оценивает 9 кадров — тогда последующий 40-сек просмотр стартует мгновенно.
        try:
            self.page.evaluate(
                """() => {
                    const v = document.querySelector('video');
                    if (v) { v.pause(); v.currentTime = 0; }
                }"""
            )
        except Exception:
            pass
        return saved

    @resilient
    def play_seconds(self, video_id, seconds):
        last_error = None
        for attempt in range(2):
            try:
                return self._play_seconds_once(video_id, seconds, force_reload=(attempt > 0))
            except Cancelled:
                raise
            except Exception as exc:
                last_error = exc
                if browser_died(exc):
                    raise
                if attempt == 0:
                    self.page.wait_for_timeout(800)
        raise last_error

    def _play_seconds_once(
        self,
        video_id,
        seconds,
        clock=None,
        stall_timeout=12.0,
        resume_interval=4.0,
        max_resumes=3,
        force_reload=False,
    ):
        now_fn = clock or time.monotonic
        watch_url = f"https://www.youtube.com/watch?v={video_id}&hl={self.market['hl']}&gl={self.market['gl']}"
        # Если этот же ролик уже открыт после снятия 9 кадров и плеер жив — не перезагружаем страницу.
        current_url = ""
        try:
            current_url = (self.page.url or "") if self.page is not None else ""
        except Exception:
            current_url = ""
        already_open = (not force_reload) and (f"v={video_id}" in current_url)
        if already_open:
            try:
                ok = bool(self.page.evaluate(
                    """() => {
                        const v = document.querySelector('video');
                        if (!v || v.ended || v.error || v.readyState < 2) return false;
                        v.muted = true;
                        if (v.currentTime > 5) v.currentTime = 0;
                        const p = v.play();
                        if (p && p.catch) p.catch(() => {});
                        return true;
                    }"""
                ))
                if not ok:
                    already_open = False
                else:
                    # Короткая проверка (до 2.5с), что буфер действительно пошёл
                    t0 = self._video_time()
                    self.page.wait_for_timeout(1200)
                    st = self._video_state()
                    if st["paused"] or st["ended"] or st["time"] <= t0 + 0.1:
                        already_open = False
            except Exception:
                already_open = False
        if not already_open:
            self.open(watch_url)
        if not self.wait_out_ads():
            raise RuntimeError("реклама не закончилась, ролик не проигран")
        self._ensure_playing()
        played = 0.0
        start_wall = now_fn()
        last_wall = start_wall
        last_position = self._video_time()
        last_progress = start_wall
        last_resume = start_wall
        resumes = 0
        deadline = start_wall + max(seconds * 2.5, seconds + 35)
        while played < seconds:
            self.check()
            before_ad = now_fn()
            if not self.wait_out_ads(timeout=20):
                raise RuntimeError("во время просмотра снова пошла реклама")
            after_ad = now_fn()
            if after_ad - before_ad > 1.5:
                # Время ожидания рекламы не засчитывается ни в просмотр, ни в зависание.
                last_wall = after_ad
                last_progress = after_ad
                last_resume = after_ad
                last_position = self._video_time()
                if after_ad >= deadline:
                    raise RuntimeError("ролик не проигрался нужное время")
                continue
            self.page.wait_for_timeout(500)
            self.check()
            now = now_fn()
            state = self._video_state()
            position = state["time"]
            elapsed = max(0.0, now - last_wall)
            # Не засчитываем рекламу, паузу, буферизацию или перемотку кадра.
            delta = position - last_position
            if not state["paused"] and not state["ad"] and 0 < delta <= max(2.0, elapsed + 1.0):
                played += min(elapsed, delta)
                last_progress = now
                resumes = 0
            elif state["ended"]:
                break
            elif state["error"]:
                raise RuntimeError(f"ошибка плеера YouTube: {state['error']}")
            else:
                # Проверяем остановку потока ДО очередной попытки возобновления.
                if now - last_progress >= stall_timeout:
                    raise RuntimeError("поток ролика остановился")
                if now - last_resume >= resume_interval:
                    if resumes >= max_resumes:
                        raise RuntimeError("поток ролика не возобновился после повторов")
                    self._ensure_playing()
                    resumes += 1
                    last_resume = now
            last_wall = now
            last_position = position
            if now >= deadline:
                raise RuntimeError("ролик не проигрался нужное время")
        if played < seconds:
            raise RuntimeError("ролик закончился раньше нужного времени просмотра")
        if video_id not in self.trained_videos:
            self.trained_videos.append(video_id)
        self.training_lost = False
        # Сразу снимаем боковую колонку похожих роликов с уже открытой страницы,
        # чтобы позже не открывать этот же ролик в третий раз.
        try:
            sidebar = self._dom_similar_cards()
            if sidebar:
                self._cached_similar[video_id] = [item for item in sidebar if item.get("video_id") != video_id]
        except Exception:
            pass
        return True

    def _video_state(self):
        try:
            state = self.page.evaluate(
                """() => {
                    const v = document.querySelector('video');
                    const ad = !!document.querySelector('.html5-video-player.ad-showing');
                    if (!v) return {time: 0, paused: true, ended: false, ad, error: null};
                    return {
                        time: Number.isFinite(v.currentTime) ? v.currentTime : 0,
                        paused: !!v.paused,
                        ended: !!v.ended,
                        ad,
                        error: v.error ? (v.error.message || ('code ' + v.error.code)) : null
                    };
                }"""
            ) or {}
            return {
                "time": float(state.get("time") or 0.0),
                "paused": bool(state.get("paused", True)),
                "ended": bool(state.get("ended", False)),
                "ad": bool(state.get("ad", False)),
                "error": state.get("error"),
            }
        except Exception:
            return {"time": self._video_time(), "paused": True, "ended": False, "ad": False, "error": None}

    def restore_training(self, seconds=15):
        if not self.training_lost or not self.trained_videos:
            self.training_lost = False
            return
        for video_id in list(self.trained_videos):
            self.play_seconds(video_id, seconds)
        self.training_lost = False

    @resilient
    def similar(self, video_id, limit):
        cached = self._cached_similar.get(video_id) or []
        if len(cached) >= limit:
            return cached[:limit]
        self.open(f"https://www.youtube.com/watch?v={video_id}&hl={self.market['hl']}&gl={self.market['gl']}")
        self.wait_out_ads()
        try:
            self.page.wait_for_selector(
                "ytd-watch-next-secondary-results-renderer ytd-compact-video-renderer, ytd-watch-next-secondary-results-renderer yt-lockup-view-model",
                timeout=4000,
            )
        except Exception:
            pass
        found = []
        by_id = {}
        initial_items = cached + self._collect_any(self.initial_data() or {}, limit * 2)
        stagnant = 0
        for scroll_index in range(4):
            self.check()
            before = len(by_id)
            batch = (initial_items if scroll_index == 0 else []) + self._dom_similar_cards()
            for item in batch:
                vid = item.get("video_id")
                if not vid or vid == video_id:
                    continue
                if vid not in by_id:
                    by_id[vid] = dict(item)
                    found.append(by_id[vid])
                else:
                    merged = by_id[vid]
                    for key, value in item.items():
                        if merged.get(key) in (None, "") and value not in (None, ""):
                            merged[key] = value
            if len(found) >= limit:
                break
            if len(by_id) == before:
                stagnant += 1
                if stagnant >= 2:
                    break
            else:
                stagnant = 0
            self.page.mouse.wheel(0, 2400)
            self.page.wait_for_timeout(500)
        return found[:limit]

    @resilient
    def home(self, limit):
        self.open(f"https://www.youtube.com/?hl={self.market['hl']}&gl={self.market['gl']}")
        try:
            self.page.wait_for_selector(
                'ytd-browse[page-subtype="home"] ytd-rich-item-renderer',
                timeout=5000,
            )
        except Exception:
            pass
        found = []
        by_id = {}
        initial_items = self._collect_any(self.initial_data() or {}, limit * 2)
        stagnant = 0
        for scroll_index in range(4):
            self.check()
            before = len(by_id)
            batch = (initial_items if scroll_index == 0 else []) + self._dom_home_cards()
            for item in batch:
                vid = item.get("video_id")
                if not vid:
                    continue
                if vid not in by_id:
                    by_id[vid] = dict(item)
                    found.append(by_id[vid])
                else:
                    merged = by_id[vid]
                    for key, value in item.items():
                        if merged.get(key) in (None, "") and value not in (None, ""):
                            merged[key] = value
            if len(found) >= limit:
                break
            if len(by_id) == before:
                stagnant += 1
                if stagnant >= 2:
                    break
            else:
                stagnant = 0
            self.page.mouse.wheel(0, 2600)
            self.page.wait_for_timeout(550)
        return found[:limit]

    def wait_out_ads(self, timeout=25):
        # Быстрая проверка: если рекламы нет — мгновенный выход (<1 мс) без 10 DOM/ARIA-запросов!
        try:
            if self.page.locator(".html5-video-player.ad-showing").count() == 0:
                return True
        except Exception:
            pass
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.check()
            for selector in (".ytp-ad-skip-button", ".ytp-ad-skip-button-modern", ".ytp-skip-ad-button"):
                try:
                    button = self.page.locator(selector)
                    if button.count():
                        button.first.click(timeout=1000)
                        break
                except Exception:
                    pass
            for name in ["Skip", "Skip ad", "Überspringen", "Pomiń", "Ignorer", "Saltar", "Пропустить"]:
                button = self.page.get_by_role("button", name=re.compile(name, re.I))
                try:
                    if button.count():
                        button.first.click(timeout=1000)
                        break
                except Exception:
                    pass
            showing = False
            try:
                showing = self.page.locator(".html5-video-player.ad-showing").count() > 0
            except Exception:
                showing = False
            if not showing:
                return True
            self.page.wait_for_timeout(600)
        try:
            return self.page.locator(".html5-video-player.ad-showing").count() == 0
        except Exception:
            return False

    def _ensure_playing(self):
        self.dismiss_consent_bump()
        paused = True
        try:
            paused = bool(
                self.page.evaluate(
                    """() => {
                        const video = document.querySelector('video');
                        if (!video) return true;
                        video.muted = true;
                        const play = video.play();
                        if (play && play.catch) {
                            play.catch(() => {});
                        }
                        return !!video.paused;
                    }"""
                )
            )
        except Exception:
            paused = True
        if paused:
            for selector in (".ytp-large-play-button", ".ytp-play-button"):
                try:
                    btn = self.page.locator(selector)
                    if btn.count() and btn.first.is_visible():
                        btn.first.click(timeout=1200)
                        break
                except Exception:
                    pass
        self.page.wait_for_timeout(600)

    def _video_time(self):
        try:
            return float(self.page.evaluate("() => { const v = document.querySelector('video'); return v ? v.currentTime : 0; }") or 0)
        except Exception:
            return 0.0

    def _video_duration(self):
        try:
            return self.page.evaluate("() => { const v = document.querySelector('video'); return v ? v.duration : 0; }")
        except Exception:
            return 0

    def _caption_text(self, player, http_only=False):
        tracks = (
            player.get("captions", {})
            .get("playerCaptionsTracklistRenderer", {})
            .get("captionTracks", [])
        )
        if not tracks:
            return ""
        preferred = None
        for track in tracks:
            if track.get("languageCode", "").startswith(self.market["language"]):
                preferred = track
                break
        if not preferred:
            return ""
        track = preferred
        url = track.get("baseUrl")
        if not url:
            return ""
        joiner = "&" if "?" in url else "?"
        raw = ""
        for caption_url in (url + joiner + "fmt=json3", url):
            try:
                if self._cookies_synced or http_only:
                    resp = self._http.get(caption_url, timeout=12)
                    if resp.status_code == 200 and resp.text.strip():
                        raw = resp.text
                        break
                elif self.page is not None and hasattr(self.page, "request"):
                    response = self.page.request.get(caption_url, timeout=15000)
                    if response.ok and response.text().strip():
                        raw = response.text()
                        break
            except Exception:
                continue
        if not raw:
            return ""
        if raw.lstrip().startswith("{"):
            try:
                payload = json.loads(raw)
                bits = []
                for event in payload.get("events") or []:
                    for seg in event.get("segs") or []:
                        if seg.get("utf8"):
                            bits.append(seg["utf8"])
                text = re.sub(r"\s+", " ", " ".join(bits)).strip()
                return text[:1200]
            except Exception:
                return ""
        text = re.sub(r"<[^>]+>", " ", raw)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:1200]

    def _transcript_text(self):
        try:
            self.dismiss_consent_bump()
            opened = self.page.evaluate("""() => {
                const expand = document.querySelector('#expand');
                if (expand) expand.click();
                const nodes = [...document.querySelectorAll('button')];
                const hit = nodes.find(el => /Transkript anzeigen|Show transcript|Pokaż transkrypcję|Afficher la transcription|Mostrar transcripción/i.test((el.innerText || '') + ' ' + (el.getAttribute('aria-label') || '')));
                if (!hit) return false;
                hit.click();
                return true;
            }""")
            if not opened:
                return ""
            self.page.wait_for_selector("transcript-segment-view-model", timeout=8000, state="attached")
            # Если дорожки языка страны нет, не открываем произвольный чужой
            # транскрипт: он дал бы ложное подтверждение или ложный отказ.
            language_ok = self.page.evaluate("""(language) => {
                const text = document.querySelector('ytd-transcript-renderer, ytd-engagement-panel-section-list-renderer')?.innerText || '';
                return text.toLocaleLowerCase().includes(language.toLocaleLowerCase());
            }""", self.market.get("language_name", ""))
            if not language_ok:
                return ""
            parts = self.page.locator("transcript-segment-view-model").all_text_contents()
            text = re.sub(r"\s+", " ", " ".join(parts)).strip()
            return text[:1200]
        except Exception:
            return ""

    def _shrink(self, path):
        path = Path(path)
        image = Image.open(path).convert("RGB")
        image.thumbnail((512, 512))
        out = path.with_suffix(".jpg")
        image.save(out, "JPEG", quality=66, optimize=True)
        return out

    def _from_video_renderer(self, item):
        video_id = item.get("videoId")
        if not video_id:
            return None
        owner = item.get("ownerText") or item.get("longBylineText") or item.get("shortBylineText") or {}
        channel_url = self._channel_url_from(item)
        published = text_of(item.get("publishedTimeText"))
        duration = parse_duration(text_of(item.get("lengthText")))
        views = parse_count(text_of(item.get("viewCountText")))
        return {
            "video_id": video_id,
            "title": text_of(item.get("title")),
            "channel": text_of(owner),
            "channel_url": channel_url,
            "views": views,
            "published": published,
            "age_days": parse_age_days(published),
            "duration_sec": duration,
            "url": f"https://www.youtube.com/watch?v={video_id}",
        }

    def _from_lockup(self, lock):
        video_id = lock.get("contentId")
        if not video_id or len(str(video_id)) != 11:
            return None
        channel_url = self._channel_url_from(lock)
        meta = ((lock.get("metadata") or {}).get("lockupMetadataViewModel") or {})
        title = text_of(meta.get("title"))
        rows = (((meta.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or [])
        views = None
        published = ""
        for row in rows:
            for part in row.get("metadataParts") or []:
                label = part.get("accessibilityLabel") or text_of(part.get("text"))
                content = text_of(part.get("text"))
                if views is None and looks_like_views(label):
                    parsed_views = parse_count(label)
                    if parsed_views is None:
                        parsed_views = parse_count(content)
                    views = parsed_views
                elif not published and parse_age_days(label) is not None:
                    published = label
                elif views is None and not published:
                    parsed_views = parse_count(content)
                    if parsed_views is not None:
                        views = parsed_views
        duration = None
        badges = []
        walk(lock.get("contentImage"), "thumbnailBadgeViewModel", badges)
        for badge in badges:
            duration = parse_duration(badge.get("text"))
            if duration:
                break
        return {
            "video_id": video_id,
            "title": title,
            "views": views,
            "published": published,
            "age_days": parse_age_days(published),
            "duration_sec": duration,
            "channel_url": channel_url,
            "url": f"https://www.youtube.com/watch?v={video_id}",
        }

    def _channel_url_from(self, node):
        found = []
        walk(node, "canonicalBaseUrl", found)
        for item in found:
            if isinstance(item, str) and (item.startswith("/@") or item.startswith("/channel/")):
                return "https://www.youtube.com" + item
        ids = []
        walk(node, "browseId", ids)
        for item in ids:
            if isinstance(item, str) and item.startswith("UC"):
                return "https://www.youtube.com/channel/" + item
        return ""

    def _collect_any(self, data, limit):
        found = []
        seen = set()
        renderers = []
        walk(data, "videoRenderer", renderers)
        for item in renderers:
            parsed = self._from_video_renderer(item)
            if parsed and parsed["video_id"] not in seen:
                seen.add(parsed["video_id"])
                found.append(parsed)
        locks = []
        walk(data, "lockupViewModel", locks)
        for lock in locks:
            parsed = self._from_lockup(lock)
            if parsed and parsed["video_id"] not in seen:
                seen.add(parsed["video_id"])
                found.append(parsed)
        compacts = []
        walk(data, "compactVideoRenderer", compacts)
        for item in compacts:
            video_id = item.get("videoId")
            if not video_id or video_id in seen:
                continue
            owner = item.get("longBylineText") or item.get("shortBylineText") or {}
            published = text_of(item.get("publishedTimeText"))
            seen.add(video_id)
            found.append({
                "video_id": video_id,
                "title": text_of(item.get("title")),
                "channel": text_of(owner),
                "channel_url": self._channel_url_from(item),
                "views": parse_count(text_of(item.get("viewCountText"))),
                "published": published,
                "age_days": parse_age_days(published),
                "duration_sec": parse_duration(text_of(item.get("lengthText"))),
                "url": f"https://www.youtube.com/watch?v={video_id}",
            })
        return found[:limit]

    def _dom_similar_cards(self):
        if self.page is None:
            return []
        try:
            rows = self.page.evaluate(
                """() => {
                    const scope = document.querySelector('ytd-watch-next-secondary-results-renderer, #related') || document;
                    const nodes = [...scope.querySelectorAll('ytd-compact-video-renderer, yt-lockup-view-model')].filter(el => !el.closest('[hidden]'));
                    return nodes.map(el => {
                        const titleEl = el.querySelector('a#video-title, a.yt-lockup-metadata-view-model__title, h3 a[href*="/watch?v="]');
                        const linkEl = titleEl || el.querySelector('a[href*="/watch?v="]');
                        const headingEl = el.querySelector('h3, .yt-lockup-metadata-view-model__title, #video-title');
                        const channel = el.querySelector('ytd-channel-name a, #channel-name a, a[href^="/@"], a[href^="/channel/"]');
                        const spans = [...el.querySelectorAll('#metadata-line span, .yt-content-metadata-view-model__metadata-text, span.inline-metadata-item')].map(node => (node.textContent || '').trim()).filter(Boolean);
                        const badge = el.querySelector('ytd-thumbnail-overlay-time-status-renderer span, .badge-shape-wiz__text, .yt-badge-shape__text, badge-shape .yt-badge-shape__text');
                        return {
                            href: linkEl ? linkEl.href : '',
                            title: titleEl ? (titleEl.getAttribute('title') || titleEl.textContent || '').trim() : (headingEl ? (headingEl.textContent || '').trim() : ''),
                            aria: titleEl ? (titleEl.getAttribute('aria-label') || '') : '',
                            channel_href: channel ? channel.href : '',
                            channel: channel ? (channel.textContent || '').trim() : '',
                            spans,
                            duration: badge ? (badge.textContent || '').trim() : ''
                        };
                    });
                }"""
            )
        except Exception:
            return []
        return self._parse_dom_rows(rows)

    def _dom_home_cards(self):
        if self.page is None:
            return []
        try:
            rows = self.page.evaluate(
                """() => {
                    const scope = document.querySelector('ytd-browse[page-subtype="home"]:not([hidden])') || document;
                    const nodes = [...scope.querySelectorAll('ytd-rich-item-renderer')].filter(el => !el.closest('[hidden]'));
                    return nodes.map(el => {
                        const titleEl = el.querySelector('a#video-title-link, a#video-title, a.yt-lockup-metadata-view-model__title, h3 a[href*="/watch?v="]');
                        const linkEl = titleEl || el.querySelector('a[href*="/watch?v="]');
                        const headingEl = el.querySelector('h3, .yt-lockup-metadata-view-model__title, #video-title');
                        const channel = el.querySelector('ytd-channel-name a, #channel-name a, a[href^="/@"], a[href^="/channel/"]');
                        const spans = [...el.querySelectorAll('#metadata-line span, .yt-content-metadata-view-model__metadata-text, .inline-metadata-item')].map(node => (node.textContent || '').trim()).filter(Boolean);
                        const badge = el.querySelector('ytd-thumbnail-overlay-time-status-renderer span, .badge-shape-wiz__text, .yt-badge-shape__text, badge-shape .yt-badge-shape__text');
                        return {
                            href: linkEl ? linkEl.href : '',
                            title: titleEl ? (titleEl.getAttribute('title') || titleEl.textContent || '').trim() : (headingEl ? (headingEl.textContent || '').trim() : ''),
                            aria: titleEl ? (titleEl.getAttribute('aria-label') || '') : '',
                            channel_href: channel ? channel.href : '',
                            channel: channel ? (channel.textContent || '').trim() : '',
                            spans,
                            duration: badge ? (badge.textContent || '').trim() : ''
                        };
                    });
                }"""
            )
        except Exception:
            return []
        return self._parse_dom_rows(rows)

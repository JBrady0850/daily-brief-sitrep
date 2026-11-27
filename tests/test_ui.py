"""Browser tests of the app: the web version with its in-browser collector
(every outside request answered from recorded data), and the desktop app with
recorded feeds. Needs Playwright with Chromium (see CONTRIBUTING.md)."""
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import ROOT, feed_bytes

from dailybrief import server

sync_api = pytest.importorskip("playwright.sync_api")

APP = (ROOT / "app" / "index.html").as_uri()
CORS = {"access-control-allow-origin": "*"}
FORECAST = {"current": {"temperature_2m": 51.4, "weather_code": 3},
            "daily": {"time": [(datetime.now() + timedelta(days=k)).strftime("%Y-%m-%d") for k in range(4)],
                      "weather_code": [3, 61, 0, 95], "temperature_2m_max": [58.2, 55, 61.5, 60.1],
                      "temperature_2m_min": [44.1, 47.9, 43, 50], "precipitation_probability_max": [10, 80, 0, 65]}}
TOWNS = {"results": [{"name": "Springfield", "admin1": "Illinois", "admin2": "Sangamon County", "country": "United States", "country_code": "US",
                      "latitude": 39.80172, "longitude": -89.64371}]}
# Headlines the fake news index hands out, by a word in the search.
STORIES = {
    "stocks": ["Stocks rally to a record as inflation cools", "Dow closes higher after jobs report"],
    "airlines": ["Airlines add holiday flights as travelers book early", "TSA expects record airport crowds"],
    "study": ["Researchers link sleep to heart health in a new study", "Scientists map a disease gene"],
    "inspiring": ["Inspiring comeback: a runner overcame injury to finish", "A survivor's resilience inspires a town"],
    "Congress": ["Congress passes a stopgap budget bill", "Supreme Court hears a voting case"],
    "NATO": ["NATO leaders meet for summit talks", "United Nations calls for ceasefire talks"],
    "NFL": ["Chiefs beat Bills in overtime thriller", "NBA trade shakes up the playoff race"],
}


def gdelt_answer(url, calls):
    q = parse_qs(urlsplit(url).query)["query"][0]
    calls.append(q)
    now = datetime.now(timezone.utc)
    arts = []
    for word, titles in STORIES.items():
        if word in q:
            for k, t in enumerate(titles):
                seen = (now - timedelta(hours=1 + k)).strftime("%Y%m%dT%H%M%SZ")
                arts.append({"url": "https://news.example.com/%s/%d" % (word.lower(), k), "title": t.replace(":", " :"),
                             "seendate": seen, "socialimage": "https://img.example.com/%s%d.jpg" % (word, k),
                             "domain": "news.example.com", "language": "English", "sourcecountry": "United States"})
    return json.dumps({"articles": arts})


def fresh_feed():
    """A publisher feed with six stories from the last few hours, each with a photo."""
    now = datetime.now(timezone.utc)
    titles = ["Airlines add winter routes to sunny islands", "TSA tests faster lanes at three airports",
              "National parks extend autumn hours", "Cruise lines report record bookings",
              "Passport office clears its backlog", "Rail pass prices drop for families"]
    items = "".join(
        "<item><title>%s</title><link>https://feeds.example.com/story/%d</link>"
        "<pubDate>%s</pubDate><media:content url=\"https://img.example.com/fresh%d.jpg\" medium=\"image\"/>"
        "<description>A short summary. Second sentence.</description></item>"
        % (t, k, (now - timedelta(hours=k + 1)).strftime("%a, %d %b %Y %H:%M:%S GMT"), k) for k, t in enumerate(titles))
    return ('<?xml version="1.0"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>'
            "<title>Example Travel Desk</title><link>https://feeds.example.com/</link>" + items + "</channel></rss>")


def route_world(page, calls, gdelt_status=200):
    """Answers every outside request the way the real services would, with CORS."""
    def handle(route):
        url = route.request.url
        if urlsplit(url).hostname in ("127.0.0.1", "localhost"):
            return route.continue_()  # the desktop app itself
        if "api.gdeltproject.org" in url:
            if gdelt_status != 200:
                calls.append("refused")
                return route.fulfill(status=gdelt_status, body="busy")  # like GDELT: no CORS header on errors
            return route.fulfill(status=200, body=gdelt_answer(url, calls), headers=dict(CORS, **{"content-type": "application/json"}))
        if "geocoding-api.open-meteo.com" in url:
            return route.fulfill(status=200, body=json.dumps(TOWNS), headers=CORS)
        if "api.open-meteo.com" in url:
            calls.append("forecast")
            return route.fulfill(status=200, body=json.dumps(FORECAST), headers=CORS)
        if "portal.cityspark.com" in url:  # station event calendars: an empty week unless a test says otherwise
            return route.fulfill(status=200, body=json.dumps({"Success": True, "Value": []}),
                                 headers=dict(CORS, **{"content-type": "application/json", "access-control-allow-headers": "content-type"}))
        if "img.example.com" in url or "github.io" in url:
            svg = (ROOT / "app" / "img" / "sample" / "markets.svg").read_bytes()
            return route.fulfill(status=200, body=svg, headers={"content-type": "image/svg+xml"})
        if "fresh" in url:
            calls.append("feed")
            return route.fulfill(status=200, body=fresh_feed(), headers=dict(CORS, **{"content-type": "application/rss+xml"}))
        if url.startswith("http"):
            calls.append("feed")
            return route.fulfill(status=200, body=feed_bytes("rss_feed.xml"), headers=dict(CORS, **{"content-type": "application/rss+xml"}))
        return route.continue_()
    page.route("http*://**/*", handle)


@pytest.fixture(scope="module")
def http_app():
    """The app served over http, as on GitHub Pages. Chromium keeps local storage for
    file:// pages unreliably across a reload, so the reload test needs a real origin."""
    import functools
    import http.server
    import threading
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "app"))
    handler.log_message = lambda *a, **k: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/index.html" % httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(scope="module")
def browser():
    try:
        with sync_api.sync_playwright() as p:
            b = p.chromium.launch()
            yield p, b
            b.close()
    except Exception as exc:  # no browser installed
        if os.environ.get("REQUIRE_BROWSER"):
            raise
        pytest.skip("Chromium is not available: %s" % exc)


def open_page(browser, url, device=None, calls=None, gdelt_status=200, state=None):
    p, b = browser
    ctx = b.new_context(**(p.devices[device] if device else {"viewport": {"width": 1100, "height": 900}}))
    ctx.add_init_script("window.DB_COLLECT_GAP = 0;")
    if state is not None:
        # Only the first load gets the saved choices; a reload keeps what the app saved since.
        # Init scripts also run inside the brief's frame, so only the top page may seed.
        ctx.add_init_script("if (window.top === window && !localStorage.getItem('db.state.v1')) localStorage.setItem('db.state.v1', %s);" % json.dumps(json.dumps(state)))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    route_world(page, calls if calls is not None else [], gdelt_status)
    page.goto(url)
    return ctx, page, errors


def test_web_version_interview_collects_and_shows_the_page(browser):
    calls = []
    ctx, page, errors = open_page(browser, APP, calls=calls)
    page.wait_for_selector(".hero")
    for _ in range(3):  # purpose, categories, order
        page.click("text=Next question")
    page.fill(".wxpick input", "Springfield")
    page.click("text=Find my town")
    page.click(".wxpick .chip >> text=Springfield, Illinois")
    assert "forecast for Springfield, Illinois" in page.inner_text(".wxpick")
    for _ in range(5):
        page.click("text=Next question")
    assert "Springfield, Illinois (fahrenheit)" in page.inner_text(".interview")
    page.click("button:has-text('Save and build my brief')")
    page.wait_for_selector("iframe.page", timeout=30000)
    assert "Setup complete" in page.inner_text(".welcome") and "forecast for Springfield, Illinois" in page.inner_text(".welcome")
    frame = page.frame_locator("iframe.page")
    assert "SPRINGFIELD, ILLINOIS" in frame.locator("section.wx").inner_text().upper() and "51" in frame.locator("div.wxt").inner_text()
    assert frame.locator("li.lead img").count() >= 1
    assert "Stocks rally to a record as inflation cools" in frame.locator("main").inner_text()  # spacing tidied
    assert "forecast" in calls and any("sourcelang:english" in c for c in calls)
    state = page.evaluate("DB_APP.state()")
    assert state["setup_done"] and state["brief"]["source"] == "web" and state["brief"]["weather"]["place"] == "Springfield, Illinois"
    hist = page.evaluate("DB_APP.history()")
    assert len(hist["urls"]) == state["brief"]["total"] > 0, "what was shown counts as seen"
    # The same run again leaves out everything already shown.
    page.click("text=Check for newer stories")
    page.wait_for_function("DB_APP.state().brief.withheld > 0", timeout=30000)
    assert errors == []
    ctx.close()


def test_returning_visitor_gets_the_brief_by_itself_once_a_day(browser, http_app):
    cfg = json.loads((ROOT / "examples" / "sample-settings.json").read_text())
    cfg["categories"] = [c for c in cfg["categories"] if not c.get("needs_location")]
    state = {"version": 1, "tab": "setup", "step": 7, "config": cfg, "setup_done": True, "auto_run": True}
    calls = []
    ctx, page, errors = open_page(browser, http_app, calls=calls, state=state)
    page.wait_for_selector("iframe.page", timeout=30000)
    assert page.evaluate("DB_APP.state().tab") == "brief"
    searches = len([c for c in calls if c not in ("forecast", "feed")])
    assert searches >= len(cfg["categories"])
    page.reload()
    page.wait_for_selector("iframe.page")
    page.wait_for_timeout(2000)
    assert len([c for c in calls if c not in ("forecast", "feed")]) == searches, "already collected today"
    assert errors == []
    ctx.close()


def test_a_busy_news_index_still_gives_a_brief_from_the_feeds(browser):
    calls = []
    cfg = json.loads((ROOT / "examples" / "sample-settings.json").read_text())
    cfg["categories"] = [c for c in cfg["categories"] if c["id"] in ("travel", "markets-economy")]
    for c in cfg["categories"]:
        c["feeds"] = ["https://feeds.example.com/%s.xml" % c["id"]]
        c["require"] = []
    cfg["brief"]["window_hours"] = 168
    cfg["brief"]["backfill_max_hours"] = 168
    state = {"version": 1, "tab": "brief", "config": cfg, "setup_done": True}
    ctx, page, errors = open_page(browser, APP, calls=calls, gdelt_status=503, state=state)
    page.click("text=Get today's brief")
    page.wait_for_selector("iframe.page", timeout=30000)
    assert calls.count("refused") == 6, "three searches, each retried once, then the busy index is left alone"
    page.click("text=Sources and filters")
    text = page.inner_text("#briefview")
    assert "the site answered 503" in text and "skipped: the news index was busy" in text
    assert errors == []
    ctx.close()


def ready_state(**extra):
    """Saved choices from the example settings, without the local categories."""
    cfg = json.loads((ROOT / "examples" / "sample-settings.json").read_text())
    cfg["categories"] = [c for c in cfg["categories"] if not c.get("needs_location")]
    st = {"version": 1, "tab": "brief", "config": cfg, "setup_done": True}
    st.update(extra)
    return st


def visible_tabs(page):
    """The tab buttons a visitor can see, in the order shown."""
    return page.evaluate("""() => [...document.querySelectorAll('#tabs button')].filter(b => !b.hidden)
        .sort((a, b) => (+a.style.order) - (+b.style.order)).map(b => b.dataset.tab)""")


def test_pasted_and_sample_briefs(browser):
    ctx, page, errors = open_page(browser, APP, state=ready_state())
    page.click('#tabs button[data-tab="brief"]')
    page.click("text=Other ways to fill the page")
    page.click("text=Show the sample brief")
    page.wait_for_selector("iframe.page")
    assert "[SAMPLE]" in page.inner_text("#briefview h2")
    assert "Showing the sample brief" in page.inner_text("#status")
    frame = page.frame_locator("iframe.page")
    assert "Friday, October 23, 2026" in frame.locator("h1.ttl").inner_text()
    assert frame.locator("section.card .ico svg").count() == 6
    brief = json.loads((ROOT / "examples" / "sample-brief.json").read_text())
    brief["source"] = "ai"
    page.click("text=Other ways to fill the page")
    page.fill("#tab-brief textarea", "Here it is:\n```json\n" + json.dumps(brief) + "\n```")
    page.click("text=Show the pasted brief")
    page.wait_for_function("document.querySelector('#briefview h2').textContent.indexOf('[SAMPLE]') < 0")
    page.click("text=Mark as read")
    page.click("text=Other ways to fill the page")
    page.fill("#tab-brief textarea", json.dumps(brief))
    page.click("text=Show the pasted brief")
    page.wait_for_function("document.querySelector('#briefview .hint').textContent.indexOf('0 stories') === 0")
    assert errors == []
    ctx.close()


def test_custom_category_and_ai_prompt(browser):
    ctx, page, errors = open_page(browser, APP)
    page.click("text=Next question")
    page.click("text=Or build one step by step")
    page.fill(".builder input >> nth=0", "Amateur Radio")
    page.fill(".builder input >> nth=1", "ham radio, amateur radio, ARRL")
    page.click("text=Add category")
    assert page.locator("text=Your own categories").count() == 1
    page.click('#tabs button[data-tab="ai"]')
    page.click("#tab-ai .seg >> text=ChatGPT")
    assert "expects your settings as a file" in page.inner_text("#tab-ai")
    state = page.evaluate("JSON.parse(localStorage.getItem('db.state.v1'))")
    assert any(c["id"] == "amateur-radio" for c in state["config"]["categories"])
    assert errors == []
    ctx.close()


def test_category_tiles_toggle_and_show_every_group(browser):
    ctx, page, errors = open_page(browser, APP)
    page.click("text=Next question")
    assert page.locator(".ctile").count() == 67
    page.click("label[for=lib-nfl]")  # the Sports group starts open
    assert page.evaluate("DB_APP.state().config.categories.some(c => c.id === 'nfl' && c.icon === 'football')")
    assert page.locator(".ctile.on >> text=NFL Football").count() == 1
    page.click("label[for=lib-nfl]")
    assert not page.evaluate("DB_APP.state().config.categories.some(c => c.id === 'nfl')")
    assert errors == []
    ctx.close()


def test_phone_layout_never_scrolls_sideways(browser):
    ctx, page, errors = open_page(browser, APP, device="iPhone 13")
    page.wait_for_selector(".interview")
    for tab in visible_tabs(page):
        page.click('#tabs button[data-tab="%s"]' % tab)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), tab
    ctx.close()
    ctx, page, errors2 = open_page(browser, APP, device="iPhone 13", state=ready_state(welcome="2099-01-01"))
    page.wait_for_selector(".todayhead")
    for tab in ("brief", "setup", "categories", "daily", "ai", "settings", "help"):
        page.evaluate("t => DB_APP.show(t)", tab)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), tab
    page.evaluate("DB_APP.show('setup')")
    page.click("button:has-text('Change my answers')")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "editing"
    assert errors == [] and errors2 == []
    ctx.close()


BRIEF_FIT = """(doc) => {
  const main = doc.querySelector('main.in');
  return { w: doc.documentElement.clientWidth, sw: doc.documentElement.scrollWidth,
           pad: main ? parseFloat(getComputedStyle(main).paddingLeft) : null,
           pills: [...doc.querySelectorAll('ul.ms span.pill')].map(p => Math.round(p.getBoundingClientRect().height)) }; }"""


def test_the_brief_fills_a_phone_screen(browser):
    """On a phone the brief runs from edge to edge with narrow margins, never scrolls
    sideways, and keeps the milestone tags one line tall."""
    for device in ("iPhone SE", "iPhone 13", "Pixel 7"):
        ctx, page, errors = open_page(browser, APP, device=device, state=ready_state(welcome="2099-01-01"))
        page.click("button:has-text(\"Get today's brief\")")
        page.wait_for_selector("iframe.page", timeout=60000)
        left, width, screen = page.evaluate("(() => { const r = document.querySelector('iframe.page').getBoundingClientRect(); return [r.left, r.width, window.innerWidth]; })()")
        assert (left, width) == (0, screen), (device, left, width, screen)
        fit = page.evaluate("() => (" + BRIEF_FIT + ")(document.querySelector('iframe.page').contentDocument)")
        assert fit["sw"] <= fit["w"], (device, fit)
        assert fit["pad"] <= 10, (device, fit)
        assert fit["pills"] and max(fit["pills"]) <= 24, (device, fit)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), device
        assert errors == []
        ctx.close()


def test_event_stories_with_photos_keep_every_card_inside_a_phone_screen(browser):
    """A reader's phone, 2026-11-08: every card ran past the right edge, so stories were cut
    off. A grid column sized itself to the widest card's narrowest layout: an event story
    (photo plus a date tag that never wrapped) was wider than the screen, and every card in
    the column took that width. Cards now never grow past the screen."""
    import copy
    from dailybrief import render
    brief = json.loads((ROOT / "examples" / "sample-brief.json").read_text(encoding="utf-8"))
    settings = json.loads((ROOT / "examples" / "sample-settings.json").read_text(encoding="utf-8"))
    ev = copy.deepcopy(brief["categories"][0]["items"][1])
    ev.update(title="Harvest Night Market", image="https://images.example.com/market.jpg", source="mytownstation.example.com",
              event={"start": "2026-11-20T19:00:00", "all_day": False, "venue": "Town Square Pavilion", "place": "Example City, FL"})
    for c in brief["categories"]:
        c["items"] = c["items"][:1] + [copy.deepcopy(ev)] + c["items"][1:]
    html = render.render(brief, settings)["html"]
    p, b = browser
    for width in (320, 360):
        page = b.new_page(viewport={"width": width, "height": 800})
        page.route("https://images.example.com/**", lambda r: r.fulfill(status=200, body=(ROOT / "app" / "img" / "sample" / "markets.svg").read_bytes()
                   if (ROOT / "app" / "img" / "sample" / "markets.svg").exists() else b"", headers={"content-type": "image/svg+xml"}))
        page.set_content(html)
        page.wait_for_timeout(200)
        got = page.evaluate("""() => { const w = document.documentElement.clientWidth;
            const cards = [...document.querySelectorAll('section.card')].map(c => c.getBoundingClientRect().right);
            const past = [...document.querySelectorAll('body *')].filter(e => !e.closest('svg') && e.getBoundingClientRect().width && e.getBoundingClientRect().right > w + 0.5);
            return [w, Math.max(...cards), past.length, getComputedStyle(document.querySelector('span.pill.ev')).whiteSpace]; }""")
        assert got[1] <= got[0] and got[2] == 0 and got[3] == "normal", (width, got)
        # Whatever one story holds (fonts differ from phone to phone), no card grows past the
        # column, and the column never grows past the screen.
        grown = page.evaluate("""() => { const li = document.querySelector('section.card li.it');
            li.insertAdjacentHTML('beforeend', '<span style="display:inline-block;white-space:nowrap;width:600px">wide</span>');
            const g = document.querySelector('div.grid').getBoundingClientRect();
            return [g.right, Math.max(...[...document.querySelectorAll('section.card')].map(c => c.getBoundingClientRect().right))]; }""")
        assert grown[1] <= grown[0] + 0.5, (width, grown)
        page.close()


def test_a_phone_cannot_swipe_the_page_sideways(browser):
    """A reader, 2026-11-08: the phone app let them scroll from right to left. The page and the
    brief inside it never pan sideways, even with something wider than the screen in them,
    and a phone gets 12-pixel side margins."""
    ctx, page, errors = open_page(browser, APP, device="Galaxy S8", state=ready_state(welcome="2099-01-01"))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    pads = page.evaluate("""() => [parseFloat(getComputedStyle(document.querySelector('main')).paddingLeft),
        parseFloat(getComputedStyle(document.querySelector('main .card')).paddingLeft)]""")
    assert pads == [12, 12], pads
    # The root's hidden overflow passes to the window, which then cannot be panned sideways
    # by touch, even when something inside is wider than the screen.
    roots = page.evaluate("""() => [getComputedStyle(document.documentElement).overflowX,
        getComputedStyle(document.querySelector('iframe.page').contentDocument.documentElement).overflowX]""")
    assert roots == ["hidden", "hidden"], roots
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.evaluate("DB_APP.show('settings')")
    page.set_viewport_size({"width": 280, "height": 700})
    page.wait_for_timeout(300)
    wide = page.evaluate("""() => [...document.querySelectorAll('main input, main select, main textarea')]
        .filter(e => e.getBoundingClientRect().right > document.documentElement.clientWidth + 0.5).length""")
    assert wide == 0, "no form field is wider than a narrow screen"
    assert errors == []
    ctx.close()


def test_the_brief_page_fits_a_narrow_window(browser):
    """The page itself, opened alone or from an email, fits a 280-pixel window."""
    from dailybrief import render
    brief = json.loads((ROOT / "examples" / "sample-brief.json").read_text(encoding="utf-8"))
    settings = json.loads((ROOT / "examples" / "sample-settings.json").read_text(encoding="utf-8"))
    p, b = browser
    page = b.new_page(viewport={"width": 280, "height": 700})
    page.set_content(render.render(brief, settings)["html"])
    fit = page.evaluate("() => (" + BRIEF_FIT + ")(document)")
    assert fit["sw"] <= fit["w"], fit
    page.close()


def test_desktop_app_collects_and_shows_the_page(browser):
    app = server.DesktopApp(port=0, fetcher=lambda u: feed_bytes("google_news.xml" if "google" in u else "rss_feed.xml"), pause=0)
    app.start_background()
    try:
        ctx, page, errors = open_page(browser, app.url, state=ready_state())
        page.wait_for_selector(".modebar.on")
        page.click('#tabs button[data-tab="brief"]')
        page.click("text=Get today's brief")
        page.wait_for_selector("iframe.page", timeout=20000)
        assert page.locator("text=Email it now").count() == 0
        assert page.locator("text=Sources and filters").count() == 1
        assert errors == []
        ctx.close()
    finally:
        app.stop()


def test_a_crafted_backup_is_refused_and_copy_never_injects_html(browser, tmp_path):
    p, b = browser
    ctx = b.new_context(viewport={"width": 1100, "height": 900})
    page = ctx.new_page()
    errors, messages = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: (messages.append(d.message), d.accept()))
    route_world(page, [])
    page.goto(APP)
    page.wait_for_selector(".interview")
    cfg = json.loads((ROOT / "examples" / "sample-settings.json").read_text())
    cfg["brief"]["summary_max_chars"] = "<img src=x onerror=\"document.title='owned'\">"
    backup = tmp_path / "backup.json"
    backup.write_text(json.dumps({"db_backup": 1, "version": "0.1.0", "state": {"version": 1, "config": cfg}, "history": None}))
    page.click("#tabs button[data-tab=settings]")
    page.set_input_files("#tab-settings input[type=file]", str(backup))
    page.wait_for_timeout(300)
    assert any("problems" in m for m in messages), messages
    # Even if bad settings got in, the page escapes them, and the copy
    # fallback (no rich clipboard) copies text only: the page title never changes.
    page.evaluate("p => { DB_APP.state().config.brief.summary_max_chars = p; }", cfg["brief"]["summary_max_chars"])
    page.evaluate("window.ClipboardItem = undefined")
    page.click("#tabs button[data-tab=ai]")
    brief = json.loads((ROOT / "examples" / "sample-brief.json").read_text())
    brief["source"] = "ai"
    page.fill("#tab-ai textarea", json.dumps(brief))
    page.click("#tab-ai button:has-text('Show the pasted brief')")
    page.wait_for_selector("#tab-ai iframe.page")
    page.click("text=Copy newsletter")
    page.wait_for_timeout(300)
    assert page.title() != "owned" and errors == []
    ctx.close()


def test_type_a_topic_with_suggestions(browser):
    ctx, page, errors = open_page(browser, APP)
    page.wait_for_selector(".interview")
    page.click("text=Next question")
    box = page.locator(".quickadd input")
    box.fill("cloud outages")
    page.wait_for_selector(".quickadd .chip")
    assert "Cloud and Data Centers" in page.inner_text(".quickadd .chips")
    page.click(".quickadd .chip >> text=Cloud and Data Centers")
    page.locator(".quickadd input").fill("electric cars, EVs, charging stations")
    page.locator(".quickadd input").press("Enter")
    cats = page.evaluate("DB_APP.state().config.categories")
    own = [c for c in cats if c["name"] == "Electric cars"]
    assert own and own[0]["require"] == [["electric cars", "EVs", "charging stations"]]
    assert own[0]["queries"] == ['("electric cars" OR EVs OR "charging stations")']
    assert any(c["id"] == "cloud-infrastructure" for c in cats)
    assert page.evaluate("window.DB_ENGINE.validateConfig(DB_APP.state().config).errors") == []
    assert errors == []
    ctx.close()


def test_a_category_the_feeds_fill_needs_no_news_search(browser):
    calls = []
    cfg = json.loads((ROOT / "examples" / "sample-settings.json").read_text())
    cfg["categories"] = [c for c in cfg["categories"] if c["id"] == "travel"]
    cfg["categories"][0]["feeds"] = ["https://feeds.example.com/fresh.xml"]
    cfg["categories"][0]["require"] = []
    state = {"version": 1, "tab": "brief", "config": cfg, "setup_done": True}
    ctx, page, errors = open_page(browser, APP, calls=calls, state=state)
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=30000)
    searches = [c for c in calls if c not in ("forecast", "feed")]
    assert searches == [], searches
    brief = page.evaluate("DB_APP.state().brief")
    items = brief["categories"][0]["items"]
    assert len(items) == 5 and all(i["image"].startswith("https://img.example.com/") for i in items)
    assert items[0]["summary"] == "A short summary. Second sentence."
    assert errors == []
    ctx.close()


def test_setup_is_its_own_mode_until_saved_then_the_app_opens_on_the_brief(browser, http_app):
    calls = []
    ctx, page, errors = open_page(browser, http_app, calls=calls)
    page.wait_for_selector(".hero")
    # Before saving: only the interview and the pages that need no setup.
    assert visible_tabs(page) == ["setup", "ai", "settings", "help"]
    page.evaluate("DB_APP.show('brief')")
    assert page.evaluate("DB_APP.state().tab") == "setup", "no brief page before setup is saved"
    assert "nothing is collected until you save" in page.inner_text("#modebar")
    with ctx.expect_page() as pop:
        page.click("button:has-text('See a sample brief')")
    sample = pop.value
    sample.wait_for_load_state()
    assert "Friday, October 23, 2026" in sample.inner_text("h1.ttl")
    sample.close()
    page.click(".stepper button[aria-label^='Question 9']")
    assert page.locator(".stepbar").count() == 0 and page.locator("text=Next: Categories").count() == 0
    assert calls == [], "nothing is collected during setup"
    # Saving: a confirmation, a panel that names each stage, then the brief.
    page.evaluate("""() => { window.__stages = []; new MutationObserver(() => {
        const now = document.querySelector('ol.stages li.now b');
        if (now && window.__stages[window.__stages.length - 1] !== now.textContent) window.__stages.push(now.textContent);
      }).observe(document.body, { subtree: true, childList: true }); }""")
    page.click("button:has-text('Save and build my brief')")
    page.wait_for_selector("iframe.page", timeout=30000)
    stages = page.evaluate("window.__stages")
    assert stages[:1] == ["Publisher feeds"] and "News search" in stages and stages[-1] == "Your page", stages
    assert "Setup complete" in page.inner_text(".welcome")
    assert page.inner_text("#status").startswith("Ready, built today at")
    assert visible_tabs(page) == ["brief", "setup", "daily", "ai", "settings", "help"]
    assert page.inner_text('#tabs button[data-tab="setup"]') == "Your choices"
    assert page.inner_text('#tabs button[data-tab="brief"]') == "Today's brief"
    state = page.evaluate("DB_APP.state()")
    assert state["setup_done"] and state["setup_saved"] and state["brief_sig"]
    # From now on the app opens on the brief, and setup shows the saved choices.
    page.reload()
    page.wait_for_selector("iframe.page")
    assert page.evaluate("DB_APP.state().tab") == "brief"
    page.click('#tabs button[data-tab="setup"]')
    assert page.inner_text("#tab-setup h1") == "Your choices" and "Question 9" not in page.inner_text("#tab-setup")
    assert "Saved" in page.inner_text("#tab-setup .pill")
    assert errors == []
    ctx.close()


def test_changes_to_saved_choices_apply_only_on_save(browser, http_app):
    ctx, page, errors = open_page(browser, http_app, state=ready_state())
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=30000)
    saved_before = page.evaluate("JSON.stringify(DB_APP.state().config)")
    nfl = "c => c.categories.some(x => x.id === 'nfl')"
    page.click('#tabs button[data-tab="setup"]')
    page.click("button[aria-label='Change: Categories']")
    assert page.inner_text("#tab-setup h1") == "Change your choices"
    page.click("label[for=lib-nfl]")
    assert page.evaluate("(%s)(DB_APP.state().draft)" % nfl)
    assert page.evaluate("JSON.stringify(DB_APP.state().config)") == saved_before, "saved choices untouched while changing"
    # Elsewhere in the app the saved choices stay in use, with a reminder.
    page.click('#tabs button[data-tab="brief"]')
    assert "unsaved changes to your choices" in page.inner_text("#modebar")
    assert page.locator(".notice:not(#feednotice)").count() == 0, "no rebuild reminder (the sample's categories may lack newer library feeds)"
    # Unsaved changes survive a reload.
    page.reload()
    page.wait_for_selector("#modebar.edit")
    page.click("#modebar button:has-text('Continue changing')")
    assert page.evaluate("(%s)(DB_APP.state().draft)" % nfl)
    page.click(".edithead button:has-text('Cancel changes')")
    assert page.evaluate("DB_APP.state().draft") is None
    assert page.evaluate("JSON.stringify(DB_APP.state().config)") == saved_before
    assert page.inner_text("#tab-setup h1") == "Your choices"
    # Saving applies them, and today's brief offers a rebuild.
    page.click("button[aria-label='Change: Categories']")
    page.click("label[for=lib-nfl]")
    page.click(".stepper button[aria-label^='Question 9']")
    page.click("button:has-text('Save changes')")
    assert page.evaluate("DB_APP.state().tab") == "brief"
    assert page.evaluate("(%s)(DB_APP.state().config)" % nfl)
    assert "Your choices changed after this brief was built" in page.inner_text(".notice")
    page.click("button:has-text('Rebuild with my new choices')")
    page.wait_for_function("DB_APP.state().brief.categories.some(c => c.id === 'nfl')", timeout=30000)
    page.wait_for_selector("#status.good")
    assert page.locator(".notice:not(#feednotice)").count() == 0
    assert errors == []
    ctx.close()


def test_choosing_categories_keeps_your_place(browser):
    ctx, page, errors = open_page(browser, APP)
    page.wait_for_selector(".interview")
    page.click("button:has-text('Next question')")
    page.evaluate("document.querySelector('details[data-key=group-life]').open = true")
    tile = page.locator("label[for=lib-pets]")
    tile.scroll_into_view_if_needed()
    y = page.evaluate("window.scrollY")
    assert y > 600
    tile.click()
    assert page.evaluate("window.scrollY") == y, "ticking a category must not jump to the top"
    assert page.locator(".ctile.on >> text=Pets and Animals").count() == 1
    assert page.evaluate("document.activeElement.id") == "lib-pets"
    assert "chosen" in page.inner_text("details[data-key=group-life] .gcount")
    assert "(8 of 15 chosen)" in page.inner_text(".interview")
    tile.click()
    assert page.evaluate("window.scrollY") == y
    assert page.locator(".ctile.on >> text=Pets and Animals").count() == 0
    assert "(7 of 15 chosen)" in page.inner_text(".interview")
    # A group with nothing chosen stays open after a tick and an untick.
    page.evaluate("document.querySelector('details[data-key=group-culture]').open = true")
    game = page.locator("label[for=lib-gaming]")
    game.scroll_into_view_if_needed()
    game.click()
    game.click()
    assert page.evaluate("document.querySelector('details[data-key=group-culture]').open"), "the group stays open when emptied"
    assert "to choose from" in page.inner_text("details[data-key=group-culture] .gcount")
    # A typed topic and a pack redraw the page in place: same spot, same open groups.
    box = page.locator("#topic")
    box.scroll_into_view_if_needed()
    y = page.evaluate("window.scrollY")
    box.fill("beekeeping")
    box.press("Enter")
    assert abs(page.evaluate("window.scrollY") - y) <= 2
    assert page.evaluate("document.activeElement.id") == "topic"
    page.locator(".pack >> nth=1").click()
    assert page.evaluate("document.querySelector('details[data-key=group-life]').open")
    assert errors == []
    ctx.close()


def test_on_topic_feeds_fill_a_category_in_the_browser(browser):
    calls = []
    cfg = json.loads((ROOT / "examples" / "sample-settings.json").read_text())
    cfg["categories"] = [c for c in cfg["categories"] if c["id"] == "travel"]
    cfg["categories"][0]["feeds"] = []
    cfg["categories"][0]["topic_feeds"] = ["https://feeds.example.com/fresh.xml"]
    cfg["categories"][0]["require"] = [["zzzz-no-story-says-this"]]
    state = {"version": 1, "tab": "brief", "config": cfg, "setup_done": True}
    ctx, page, errors = open_page(browser, APP, calls=calls, state=state)
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=30000)
    brief = page.evaluate("DB_APP.state().brief")
    assert len(brief["categories"][0]["items"]) == 5
    assert all("on_topic" not in i for i in brief["categories"][0]["items"])
    assert [c for c in calls if c not in ("forecast", "feed")] == [], "a full category needs no news search"
    assert page.evaluate("DB_APP.state().health.travel.feeds[0].on_topic") is True
    assert errors == []
    ctx.close()


def backup_file(ids, n=6):
    now = datetime.now(timezone.utc)
    cats = {}
    for cid in ids:
        cats[cid] = [{"title": "Backup story %d for %s" % (k, cid), "url": "https://backup.example.com/%s/%d" % (cid, k),
                      "source": "Example Wire", "source_url": "https://backup.example.com", "summary": "",
                      "published": (now - timedelta(hours=k + 1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "image": "", "on_topic": True}
                     for k in range(n)]
    return {"schema": "daily-brief-news-cache/1", "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "categories": cats}


def test_the_backup_collection_fills_categories_when_the_news_index_refuses(browser, http_app):
    calls = []
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    cats = [dict(pick["defense-ai"], feeds=[], topic_feeds=[]), dict(pick["pets"], feeds=[], topic_feeds=[])]
    state = {"version": 1, "tab": "brief", "config": {"version": 1, "categories": cats}, "setup_done": True}
    ctx, page, errors = open_page(browser, http_app, calls=calls, gdelt_status=429, state=state)
    asked = []
    page.route("**/data/news-cache.json", lambda r: (asked.append(1), r.fulfill(status=200, body=json.dumps(backup_file(["defense-ai"])),
                                                                          headers={"content-type": "application/json"})))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    brief = page.evaluate("DB_APP.state().brief")
    by = {c["id"]: c for c in brief["categories"]}
    assert len(by["defense-ai"]["items"]) == 5 and by["defense-ai"]["items"][0]["title"].startswith("Backup story")
    assert by["pets"]["items"] == [], "not in the backup collection, and the news index refused"
    assert asked == [1], "the backup file is read once"
    health = page.evaluate("DB_APP.state().health")
    assert health["defense-ai"]["backup"]["added"] == 6 and health["pets"]["backup"]["items"] == 0
    assert all("defense" not in c for c in calls if c not in ("feed", "forecast", "refused")), "a full category is never searched"
    assert "refused" in calls, "the short category still tried the news index"
    assert by["pets"].get("unchecked") is True, "not in the backup collection and the search failed: not checked"
    page.click("#briefview summary:has-text('Sources and filters')")
    assert "6 from the backup collection" in page.inner_text("#briefview")
    assert errors == []
    ctx.close()
    # The backup collection searched the category on GitHub and has nothing new for it:
    # the desk was checked, so it says "No new items", not "Not checked today".
    covered = backup_file(["defense-ai"])
    covered["categories"]["pets"] = []
    ctx, page, errors = open_page(browser, http_app, calls=[], gdelt_status=429, state=state)
    page.route("**/data/news-cache.json", lambda r: r.fulfill(status=200, body=json.dumps(covered), headers={"content-type": "application/json"}))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    by = {c["id"]: c for c in page.evaluate("DB_APP.state().brief.categories")}
    assert by["pets"]["items"] == [] and not by["pets"].get("unchecked")
    text = page.frame_locator("iframe.page").locator("main").inner_text()
    assert "Not checked today" not in text and "No new items" in text
    assert errors == []
    ctx.close()


# The screen goes dark (or the connection drops) while the backup file is on its way.
PAGE_GOES_AWAY = """(() => {
  window.__vis = 'visible';
  window.__online = true;
  Object.defineProperty(Document.prototype, 'visibilityState', { configurable: true, get: () => window.__vis });
  Object.defineProperty(Document.prototype, 'hidden', { configurable: true, get: () => window.__vis === 'hidden' });
  Object.defineProperty(Navigator.prototype, 'onLine', { configurable: true, get: () => window.__online });
  const real = window.fetch.bind(window);
  window.__broken = 0;
  window.fetch = (url, init) => {
    if (String(url).indexOf('news-cache.json') >= 0 && !window.__broken) {
      window.__broken = 1;
      if (window.__how === 'offline') window.__online = false;
      else {
        window.__vis = 'hidden';
        document.dispatchEvent(new Event('visibilitychange'));
        setTimeout(() => { window.__vis = 'visible'; document.dispatchEvent(new Event('visibilitychange')); }, 1500);
      }
      // 'stall': the request hangs until its time runs out, as on the phone ("no answer in time").
      if (window.__how === 'stall') return new Promise((ok, bad) => setTimeout(() => bad(new DOMException('aborted', 'AbortError')), 800));
      return Promise.reject(new TypeError('Failed to fetch'));
    }
    return real(url, init);
  };
})();"""


def test_a_brief_broken_by_the_screen_going_dark_finishes_when_the_page_is_back(browser, http_app):
    """A reader's phone, 2026-11-07 and 08: the feeds answered, then the backup collection
    gave "no answer in time" and every later source failed, so every desk read "Not
    checked today". A request broken while the page is out of view (or offline) now
    waits for the page to come back and is asked again."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    cats = [dict(pick["defense-ai"], feeds=[], topic_feeds=[]), dict(pick["nhl"], feeds=[], topic_feeds=[])]
    state = {"version": 1, "tab": "brief", "config": {"version": 1, "categories": cats}, "setup_done": True}
    for how in ("hidden", "stall", "offline"):
        ctx, page, errors = open_page(browser, http_app, calls=[], gdelt_status=429, state=state)
        page.add_init_script(PAGE_GOES_AWAY + ";window.__how = %s;" % json.dumps(how))
        page.reload()
        page.route("**/data/news-cache.json", lambda r: r.fulfill(status=200, body=json.dumps(backup_file(["defense-ai", "nhl"])),
                                                                headers={"content-type": "application/json"}))
        page.click("button:has-text(\"Get today's brief\")")
        if how == "offline":
            page.wait_for_selector("#progress :text('Waiting for a connection')", timeout=30000)
            page.evaluate("window.__online = true; window.dispatchEvent(new Event('online'))")
        page.wait_for_selector("iframe.page", timeout=60000)
        assert page.evaluate("window.__broken") == 1, how
        by = {c["id"]: c for c in page.evaluate("DB_APP.state().brief.categories")}
        health = page.evaluate("DB_APP.state().health")
        assert health["defense-ai"]["backup"]["error"] == "" and health["nhl"]["backup"]["added"] == 6, (how, health["nhl"]["backup"])
        assert len(by["defense-ai"]["items"]) == 5 and len(by["nhl"]["items"]) == 5, how
        assert not any(c.get("unchecked") for c in by.values()), how
        assert "Not checked today" not in page.frame_locator("iframe.page").locator("main").inner_text()
        assert errors == []
        ctx.close()


def test_saved_categories_can_take_the_librarys_newer_feeds(browser, http_app):
    """A reader's AI Tools copy, saved before the library listed its feeds, read nothing
    from feeds (2026-11-08). The brief offers the newer feeds; adding keeps the reader's
    own feeds; "Not now" hides the card on the brief until the library adds more."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    own = "https://own.example.com/feed.xml"
    tools = dict(pick["ai-tools"], feeds=[], topic_feeds=[])
    nhl = dict(pick["nhl"], feeds=[own] + pick["nhl"]["feeds"][:1])
    state = {"version": 1, "tab": "brief", "setup_done": True, "config": {"version": 1, "categories": [tools, nhl, pick["us-news"]]}}
    want = len(pick["ai-tools"]["feeds"]) + len(pick["nhl"]["feeds"]) - 1
    ctx, page, errors = open_page(browser, http_app, state=state)
    card = page.locator("#feednotice")
    card.wait_for()
    assert "The library has %d newer feeds for 2 of your categories." % want in card.inner_text()
    card.locator("summary:has-text('Which feeds')").click()
    assert "AI Tools and Prompting: wired.com, rss.nytimes.com, moxie.foxnews.com, ciodive.com" in card.inner_text(), "each site once"
    card.locator("button:has-text('Not now')").click()
    assert page.locator("#feednotice").count() == 0
    page.reload()
    page.wait_for_selector(".todayhead")
    assert page.locator("#feednotice").count() == 0, "Not now holds until the library adds more"
    page.evaluate("DB_APP.show('categories')")
    page.locator("#feednotice").wait_for()
    page.click("#addfeeds")
    cats = {c["id"]: c for c in page.evaluate("DB_APP.state().config.categories")}
    assert cats["ai-tools"]["feeds"] == pick["ai-tools"]["feeds"]
    assert cats["nhl"]["feeds"] == [own] + pick["nhl"]["feeds"], "the reader's own feed stays first"
    assert cats["us-news"]["feeds"] == pick["us-news"]["feeds"]
    assert page.locator("#feednotice").count() == 0
    assert "Added %d feeds to 2 categories" % want in page.inner_text("#toast")
    # A feed the library has that the reader later removed brings the card back on the brief.
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('db.state.v1'));
        st.config.categories[2].feeds = st.config.categories[2].feeds.slice(1); st.tab = 'brief';
        localStorage.setItem('db.state.v1', JSON.stringify(st)); }""")
    page.reload()
    page.locator("#feednotice").wait_for()
    assert "1 newer feed for 1 of your categories" in page.inner_text("#feednotice")
    assert errors == []
    ctx.close()


def test_the_page_skips_feeds_the_library_reads_on_github_only(browser, http_app):
    """A category saved before the library moved BleepingComputer to its server feeds
    still lists it; the page no longer asks for it (it always failed, "not readable from
    a web page"), and GitHub's backup collection carries its stories instead."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    old = "https://www.bleepingcomputer.com/feed/"
    assert old in pick["cybersecurity"]["server_feeds"]
    saved = dict(pick["cybersecurity"], feeds=[old] + pick["cybersecurity"]["feeds"])
    saved.pop("server_feeds")
    state = {"version": 1, "tab": "brief", "setup_done": True, "config": {"version": 1, "categories": [saved]}}
    ctx, page, errors = open_page(browser, http_app, calls=[], gdelt_status=429, state=state)
    asked = []
    page.route("https://www.bleepingcomputer.com/**", lambda r: (asked.append(r.request.url), r.abort()))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    feeds = [f["url"] for f in page.evaluate("DB_APP.state().health")["cybersecurity"]["feeds"]]
    assert asked == [] and old not in feeds, (asked, feeds)
    c = pick["cybersecurity"]
    assert feeds == c["feeds"] + [u for u in c.get("topic_feeds", []) if u not in c["feeds"]]
    assert errors == []
    ctx.close()


def local_feed():
    now = datetime.now(timezone.utc)
    titles = ["Springfield council approves new park", "Sangamon County fair opens Friday", "State budget talks continue"]
    items = "".join("<item><title>%s</title><link>https://tv.example.com/story/%d</link><pubDate>%s</pubDate></item>"
                    % (t, k, (now - timedelta(hours=k + 1)).strftime("%a, %d %b %Y %H:%M:%S GMT")) for k, t in enumerate(titles))
    return '<?xml version="1.0"?><rss version="2.0"><channel><title>Example TV</title>' + items + "</channel></rss>"


def test_town_question_fills_the_state_and_county_and_checks_a_local_feed(browser):
    ctx, page, errors = open_page(browser, APP)
    page.route("**/local-news.xml", lambda r: r.fulfill(status=200, body=local_feed(), headers=dict(CORS, **{"content-type": "application/rss+xml"})))
    for _ in range(3):  # purpose, categories, order
        page.click("button:has-text('Next question')")
    page.fill("#town", "Springfield")
    page.fill(".wxpick input[aria-label='Town for the forecast']", "Springfield")
    page.click("text=Find my town")
    page.click(".wxpick .chip >> text=Springfield, Illinois")
    r = page.evaluate("DB_APP.state().config.reader")
    assert r["region"] == "Illinois" and "Sangamon County" in r["local_terms"]
    assert page.input_value("#region") == "Illinois"
    page.fill("#localfeeds", "https://tv.example.com/local-news.xml")
    page.click(".localfeeds button:has-text('Check')")
    page.wait_for_selector(".localfeeds li")
    assert "readable, 3 stories, 2 name your town or a nearby place" in page.inner_text(".localfeeds")
    assert page.evaluate("DB_APP.state().config.reader.local_feeds") == ["https://tv.example.com/local-news.xml"]
    assert errors == []
    ctx.close()


def test_town_categories_use_your_local_feed_and_say_when_they_could_not_be_checked(browser, http_app):
    calls = []
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    reader = {"location": "Springfield", "region": "Illinois", "local_terms": ["Sangamon County"],
              "local_feeds": ["https://tv.example.com/local-news.xml"]}
    state = {"version": 1, "tab": "brief", "setup_done": True,
             "config": {"version": 1, "reader": reader, "categories": [pick["local-news"], pick["local-events"]]}}
    ctx, page, errors = open_page(browser, http_app, calls=calls, gdelt_status=429, state=state)
    page.route("**/local-news.xml", lambda r: r.fulfill(status=200, body=local_feed(), headers=dict(CORS, **{"content-type": "application/rss+xml"})))
    page.route("**/data/local/*.json", lambda r: r.fulfill(status=404, body="not found"))  # no state file on this site
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    by = {c["id"]: c for c in page.evaluate("DB_APP.state().brief.categories")}
    assert [i["title"] for i in by["local-news"]["items"]] == ["Springfield council approves new park", "Sangamon County fair opens Friday"]
    events = by["local-events"]
    assert events["items"] == [] or all("fair" in i["title"].lower() or "opens" in i["title"].lower() for i in events["items"])
    ctx.close()
    # Without a local feed, a refused search leaves the desk unchecked, and the page says so.
    reader2 = dict(reader, local_feeds=[])
    state2 = dict(state, config={"version": 1, "reader": reader2, "categories": [pick["local-news"]]})
    ctx, page, errors2 = open_page(browser, http_app, calls=[], gdelt_status=429, state=state2)
    page.route("**/data/local/*.json", lambda r: r.fulfill(status=404, body="not found"))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    assert page.evaluate("DB_APP.state().brief.categories[0].unchecked") is True
    frame = page.frame_locator("iframe.page")
    assert "Not checked today" in frame.locator("main").inner_text()
    assert errors == [] and errors2 == []
    ctx.close()



def local_state_file(code="IL"):
    now = datetime.now(timezone.utc)
    rows = [("Springfield council approves budget for new park", "WONE"), ("Sangamon County fair opens Friday", "WTWO"),
            ("Chicago transit adds late trains", "WONE"), ("Springfield man arrested after chase", "WTWO")]
    stories = [{"title": t, "url": "https://station.example.com/%d" % k, "source": src, "source_url": "https://station.example.com",
                "published": (now - timedelta(hours=k + 1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "summary": "", "image": "", "station": src.lower()}
               for k, (t, src) in enumerate(rows)]
    return {"schema": "daily-brief-local-news/1", "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "state": code,
            "stations": [{"id": "wone", "name": "WONE", "site": "https://station.example.com", "answered": True}], "stories": stories}


def test_town_categories_read_the_local_stations_of_your_state(browser, http_app):
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    reader = {"location": "Springfield", "region": "Illinois", "local_terms": ["Sangamon County"]}
    state = {"version": 1, "tab": "brief", "setup_done": True,
             "config": {"version": 1, "reader": reader, "categories": [pick["local-government"], pick["local-news"]]}}
    ctx, page, errors = open_page(browser, http_app, calls=[], gdelt_status=429, state=state)
    asked = []
    page.route("**/data/local/*.json", lambda r: (asked.append(r.request.url.rsplit("/", 1)[1]),
                                                  r.fulfill(status=200, body=json.dumps(local_state_file()), headers={"content-type": "application/json"})))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    by = {c["id"]: c for c in page.evaluate("DB_APP.state().brief.categories")}
    assert asked == ["IL.json"], "one read, of the reader's own state"
    assert [i["title"] for i in by["local-government"]["items"]] == ["Springfield council approves budget for new park"]
    assert [i["title"] for i in by["local-news"]["items"]] == ["Sangamon County fair opens Friday"]
    every = [i["title"] for c in by.values() for i in c["items"]]
    assert not any("Chicago" in t for t in every), "stories that do not name the area stay out"
    assert not any("arrested" in t for t in every), "crime stays out of the town desks"
    health = page.evaluate("DB_APP.state().health")
    assert health["local-news"]["local"]["state"] == "IL" and health["local-news"]["local"]["items"] == 3
    assert not any(c.get("unchecked") for c in by.values()), "the local stations answered, so the desks were checked"
    page.click("#briefview summary:has-text('Sources and filters')")
    assert "3 from local stations naming your area" in page.inner_text("#briefview")
    assert errors == []
    ctx.close()
    # Outside the US there is no state file to read.
    state2 = dict(state, config=dict(state["config"], reader=dict(reader, region="Ontario")))
    ctx, page, errors = open_page(browser, http_app, calls=[], gdelt_status=429, state=state2)
    asked.clear()
    page.route("**/data/local/*.json", lambda r: (asked.append(1), r.fulfill(status=404, body="")))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    assert asked == [] and errors == []
    ctx.close()


CALENDAR_ROWS = [[(101, "Harvest Night Market", 18, "Town Square", "https://events.example.com/market"),
                  (102, "Library Story Time", 10, "Main Library", "https://www.facebook.com/events/1")],
                 [(201, "Community Choir Rehearsal", 19, "Grace Hall", "https://choir.example.com")],
                 [(301, "Pumpkin Walk", None, "Riverside Park", "https://walk.example.com")]]


def calendar_week(rows=None, town="Example City, FL"):
    """A CitySpark answer for the next days, one list of events per day, made from invented events."""
    rows = CALENDAR_ROWS if rows is None else rows
    day = datetime.now(timezone.utc).date() + timedelta(days=1)
    value = []
    for k, evs in enumerate(rows):
        d = day + timedelta(days=k)
        out = []
        for pid, name, hour, venue, url in evs:
            local = "%sT%02d:00:00Z" % (d.isoformat(), hour or 0)
            utc = None if hour is None else "%sT%02d:00:00Z" % (d.isoformat(), (hour + 5) % 24)
            out.append({"PId": pid, "Name": name, "DateStart": local, "StartUTC": utc, "AllDay": hour is None, "HasTime": hour is not None,
                        "Venue": venue, "CityState": town, "Summary": name + " for all ages.", "PrimaryUrl": url,
                        "LargeImg": "", "MediumImg": ""})
        value.append({"Date": d.isoformat(), "TotalCount": len(out), "Events": out})
    return {"Success": True, "Value": value}


def events_brief(browser, http_app, answer):
    """Builds a Things to Do brief for Example City, Florida, with every calendar question
    answered by answer(body). Returns (ctx, page, errors, asked)."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    cfg = {"version": 1, "reader": {"location": "Example City", "region": "Florida", "local_terms": []},
           "categories": [pick["local-events"]], "delivery": {"time": "06:15", "timezone": "America/Chicago", "channels": ["issue"]},
           "weather": {"enabled": False, "place": "Example City, Florida", "latitude": 30.25, "longitude": -85.65, "units": "fahrenheit"}}
    state = {"version": 1, "tab": "brief", "setup_done": True, "config": cfg}
    ctx, page, errors = open_page(browser, http_app, calls=[], gdelt_status=429, state=state)
    page.route("**/data/calendars.js", lambda r: r.fulfill(status=200, body=(ROOT / "tests" / "fixtures" / "calendars.js").read_text(),
                                                           headers={"content-type": "text/javascript"}))
    page.reload()
    asked = []

    def calendar(route):
        req = route.request
        if req.method == "OPTIONS":
            return route.fulfill(status=204, headers=dict(CORS, **{"access-control-allow-headers": "content-type", "access-control-allow-methods": "POST"}))
        body = json.loads(req.post_data)
        asked.append((req.method, req.url.rsplit("/", 1)[1], body))
        return route.fulfill(status=200, body=json.dumps(answer(body)), headers=dict(CORS, **{"content-type": "application/json"}))
    page.route("https://portal.cityspark.com/**", calendar)
    page.route("**/data/local/*.json", lambda r: r.fulfill(status=404, body=""))
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    return ctx, page, errors, asked


def test_things_to_do_lists_the_week_from_the_nearest_station_calendar(browser, http_app):
    week = calendar_week()
    ctx, page, errors, asked = events_brief(browser, http_app, lambda body: week)
    assert [a[:2] for a in asked] == [("POST", "ExampleTV")] * 2, "the nearest calendar only: the town, then the area around it"
    assert [a[2]["distance"] for a in asked] == [5, 20]
    body = asked[1][2]
    assert (body["lat"], body["lng"], body["distance"], body["daysToLoad"]) == (30.25, -85.65, 20, 7)
    assert "Example City" not in json.dumps(asked), "only the rounded map position leaves the browser"
    items = page.evaluate("DB_APP.state().brief.categories[0].items")
    assert [i["title"] for i in items] == ["Harvest Night Market", "Community Choir Rehearsal", "Pumpkin Walk", "Library Story Time"]
    assert items[0]["url"] == "https://events.example.com/market", "the organizer's page"
    assert items[3]["url"].startswith("https://www.example.com/events/#/details/library-story-time/102/"), "a social-only event opens on the calendar"
    assert items[2]["event"]["all_day"] is True and items[0]["source"] == "WEXA community calendar"
    health = page.evaluate("DB_APP.state().health")["local-events"]
    assert health["events"]["calendars"] == ["WEXA"] and health["events"]["error"] == ""
    frame = page.frame_locator("iframe.page")
    assert frame.locator("ul.items span.pill.ev").count() == 4
    assert "Town Square, Example City, FL" in frame.locator("main").inner_text()
    assert "powered by CitySpark" in frame.locator("footer").inner_text()
    page.click("#briefview summary:has-text('Sources and filters')")
    assert "4 events from WEXA calendars" in page.inner_text("#briefview")
    assert errors == []
    ctx.close()


def test_the_towns_own_events_lead_things_to_do(browser, http_app):
    """A busy calendar in a bigger town nearby cannot crowd out the reader's own town: the
    calendar is asked for the town first, and the wider area only fills what is left."""
    town = calendar_week([[(501, "Chamber Mentorship Mixer", 17, "Chamber Office", "https://chamber.example.com/mixer")],
                          [(502, "Saturday Farmers Market", 8, "High School", "https://market.example.com")]])
    area = calendar_week([[(601, "Theatre Matinee", 14, "Bay Theatre", "https://theatre.example.com/matinee"),
                           (501, "Chamber Mentorship Mixer", 17, "Chamber Office", "https://chamber.example.com/mixer")],
                          [(602, "Harbor Boat Parade", 18, "City Harbor", "https://parade.example.com")]], town="Bigger Town, FL")
    ctx, page, errors, asked = events_brief(browser, http_app, lambda body: town if body["distance"] == 5 else area)
    assert [a[2]["distance"] for a in asked] == [5, 20]
    titles = [i["title"] for i in page.evaluate("DB_APP.state().brief.categories[0].items")]
    assert titles == ["Chamber Mentorship Mixer", "Saturday Farmers Market", "Theatre Matinee", "Harbor Boat Parade"], titles
    assert errors == []
    ctx.close()


def test_a_town_with_a_full_week_asks_once(browser, http_app):
    week = calendar_week([[(700 + 10 * d + k, "Town Event %d-%d" % (d, k), 9 + k, "Town Hall", "https://town.example.com/e%d%d" % (d, k))
                           for k in range(3)] for d in range(4)])
    ctx, page, errors, asked = events_brief(browser, http_app, lambda body: week)
    assert [a[2]["distance"] for a in asked] == [5], "twelve events in the town already fill the brief"
    assert len(page.evaluate("DB_APP.state().brief.categories[0].items")) == 5
    assert errors == []
    ctx.close()


def test_a_slow_news_index_cannot_hold_the_brief(browser, http_app):
    """Past the search budget, the remaining searches are skipped and the brief goes out."""
    calls = []
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    state = {"version": 1, "tab": "brief", "setup_done": True,
             "config": {"version": 1, "categories": [dict(pick["defense-ai"], feeds=[], topic_feeds=[])]}}
    p, b = browser
    ctx = b.new_context(viewport={"width": 1100, "height": 900})
    ctx.add_init_script("window.DB_COLLECT_GAP = 0; window.DB_COLLECT_SEARCH_BUDGET = 0;")
    ctx.add_init_script("if (window.top === window && !localStorage.getItem('db.state.v1')) localStorage.setItem('db.state.v1', %s);"
                        % json.dumps(json.dumps(state)))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    route_world(page, calls)
    page.route("**/data/news-cache.json", lambda r: r.fulfill(status=404, body=""))
    page.goto(http_app)
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    qs = page.evaluate("DB_APP.state().health['defense-ai'].queries")
    assert qs and all(q["error"].startswith("skipped: the news index was slow") for q in qs), qs
    assert not [c for c in calls if c not in ("feed", "forecast")], "no search was sent"
    assert page.evaluate("DB_APP.state().brief.categories[0].unchecked") is True
    assert errors == []
    ctx.close()


def test_a_tab_left_open_across_a_release_reloads_once_and_then_builds(browser, http_app):
    """The site serves a newer version than the page loaded: the brief button reloads the
    page once for it, and the brief is built after the reload. No reload loop."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    state = {"version": 1, "tab": "brief", "setup_done": True,
             "config": {"version": 1, "categories": [dict(pick["defense-ai"], feeds=[], topic_feeds=[])]}}
    p, b = browser
    ctx = b.new_context(viewport={"width": 1100, "height": 900})
    ctx.add_init_script("window.DB_COLLECT_GAP = 0; window.DB_VERSION_CHECK = true;")
    ctx.add_init_script("if (window.top === window && !localStorage.getItem('db.state.v1')) localStorage.setItem('db.state.v1', %s);"
                        % json.dumps(json.dumps(state)))
    page = ctx.new_page()
    errors, loads = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("load", lambda: loads.append(1))
    route_world(page, [])
    page.route("**/sw.js", lambda r: r.fulfill(status=200, body='const VERSION = "db-v9.9.9";', headers={"content-type": "text/javascript"}))
    page.route("**/data/news-cache.json", lambda r: r.fulfill(status=404, body=""))
    page.goto(http_app)
    page.wait_for_selector("button:has-text(\"Get today's brief\")")
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    assert len(loads) == 2, "one reload for the new version"
    assert page.evaluate("sessionStorage.getItem('db.reloaded_for')") == "9.9.9"
    assert page.evaluate("DB_APP.state().brief.categories[0].id") == "defense-ai", "the brief was built after the reload"
    assert page.evaluate("DB_APP.state().brief_version") == page.evaluate("DB_ENGINE.VERSION")
    # Still older than the site after the reload: the next brief does not reload again.
    page.click("button:has-text('Check for newer stories')")
    page.wait_for_function("!document.querySelector('#status.busy')", timeout=60000)
    assert len(loads) == 2
    assert errors == []
    ctx.close()


def test_choices_saved_before_email_was_removed_review_without_a_warning(browser):
    """Settings from version 0.1.0 list email as a delivery channel; the review shows no
    email warning, and the saved choices lose the retired channel."""
    state = {"version": 1, "tab": "setup", "step": 8, "setup_done": False,
             "config": {"version": 1, "delivery": {"time": "06:15", "timezone": "America/Chicago", "channels": ["issue", "email"]},
                        "email": {"to": ["someone@example.com"]},
                        "categories": [{"id": "net", "name": "Network", "queries": ['"zero trust"'], "require": [["zero trust"]]}]}}
    ctx, page, errors = open_page(browser, APP, state=state)
    page.wait_for_selector("text=Review and save")
    text = page.inner_text("main") if page.query_selector("main") else page.inner_text("body")
    assert "email" not in text.lower(), "no warning about the retired email channel"
    assert page.evaluate("DB_APP.state().config.delivery.channels") == ["issue"]
    assert "email" not in page.evaluate("Object.keys(DB_APP.state().config)")
    assert errors == []
    ctx.close()


def test_put_the_categories_in_order(browser):
    """The third question lists the chosen categories with up, down and to-the-top
    buttons; the order is saved, the page stays put and the focus stays on the moved row."""
    ctx, page, errors = open_page(browser, APP)
    page.wait_for_selector(".hero")
    page.click("button:has-text('Next question')")
    page.click("button:has-text('Next question')")
    assert page.inner_text(".interview h2") == "Put them in order"
    ids = page.evaluate("DB_APP.state().config.categories.map(c => c.id)")
    assert len(ids) >= 4 and page.locator("ol.order li").count() == len(ids)
    last = ids[-1]
    assert page.is_disabled("#up-o-" + ids[0]) and page.is_disabled("#down-o-" + last)
    page.locator("#top-o-" + last).scroll_into_view_if_needed()
    y = page.evaluate("window.scrollY")
    page.click("#top-o-" + last)
    assert page.evaluate("DB_APP.state().config.categories.map(c => c.id)") == [last] + ids[:-1]
    assert page.evaluate("document.activeElement.id") == "down-o-" + last, "at the top, the focus moves to the button that still works"
    assert abs(page.evaluate("window.scrollY") - y) < 5, "the page stays where it was"
    assert "is now number 1 of %d" % len(ids) in page.inner_text("#orderstatus")
    page.keyboard.press("Enter")  # the focused Down button moves it back down one place
    assert page.evaluate("DB_APP.state().config.categories.map(c => c.id)")[:2] == [ids[0], last]
    assert page.evaluate("document.activeElement.id") == "down-o-" + last
    assert page.inner_text("ol.order li >> nth=1").split("\n")[0].strip() == "2"
    # The saved order survives a reload and shows on the review.
    page.reload()
    page.wait_for_selector("ol.order")
    assert page.evaluate("DB_APP.state().config.categories.map(c => c.id)")[:2] == [ids[0], last]
    page.click(".stepper button[aria-label^='Question 9']")
    rows = page.inner_text("table.summary")
    assert "Order" in rows and "most important first" in rows
    assert errors == []
    ctx.close()


def test_the_brief_says_when_it_was_built(browser):
    """An earlier brief on screen says when it was built, in the reader's time zone, on the
    status line, above the page and inside the page."""
    from dailybrief.jsdata import load_js_json
    sample = load_js_json(ROOT / "app" / "data" / "sample.js", "DB_SAMPLE")
    brief = dict(sample["brief"], source="web", date="2026-10-23", generated_at="2026-10-23T11:16:00Z")
    cfg = dict(sample["settings"], delivery={"time": "06:15", "timezone": "America/Chicago", "channels": ["issue"]})
    state = {"version": 1, "tab": "brief", "setup_done": True, "config": cfg, "brief": brief, "health": None}
    ctx, page, errors = open_page(browser, APP, state=state)
    page.wait_for_selector("#status")
    when = "Friday, October 23, 2026 at 6:16 AM CDT"
    assert page.inner_text("#status") == "Not built yet today. The page below was built " + when + "."
    assert ("Built " + when + ".") in page.inner_text("#builtline")
    frame = page.frame_locator("iframe.page")
    assert frame.locator("p.built").inner_text() == "Built " + when
    assert errors == []
    ctx.close()


def test_countdown_question_takes_several_ideas_as_tick_boxes(browser, http_app):
    """Ideas are tick boxes: nothing is ticked at first, each ticked idea becomes its own
    countdown (a personal one once its date is picked), unticking removes it, at most four,
    and an old single countdown in saved settings becomes the first one."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    state = {"version": 1, "config": {"version": 1, "reader": {"location": "Springfield", "region": "Illinois"},
                                      "categories": [pick["federal-retirement"], pick["politics"], pick["travel"]],
                                      "countdown": {"enabled": True, "label": "Days to the reunion", "date": "2099-07-04", "start": "",
                                                    "milestones": []}}}
    ctx, page, errors = open_page(browser, http_app, state=state)
    page.wait_for_selector(".stepper")
    page.click(".stepper button[aria-label*='countdowns']")
    page.wait_for_selector("#ideas")
    cds = lambda: page.evaluate("DB_APP.state().config.countdowns")
    assert [c["label"] for c in cds()] == ["Days to the reunion"], "the old single countdown carried over"
    assert page.evaluate("'countdown' in DB_APP.state().config") is False
    fits = page.eval_on_selector_all("#ideasfit input[type=checkbox]", "xs => xs.map(x => [x.id, x.checked])")
    assert fits == [["ideachk-federal-retirement", False], ["ideachk-open-season", False], ["ideachk-election", False],
                    ["ideachk-trip", False]], "nothing ticked until the reader ticks it"
    assert page.locator("#ideasmore #ideachk-medicare").count() == 1 and page.locator("#ideasfit #ideachk-medicare").count() == 0
    # Two fixed ideas at once.
    page.check("#ideachk-election")
    page.check("#ideachk-open-season")
    assert [c.get("idea") for c in cds()] == [None, "election", "open-season"]
    assert "Added " in page.inner_text("#ideastatus")
    assert page.locator(".cdedit").count() == 3, "each countdown has its own fields"
    # A personal idea waits for its date.
    page.check("#ideachk-federal-retirement")
    assert len(cds()) == 3 and page.evaluate("document.activeElement.id") == "ideadate-federal-retirement"
    target = (datetime.now() + timedelta(days=300)).strftime("%Y-%m-%d")
    page.fill("#ideadate-federal-retirement", target)
    page.dispatch_event("#ideadate-federal-retirement", "change")
    fed = [c for c in cds() if c.get("idea") == "federal-retirement"][0]
    assert (fed["label"], fed["date"]) == ("Days to retirement", target) and len([m for m in fed["milestones"] if not m["note"]]) == 3
    assert fed["dates_added"] is True, "the federal dates come along"
    # Four is the limit: the rest of the boxes cannot be ticked until one goes.
    assert len(cds()) == 4 and page.is_disabled("#ideachk-trip") and not page.is_disabled("#ideachk-election")
    page.uncheck("#ideachk-election")
    assert [c.get("idea") for c in cds()] == [None, "open-season", "federal-retirement"]
    assert "Removed Days to Election Day" in page.inner_text("#ideastatus") and not page.is_disabled("#ideachk-trip")
    # Remove one from its own fields; its box unticks.
    page.click("#cdremove-1")
    assert [c.get("idea") for c in cds()] == [None, "federal-retirement"] and not page.is_checked("#ideachk-open-season")
    # The review lists every countdown, and the settings are valid.
    assert page.evaluate("DB_ENGINE.validateConfig(DB_APP.state().config).errors") == []
    page.click(".stepper button[aria-label^='Question 9']")
    rows = page.inner_text("table.summary")
    assert "Countdowns" in rows and "Days to the reunion on 2099-07-04" in rows and "Days to retirement on " + target in rows
    assert errors == []
    ctx.close()


def test_countdown_ideas_and_saved_countdowns_never_double_up(browser, http_app):
    """A countdown saved twice loads once; one saved before ideas carried ids still ticks its
    idea, so ticking that idea cannot add a second copy; and only one retirement idea shows."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    season = {"label": "Days to Federal Benefits Open Season", "date": "2099-11-09", "start": "", "milestones": []}
    state = {"version": 1, "config": {"version": 1, "reader": {"location": "Springfield", "region": "Illinois"},
                                      "categories": [pick["federal-retirement"], pick["retirement-planning"]],
                                      "countdowns": [season, dict(season), {"label": "Days to retirement", "date": "2099-12-31", "milestones": []}]}}
    ctx, page, errors = open_page(browser, http_app, state=state)
    page.wait_for_selector(".stepper")
    page.click(".stepper button[aria-label*='countdowns']")
    page.wait_for_selector("#ideas")
    cds = lambda: page.evaluate("DB_APP.state().config.countdowns.map(c => c.label)")
    assert cds() == ["Days to Federal Benefits Open Season", "Days to retirement"], "the saved copy loads once"
    assert page.is_checked("#ideachk-open-season") and page.is_checked("#ideachk-federal-retirement")
    labels = page.eval_on_selector_all("#ideas .idearow label b", "xs => xs.map(x => x.textContent.toLowerCase())")
    assert len(labels) == len(set(labels)) and labels.count("days to retirement") == 1, labels
    assert page.locator("#ideachk-retirement").count() == 0
    page.uncheck("#ideachk-open-season")
    assert cds() == ["Days to retirement"]
    page.check("#ideachk-open-season")
    page.uncheck("#ideachk-federal-retirement")
    page.check("#ideachk-federal-retirement")
    page.fill("#ideadate-federal-retirement", "2099-12-31")
    page.dispatch_event("#ideadate-federal-retirement", "change")
    # Ticked again, the idea is rebuilt from today's date: during Open Season (mid November to
    # mid December) it reads "Days left in ...", so this check failed when run on 2026-11-27.
    got = cds()
    assert len(got) == 2 and "Days to retirement" in got, got
    assert set(got) - {"Days to retirement"} <= {"Days to Federal Benefits Open Season", "Days left in Federal Benefits Open Season"}, got
    assert errors == []
    ctx.close()


SHARE_STUB = """
window.__shared = [];
window.__shareMode = 'ok';
Object.defineProperty(navigator, 'canShare', { configurable: true, value: d => !!(d && d.files && d.files.length) });
Object.defineProperty(navigator, 'share', { configurable: true, value: d => {
  if (window.__shareMode === 'cancel') return Promise.reject(new DOMException('cancelled', 'AbortError'));
  return Promise.all(d.files.map(f => f.text())).then(texts => {
    window.__shared.push({ title: d.title, text: d.text, files: d.files.map((f, i) => ({ name: f.name, type: f.type, html: texts[i] })) });
  });
} });
"""


def test_email_this_brief_hands_the_page_to_the_mail_app(browser, http_app):
    """Email this brief opens the device's share menu with the page attached and the brief
    as the message; cancelling does nothing; without file sharing the page is saved and a
    new email opens with the subject and the start of the brief. Nothing is sent from here."""
    lib = json.loads((ROOT / "app" / "data" / "library.js").read_text().split("= ", 1)[1].rstrip().rstrip(";"))
    pick = {c["id"]: c for c in lib["categories"]}
    state = {"version": 1, "tab": "brief", "setup_done": True,
             "config": {"version": 1, "reader": {"location": "Springfield", "region": "Illinois"},
                        "categories": [pick["world-news"], pick["markets-economy"]]}}
    p, b = browser
    ctx = b.new_context(viewport={"width": 1100, "height": 900})
    ctx.add_init_script("window.DB_COLLECT_GAP = 0;")
    ctx.add_init_script("if (window.top === window && !localStorage.getItem('db.state.v1')) localStorage.setItem('db.state.v1', %s);" % json.dumps(json.dumps(state)))
    ctx.add_init_script("if (window.top === window) {" + SHARE_STUB + "}")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    route_world(page, [], 200)
    page.route("**/data/local/*.json", lambda r: r.fulfill(status=404, body=""))
    page.goto(http_app)
    page.click("button:has-text(\"Get today's brief\")")
    page.wait_for_selector("iframe.page", timeout=60000)
    date = page.evaluate("DB_APP.state().brief.date")
    subject = page.inner_text("#briefview h2")
    page.click("#emailbrief")
    page.wait_for_function("window.__shared.length === 1")
    got = page.evaluate("window.__shared[0]")
    assert got["title"] == subject and got["text"].startswith("Today's Daily Brief is attached as daily-brief-%s.html" % date)
    f = got["files"][0]
    assert (f["name"], f["type"]) == ("daily-brief-%s.html" % date, "text/html") and "<html" in f["html"] and subject in f["html"]
    assert "Handed to your app" in page.inner_text("#toast")
    # Cancelling the share menu does nothing else.
    page.evaluate("window.__shareMode = 'cancel'; window.__mail = []; DB_SERVICES.mailDraft = (s, t) => window.__mail.push([s, t]); true")
    page.click("#emailbrief")
    page.wait_for_timeout(300)
    assert page.evaluate("window.__mail.length") == 0 and page.evaluate("window.__shared.length") == 1
    # No file sharing (Firefox on a computer): the page is saved and a new email opens.
    page.evaluate("delete navigator.share; delete navigator.canShare; Object.defineProperty(navigator, 'share', { configurable: true, value: undefined }); true")
    with page.expect_download() as dl:
        page.click("#emailbrief")
    assert dl.value.suggested_filename == "daily-brief-%s.html" % date
    mail = page.evaluate("window.__mail")
    assert len(mail) == 1 and mail[0][0] == subject and len(mail[0][1]) <= 1800
    assert mail[0][1].startswith("Today's Daily Brief is attached as daily-brief-%s.html" % date)
    assert "attach the saved page" in page.inner_text("#toast")
    assert errors == []
    ctx.close()


def test_mail_draft_builds_an_email_link_without_attachments(browser):
    ctx, page, errors = open_page(browser, APP)
    page.wait_for_selector(".hero")
    href = page.evaluate("""(() => { let h = ''; const c = HTMLAnchorElement.prototype.click;
        HTMLAnchorElement.prototype.click = function () { h = this.href; };
        try { DB_SERVICES.mailDraft('Daily Brief - 3-Item SITREP | 2026-10-25', 'Line one\\nLine & two'); } finally { HTMLAnchorElement.prototype.click = c; }
        return h; })()""")
    assert href == "mailto:?subject=Daily%20Brief%20-%203-Item%20SITREP%20%7C%202026-10-25&body=Line%20one%0ALine%20%26%20two"
    assert page.evaluate("typeof DB_SERVICES.shareFile") == "function"
    assert errors == []
    ctx.close()


def test_a_saved_federal_retirement_countdown_gets_the_federal_dates_once(browser, http_app):
    """A federal retirement countdown saved before 0.13.0 gains the Open Season and leave
    year dates when the page opens, once: a date the reader then removes stays removed."""
    target = (datetime.now() + timedelta(days=500)).strftime("%Y-%m-%d")
    state = {"version": 1, "config": {"version": 1, "reader": {"location": "Springfield", "region": "Illinois"},
                                      "countdowns": [{"label": "Days to retirement", "date": target, "idea": "federal-retirement",
                                                      "milestones": [{"date": target[:4] + "-01-01", "label": "My own step", "note": ""}]}]}}
    ctx, page, errors = open_page(browser, http_app, state=state)
    page.wait_for_selector(".stepper")
    got = page.evaluate("DB_APP.state().config.countdowns[0]")
    labels = [m["label"] for m in got["milestones"]]
    assert labels[0] == "My own step" and got["dates_added"] is True
    assert any(l.startswith("Final Open Season as an employee opens") for l in labels), labels
    assert any(l.startswith("Leave year") for l in labels), labels
    assert all(m["note"] for m in got["milestones"][1:]), "each date names its rule"
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('db.state.v1'));
        st.config.countdowns[0].milestones = st.config.countdowns[0].milestones.filter(m => !/^Leave year/.test(m.label));
        localStorage.setItem('db.state.v1', JSON.stringify(st)); }""")
    page.reload()
    page.wait_for_selector(".stepper")
    after = page.evaluate("DB_APP.state().config.countdowns[0].milestones.map(m => m.label)")
    assert not any(l.startswith("Leave year") for l in after)
    assert len(after) == len(labels) - len([l for l in labels if l.startswith("Leave year")])
    assert errors == []
    ctx.close()


def test_saved_countdowns_lose_steps_that_assumed_eligibility(browser, http_app):
    """A countdown saved with the old Social Security or FSAFEDS steps loads without them;
    the reader's own steps stay."""
    steps = [{"date": "2099-01-01", "label": "Ask HR for a retirement estimate", "note": ""},
             {"date": "2099-09-02", "label": "Apply for Social Security if it starts then (up to 4 months ahead)", "note": ""},
             {"date": "2099-10-01", "label": "My own step", "note": ""}]
    state = {"version": 1, "config": {"version": 1, "reader": {"location": "Springfield", "region": "Illinois"},
                                      "countdowns": [{"label": "Days to retirement", "date": "2099-12-31", "idea": "federal-retirement",
                                                      "dates_added": True, "milestones": steps}]}}
    ctx, page, errors = open_page(browser, http_app, state=state)
    page.wait_for_selector(".stepper")
    got = page.evaluate("DB_APP.state().config.countdowns[0].milestones.map(m => m.label)")
    assert got == ["Ask HR for a retirement estimate", "My own step"]
    page.reload()
    page.wait_for_selector(".stepper")
    assert page.evaluate("JSON.parse(localStorage.getItem('db.state.v1')).config.countdowns[0].milestones.length") == 2, "saved that way"
    assert errors == []
    ctx.close()

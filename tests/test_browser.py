"""The built pages in a real browser, against the real API and database.

    (cd frontend && npm ci && npm run build)
    uv run playwright install chromium
    uv run pytest -m browser
"""

import os
import re
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import text

from app.config import get_settings
from app.main import create_app
from tests.media import Sub, srt
from tests.test_api import data  # noqa: F401
from tests.test_scan import SCAN, drain, scan

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def url(database):
    assert Path("frontend/dist/index.html").is_file(), "build the frontend first"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(create_app(), log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]})
        thread.start()
        deadline = time.monotonic() + 15
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        server.should_exit = True
        thread.join(10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(s, url, browser):
    context = browser.new_context(base_url=url, color_scheme="light")
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    yield page
    context.close()
    assert problems == []


def assert_header_fits(page, width):
    """The menu and the icons share one line, and nothing sticks out."""
    page.set_viewport_size({"width": width, "height": 600})
    menu = page.get_by_role("navigation", name="Main").bounding_box()
    icon = page.get_by_role("link", name="Documentation").bounding_box()
    assert icon["y"] < menu["y"] + menu["height"] / 2 < icon["y"] + icon["height"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_links_to_the_docs(page):
    page.goto("/settings")
    docs = "https://docs.babelcue.com/"
    for name, address in [
        ("Documentation", docs), ("What each setting does", docs + "settings/"),
        ("What to do", docs + "troubleshooting/#it-says-that-no-worker-is-running"),
    ]:
        expect(page.get_by_role("link", name=name)).to_have_attribute("href", address)
    expect(page.get_by_role("link", name="Babelcue on GitHub")).to_be_visible()


@pytest.mark.parametrize("version, shown, name, address", [
    ("2026.12.0", "2026.12.0", "Release notes", "releases/tag/v2026.12.0"),
    ("edge", "Latest development version (abc1234)", "What changed", "commits/abc12345"),
    ("", "Built from source", "Release notes", "releases"),
])
def test_version_links_to_its_notes(page, version, shown, name, address):
    said = {"version": version, "revision": "abc12345"}
    page.route("**/api/version", lambda r: r.fulfill(json=said))
    page.goto("/settings")
    expect(page.get_by_text(shown)).to_be_visible()
    expect(page.get_by_role("link", name=name)).to_have_attribute(
        "href", f"https://github.com/joe-eklund/babelcue/{address}")


def titles(page):
    return page.locator("tbody tr td:first-child")


@pytest.mark.usefixtures("data")
def test_filters_search_and_links(page):
    page.goto("/")
    page.get_by_role("link", name=re.compile("^Missing")).first.click()
    expect(titles(page)).to_have_text(["Alpha One"])
    page.get_by_role("button", name="Clear filters").click()
    expect(titles(page)).to_have_count(3)

    page.get_by_role("button", name="Show all").click()
    expect(titles(page)).to_have_count(5)
    page.get_by_role("searchbox").fill("gamma")
    expect(titles(page)).to_have_text(["Gamma"])
    page.reload()  # filters live in the address
    expect(page.get_by_role("searchbox")).to_have_value("gamma")
    expect(titles(page)).to_have_text(["Gamma"])

    titles(page).get_by_role("link").click()
    expect(page.get_by_role("heading", name="Gamma")).to_be_visible()


@pytest.mark.usefixtures("data")
def test_dismiss_and_undo(page):
    page.goto("/titles")
    expect(titles(page)).to_have_count(3)
    page.get_by_role("button", name="Decide on Alpha One").click()
    page.get_by_label("Reason (optional)").fill("No foreign dialogue")
    page.get_by_role("button", name="Save").click()
    expect(titles(page)).to_have_count(2)

    page.get_by_role("button", name="Dismissed", exact=True).click()
    titles(page).get_by_role("link", name="Alpha One").click()
    expect(page.get_by_text("No foreign dialogue ·")).to_be_visible()
    page.get_by_role("button", name="Undo").click()
    expect(page.get_by_role("button", name="Undo")).to_have_count(0)
    page.get_by_role("link", name="Titles").click()
    expect(titles(page)).to_have_count(3)


def test_scan_from_the_button(page, library, make_worker):
    library.text("A (2001).mkv", "broken")
    worker = make_worker()
    worker.maintain()  # the heartbeat
    page.goto("/")
    page.get_by_role("button", name="Scan library").click()
    expect(page.get_by_role("heading", name="Scan is queued")).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("Rescan|Scan library"))).to_be_disabled()

    assert drain(worker, [SCAN]) == 1
    expect(page.get_by_role("heading", name="Reading tracks")).to_be_visible()
    expect(page.get_by_role("button", name="Rescan")).to_be_enabled()
    assert drain(worker) == 1
    expect(page.get_by_role("heading", name=re.compile("^Last scan finished"))).to_be_visible()
    expect(page.get_by_text("1 of 1 files read · 1 new")).to_be_visible()
    next_scan = page.get_by_text(re.compile(r"^Next scan .*\d"))
    expect(next_scan).to_be_visible()
    page.get_by_role("button", name="Pause").click()
    expect(page.get_by_role("heading", name="Scans are paused")).to_be_visible()
    expect(next_scan).to_have_count(0)
    page.get_by_role("button", name="Continue").click()
    expect(next_scan).to_be_visible()


def test_changes(page, library, make_worker):
    library.video("Alpha (2001).mkv")
    library.video("Beta (2002) 720p.mkv", subs=[Sub()])
    gone = library.video("Gamma (2003).mkv")
    worker = make_worker()
    page.goto("/history")
    expect(page.get_by_text("Nothing yet.")).to_be_visible()
    scan(worker)
    drain(worker)
    library.text("Alpha (2001).en.forced.srt", srt(4))
    (library.root / "Beta (2002) 720p.mkv").unlink()
    library.video("Beta (2002) 1080p.mkv")
    gone.unlink()
    library.video("Delta (2004).mkv")
    scan(worker)
    page.goto("/")
    page.get_by_role("link", name="2 new, 1 changed, 2 gone in the last scan").click()
    row = page.get_by_role("row", name=re.compile("^Alpha"))
    expect(row).to_contain_text("Checking…")
    drain(worker)
    page.reload()
    expect(page.get_by_text("1 new, 1 changed, 1 replaced, 1 gone")).to_be_visible()
    expect(row).to_contain_text("Subtitle file added")
    expect(row).to_contain_text(re.compile("Missing.*OK"))
    expect(page.get_by_role("row", name=re.compile("^Gamma"))).to_contain_text("Was Missing")
    expect(page.get_by_text("3 files found")).to_be_visible()
    if shots := os.environ.get("SHOTS"):
        for scheme in ("light", "dark"):
            page.emulate_media(color_scheme=scheme)
            for width in (1100, 375):
                page.set_viewport_size({"width": width, "height": 800})
                page.screenshot(path=f"{shots}/c-{scheme}-{width}.png", full_page=True)
    for width in (320, 640):
        assert_header_fits(page, width)
    page.set_viewport_size({"width": 1100, "height": 800})
    page.get_by_role("button", name="Needs attention").click()
    expect(page.locator("tbody tr")).to_have_count(2)
    page.get_by_role("link", name="Beta (2002)").click()
    changes = page.locator("section", has=page.get_by_role(
        "heading", name="History"))
    # The change and the read that followed it, newest first.
    expect(changes.locator("li")).to_contain_text(["Read tracks: done", "Replaced"])
    expect(changes).to_contain_text("Before: Beta (2002) 720p.mkv")
    if shots:
        page.screenshot(path=f"{shots}/c-file.png", full_page=True)
    changes.get_by_role("link").click()
    expect(changes).to_contain_text("Now: Beta (2002) 1080p.mkv")


def test_history_of_a_big_scan(page, library, make_worker):
    library.text("First (2001).mkv", "x")
    worker = make_worker()
    scan(worker)
    for n in range(1, 13):
        library.text(f"Movie {n:02} (2001).mkv", "x")
        library.text(f"Show/Show S01E{n:02}.mkv", "x")
    scan(worker)
    drain(worker)
    page.goto("/history")
    expect(page.get_by_role("heading", name=re.compile("^Scan of"))).to_have_count(2)
    page.get_by_role("link", name="Show all 24 files of this scan").click()
    rows = page.locator("tbody tr")
    expect(rows).to_have_count(13)
    show = page.get_by_role("button", name="Show, 12 episodes")
    expect(rows.first).to_contain_text("12 Error")
    show.click()
    expect(rows).to_have_count(25)
    expect(rows.nth(1)).to_contain_text("Show S01E01")
    page.set_viewport_size({"width": 320, "height": 900})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="All scans").click()
    expect(page.get_by_role("heading", name="History")).to_be_visible()


def test_subtitle_with_a_different_name(page, library, make_worker):
    library.video("Good (2009)/Good (2009) 1080p.mkv")
    library.text("Good (2009)/Good (2009) 720p.en.forced.srt", srt(5))
    library.video("Movie (2010)/Movie (2010) 1080p.mkv")
    late = "\n".join(f"{n}\n00:0{n}:00,000 --> 00:0{n}:01,000\nLine\n" for n in range(1, 5))
    library.text("Movie (2010)/Movie (2010) 720p.en.forced.srt", late)
    for name in ("4K", "1080p"):
        library.video(f"Two (2011)/Two (2011) {name}.mkv")
    library.text("Two (2011)/en.srt", srt(5))
    library.video("Plain (2012)/Plain (2012).mkv")
    worker = make_worker()
    scan(worker)
    drain(worker)
    page.goto("/titles")
    chip = page.get_by_role("button", name="Subtitle with a different name")
    chip.click()
    expect(titles(page)).to_have_text(["Good (2009)", "Movie (2010)"])
    page.get_by_role("link", name="Good (2009)").click()
    expect(page.get_by_text("Good (2009) 1080p.en.forced.srt", exact=True)).to_be_visible()
    page.go_back()
    page.get_by_role("link", name="Movie (2010)").click()
    expect(page.get_by_text("Check that Movie (2010) 720p.en.forced.srt fits")).to_be_visible()
    expect(page.get_by_text("rename it to")).to_have_count(0)
    late_lines = page.get_by_text("It has lines at 0:03:01, but the video ends at 0:00:0")
    expect(late_lines).to_be_visible()
    if shots := os.environ.get("SHOTS"):
        for width in (1100, 375):
            page.set_viewport_size({"width": width, "height": 900})
            page.screenshot(path=f"{shots}/n-{width}.png", full_page=True)
    page.set_viewport_size({"width": 320, "height": 900})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.go_back()
    chip.click()
    page.get_by_role("button", name="Two (2011)").click()
    page.get_by_role("link", name=re.compile("4K")).click()
    expect(page.get_by_text("en.srt is not counted")).to_be_visible()


@pytest.mark.usefixtures("data")
def test_scan_box_is_steady_while_looking_for_files(page, s):
    s.execute(text("INSERT INTO scan_run (files_seen) VALUES (5)"))
    s.execute(text("INSERT INTO job (type, state, priority) VALUES ('SCAN', 'running', 10)"))
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.commit()
    page.goto("/")
    box = page.get_by_role("region", name="Scan")
    expect(box.get_by_role("heading", name="Looking for files")).to_be_visible()
    heights = []
    for state in ("queued", "done", "queued"):  # a file is found, read, and the next one found
        s.execute(text("DELETE FROM job WHERE type = 'PROBE'"))
        s.execute(text("INSERT INTO job (type, state, priority, file_id) "
                       "VALUES ('PROBE', :state, 50, 1)"), {"state": state})
        s.commit()
        with page.expect_response(lambda r: r.url.endswith("/api/scan")):
            pass
        page.wait_for_timeout(200)
        expect(box.get_by_role("link", name="See the queue")).to_be_visible()
        expect(box.get_by_role("link", name="See the history")).to_be_visible()
        expect(box.get_by_role("progressbar", name="Scan running")).to_be_visible()
        heights.append(box.bounding_box()["height"])
    assert len(set(heights)) == 1


@pytest.mark.usefixtures("data")
def test_progress_on_every_page(page, s):
    s.execute(text("""
        INSERT INTO job (type, state, priority, finished_at)
        SELECT 'PROBE', 'done', 50, now() - make_interval(secs => 2 * g)
        FROM generate_series(1, 100) g"""))
    s.execute(text(
        "INSERT INTO job (type, file_id, priority) SELECT 'PROBE', generate_series(1, 7), 50"))
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.commit()
    running = page.get_by_role("link", name="Scanning: 7 files left to read, about a minute left")
    for path in ("/titles", "/settings", "/files/1"):
        page.goto(path)
        expect(running).to_have_text("7 left")
    assert_header_fits(page, 360)
    expect(running).to_be_visible()

    running.click()
    expect(page.get_by_text("about a minute left")).to_be_visible()
    expect(running).to_have_count(0)
    page.get_by_role("link", name="Settings").click()
    expect(running).to_be_visible()
    s.execute(text("UPDATE job SET state = 'done', finished_at = now()"))
    s.commit()
    expect(running).to_have_count(0)
    assert_header_fits(page, 320)


@pytest.mark.usefixtures("data")
def test_counting_is_shown_as_a_running_scan(page, s):
    s.execute(text("""
        INSERT INTO scan_run (state, started_at, finished_at)
        VALUES ('done', now() - interval '20 minutes', now() - interval '10 minutes')"""))
    s.execute(text("""
        INSERT INTO job (type, state, priority, file_id, created_at, finished_at)
        SELECT 'COUNT_PACKETS', CASE WHEN g > 5 THEN 'queued' ELSE 'done' END, 95, g,
            now() - interval '10 minutes',
            CASE WHEN g <= 5 THEN now() - make_interval(mins => g) END
        FROM generate_series(1, 7) g"""))
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.commit()
    page.goto("/")
    expect(page.get_by_role("heading", name="Counting subtitle lines")).to_be_visible()
    expect(page.get_by_text("5 of 7 files counted")).to_be_visible()
    expect(page.get_by_role("progressbar")).to_have_attribute("aria-valuenow", "71")
    page.get_by_role("link", name="Settings").click()
    status = page.get_by_role("link", name="Scanning: 2 files left to count subtitle lines in")
    expect(status).to_be_visible()


def test_time_zone(s, url, browser, monkeypatch):
    """With TZ, its times are shown even if the browser reports UTC. Without, the browser's."""
    s.execute(text("INSERT INTO scan_run (state, started_at, finished_at) VALUES "
                   "('done', '2026-12-26 18:00Z', '2026-12-26 18:13Z')"))
    s.commit()
    try:
        for tz, shown in (("America/Los_Angeles", "10:13"), ("", "6:13")):
            monkeypatch.setenv("TZ", tz)
            get_settings.cache_clear()
            context = browser.new_context(base_url=url, timezone_id="UTC", locale="en-US")
            page = context.new_page()
            page.goto("/")
            heading = page.get_by_role("heading", name=f"finished Dec 26, 2026, {shown}")
            expect(heading).to_be_visible()
            context.close()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_theme_is_kept(page):
    page.goto("/")
    root = page.locator("html")
    expect(root).not_to_have_class(re.compile("dark"))
    page.get_by_role("button", name="Theme: System").click()
    page.get_by_role("menuitemradio", name="Dark").click()
    expect(root).to_have_class(re.compile("dark"))
    page.reload()
    expect(root).to_have_class(re.compile("dark"))
    expect(page.get_by_role("button", name="Theme: Dark")).to_be_visible()


def test_pause_and_continue(page, library, make_worker):
    library.text("A (2001).mkv", "broken")
    worker = make_worker()
    worker.maintain()
    page.goto("/")
    page.get_by_role("button", name="Scan library").click()
    page.get_by_role("button", name="Pause").click()
    expect(page.get_by_role("heading", name="Scans are paused")).to_be_visible()
    expect(page.get_by_role("button", name="Scan library")).to_be_disabled()
    assert drain(worker, [SCAN]) == 0

    page.goto("/titles")
    paused = page.get_by_role("link", name="Scans are paused")
    expect(paused).to_have_text("Paused")
    assert_header_fits(page, 360)
    paused.click()
    page.set_viewport_size({"width": 320, "height": 900})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Continue").click()
    expect(page.get_by_role("heading", name="Scan is queued")).to_be_visible()
    assert drain(worker, [SCAN]) == 1


@pytest.mark.usefixtures("data")
def test_queue_shows_what_is_left(page, s):
    s.execute(text("UPDATE media_file SET size = 6000000000"))
    s.execute(text("""
        INSERT INTO job (type, state, file_id, priority, progress) VALUES
        ('COUNT_PACKETS', 'running', 1, 95, '{"done": 1500000000, "size": 6000000000,
            "per_second": 12000000, "reading": 0.2, "others": 0.75}'),
        ('COUNT_PACKETS', 'queued', 2, 95, NULL)"""))
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.commit()
    page.goto("/")
    expect(page.get_by_text("1.5 GB of 6.0 GB · 12.0 MB/s", exact=True)).to_be_visible()
    reason = page.get_by_text("is probably the forced one")
    expect(reason).to_be_hidden()
    if shots := os.environ.get("SHOTS"):
        s.execute(text("UPDATE worker_heartbeat SET gave_way_at = now() + interval '1 minute'"))
        s.commit()
        expect(page.get_by_text("Giving way to other programs")).to_be_visible()
        for width in (1100, 375):
            page.set_viewport_size({"width": width, "height": 520})
            page.screenshot(path=f"{shots}/o-{width}.png")
    page.get_by_text("Why is it counting?").click()
    expect(reason).to_be_visible()
    page.get_by_role("link", name="See the queue").click()
    expect(page.get_by_text("1.5 GB of 6.0 GB · 12.0 MB/s on average · reading 20% of the time · "
                            "other programs wait for the disks 75% of the time")).to_be_visible()
    expect(page.get_by_text("1 file is waiting · about 15 minutes left")).to_be_visible()
    expect(page.get_by_text("10.5 GB to read")).to_be_visible()
    expect(page.get_by_role("progressbar", name="Read of this file")).to_have_attribute(
        "aria-valuenow", "25")
    expect(page.locator("tbody tr")).to_have_count(1)
    if shots := os.environ.get("SHOTS"):
        for scheme in ("light", "dark"):
            page.emulate_media(color_scheme=scheme)
            for width in (1100, 375):
                page.set_viewport_size({"width": width, "height": 800})
                page.screenshot(path=f"{shots}/q-{scheme}-{width}.png", full_page=True)
    page.set_viewport_size({"width": 320, "height": 900})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("tbody a").click()
    expect(page).to_have_url(re.compile("/files/2$"))


@pytest.mark.usefixtures("data")
def test_giving_way_to_other_programs(page, s):
    s.execute(text("INSERT INTO job (type, file_id, priority) VALUES ('COUNT_PACKETS', 1, 90)"))
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname, gave_way_at) "
                   "VALUES ('w', 'h', now() + interval '1 minute')"))
    s.commit()
    page.goto("/titles")
    status = page.get_by_role("link", name=re.compile("^Scanning: 1 .*, giving way to other"))
    status.click()
    notice = page.get_by_text("Giving way to other programs")
    expect(notice).to_be_visible()
    page.get_by_role("link", name="See the queue").click()
    expect(page.get_by_role("heading", name="Queue")).to_be_visible()
    expect(notice).to_be_visible()
    if shots := os.environ.get("SHOTS"):
        page.screenshot(path=f"{shots}/giving-way.png")
    s.execute(text("UPDATE worker_heartbeat SET gave_way_at = NULL"))
    s.commit()
    expect(notice).to_have_count(0)

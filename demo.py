"""Record an end-to-end browser walkthrough against the running local server."""

import subprocess, json
from pathlib import Path
from playwright.sync_api import sync_playwright

url = "http://127.0.0.1:8765"
with sync_playwright() as w:
    browser = w.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu"])
    size = dict(width=1440, height=960)
    ctx = browser.new_context(
        viewport=size, record_video_dir="demo_frames", record_video_size=size
    )
    p = ctx.new_page()
    p.set_default_timeout(30000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(url)
    p.wait_for_selector(".online")
    p.wait_for_timeout(1400)
    p.screenshot(path="home.png")

    def show(css, duration=2200):
        el = p.locator(css).first
        el.wait_for()
        el.scroll_into_view_if_needed()
        p.wait_for_timeout(duration)

    def ask(i):
        q = json.loads(
            Path("DocLens_dev_seed.jsonl")
            .read_text(encoding="utf8")
            .splitlines()[i - 1]
        )["query"]
        p.locator("textarea").fill("")
        p.locator("textarea").press_sequentially(q, delay=42)
        with p.expect_response("**/ask") as res:
            p.locator("form button").click()
        result = res.value.json()
        print(result["query"], result["status"], flush=True)
        show(".foot")
        return result

    def tab(i):
        p.locator("nav button").nth(i).click()

    assert ask(5)["status"] == "answered"
    tab(1)
    show(".columns .card")
    p.mouse.wheel(0, 380)
    p.wait_for_timeout(2400)
    tab(0)
    r = ask(9)
    assert len(r["citations"]) == 2
    p.screenshot(path="answer.png")
    for i in range(2):
        p.locator(".cite").nth(i).click()
        show("aside pre", 3200)
        assert (
            p.locator("aside a")
            .first.get_attribute("href")
            .startswith("https://fastapi.tiangolo.com/")
        )
        p.locator(".close").click()
    tab(2)
    show("table")
    p.locator("main>select").select_option("test-20261214-165759")
    p.wait_for_selector(".list button:has-text('TEST-04')")
    p.screenshot(path="report.png")
    for qid in ["TEST-04", "TEST-33"]:
        p.locator(".list button").filter(has_text=qid).click()
        show("aside h2")
        p.locator("aside details").first.click()
        show("aside pre", 1800)
        p.locator("aside .primary").click()
        show(".columns .card")
        p.locator(".columns article").nth(3).locator(".card").nth(
            1 if qid == "TEST-04" else 6
        ).hover()
        p.wait_for_timeout(3000)
        if qid == "TEST-04":
            p.screenshot(path="compare.png")
        tab(2)
        show("table", 1300)
    tab(0)
    assert ask(11)["status"] == "refused"
    show(".warn")
    tab(2)
    show("table", 3500)
    p.locator(".toolbar input").check()
    show(".list button")
    assert not errors, errors
    video = p.video
    ctx.close()
    path = video.path()
    mobile = browser.new_page(viewport={"width": 390, "height": 844})
    mobile.goto(url)
    mobile.wait_for_selector(".online")
    assert mobile.evaluate("document.documentElement.scrollWidth<=innerWidth")
    browser.close()
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(path),
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "DocLens-demo.mp4",
        ],
        check=True,
    )


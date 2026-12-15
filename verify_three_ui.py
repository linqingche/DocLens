from pathlib import Path
import json
from playwright.sync_api import sync_playwright

with sync_playwright() as w:
    b = w.chromium.launch(channel="chrome", headless=True)
    p = b.new_page(viewport={"width": 390, "height": 844})
    p.set_default_timeout(8000)
    p.goto(Path("三方案盲评.html").resolve().as_uri())
    assert "0 / 75" in p.inner_text("#count")
    p.select_option("#ok", "0")
    p.fill("#n", "1")
    p.fill("#s", "0")
    p.click("button[type=submit]")
    p.reload()
    assert "1 / 75" in p.inner_text("#count")
    with p.expect_download() as d:
        p.click("#download")
    assert list(json.loads(d.value.path().read_text()).values()) == [[False, 1, 0]]
    print("blind OK")
    p.goto("http://127.0.0.1:8765/")
    p.click("nav button:last-child")
    for ext, width in [("docx", 390), ("pdf", 1280)]:
        p.set_viewport_size({"width": width, "height": 844})
        p.set_input_files("input[type=file]", next(Path(".").glob("DocLens*." + ext)))
        p.fill("textarea", "BM25")
        p.click(".primary")
        p.wait_for_selector(".answer")
        assert "BM25" in p.inner_text("main")
        print(ext, p.evaluate("document.documentElement.scrollWidth"), width)
    b.close()

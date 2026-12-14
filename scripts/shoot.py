import sys
from playwright.sync_api import sync_playwright
pages = sys.argv[1:]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1600, "height": 1000})
    for path in pages:
        pg.goto("http://localhost:8700" + path, wait_until="networkidle", timeout=60000)
        pg.wait_for_timeout(4000)
        name = path.strip("/").replace("/", "_") or "home"
        pg.screenshot(path=f"docs/screens/{name}.png")
        print(path, pg.title(), pg.url, len(pg.inner_text("body")))
        print("  ", pg.inner_text("body")[:300].replace("\n", " | "))
    b.close()

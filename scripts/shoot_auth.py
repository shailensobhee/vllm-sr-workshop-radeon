import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1600, "height": 1000})
    pg.goto("http://localhost:8700/login", wait_until="networkidle"); pg.wait_for_timeout(1500)
    if pg.query_selector("input[type=email]"):
        pg.fill("input[type=email]", "admin@workshop.local"); pg.fill("input[type=password]", "workshop-admin-2026")
        pg.keyboard.press("Enter"); pg.wait_for_timeout(3000)
    for label in sys.argv[1:]:
        link = pg.get_by_role("link", name=label, exact=True)
        if link.count(): link.first.click()
        else: print("NO LINK", label); continue
        pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(4000)
        fn = "docs/screens/" + label.lower().replace(" ", "_") + ".png"
        pg.screenshot(path=fn)
        print(label, pg.url, "|", pg.inner_text("main")[:350].replace("\n", " | ") if pg.query_selector("main") else "")
    b.close()

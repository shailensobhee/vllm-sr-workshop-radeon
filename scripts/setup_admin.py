from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1600, "height": 1000})
    pg.goto("http://localhost:8700/", wait_until="networkidle"); pg.wait_for_timeout(2000)
    for step in range(5):
        inputs = pg.query_selector_all("input")
        print("STEP", step, pg.url, "|", pg.inner_text("body")[:400].replace("\n"," | "))
        print("  inputs:", [(i.get_attribute("type"), i.get_attribute("name"), i.get_attribute("placeholder")) for i in inputs])
        print("  buttons:", [x.inner_text() for x in pg.query_selector_all("button")][:12])
        pg.screenshot(path=f"docs/screens/setup_{step}.png")
        if not inputs: break
        for i in inputs:
            t = (i.get_attribute("type") or "text"); n=(i.get_attribute("name") or "")+(i.get_attribute("placeholder") or "")
            if t == "password": i.fill("workshop-admin-2026")
            elif t == "email" or "mail" in n.lower(): i.fill("admin@workshop.local")
            elif t in ("text", None): i.fill("Workshop Admin")
        btn = pg.get_by_role("button", name=__import__("re").compile("Next|Create|Continue|Finish|Sign in|Get started", 2))
        if btn.count()==0: break
        btn.first.click(); pg.wait_for_timeout(2500)
    b.close()

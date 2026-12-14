"""Render the notebook diagrams (white, minimal inline AMD look, Klavika baked in) to PNG.

Run: .venv-build/bin/python docs/diagrams/build_diagrams.py   (needs playwright + chromium)
"""
import base64, os
from playwright.sync_api import sync_playwright
from PIL import Image, ImageChops

OUT = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.expanduser("~/.local/share/fonts")
faces = ""
for weight, f in [(300, "Klavika-Light"), (400, "Klavika-Regular"), (500, "Klavika-Medium"), (700, "Klavika-Bold")]:
    b64 = base64.b64encode(open(f"{FONTS}/{f}.otf", "rb").read()).decode()
    faces += f"@font-face{{font-family:K;font-weight:{weight};src:url(data:font/otf;base64,{b64}) format('opentype');}}\n"

INK, GREY, LINE, RED = "#1d1f22", "#5e6168", "#c9ccd1", "#ED1C24"
NEUTRAL = "#3c3f44"
TIER = {"small": "#00A3BF", "medium": "#F26522", "large": "#ED1C24"}


def box(x, y, w, h, title, sub=(), accent=None, fill="#ffffff", tsize=20, ssize=15):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{LINE}" stroke-width="1.5"/>'
    if accent:
        s += f'<rect x="{x}" y="{y}" width="6" height="{h}" rx="2" fill="{accent}"/>'
    lines = [(title, tsize, 600, INK)] + [(t, ssize, 400, GREY) for t in sub]
    total = sum(l[1] * 1.35 for l in lines)
    cy = y + (h - total) / 2
    for t, sz, wt, col in lines:
        cy += sz * 1.35
        s += (f'<text x="{x + w / 2 + (3 if accent else 0)}" y="{cy - sz * 0.3}" font-size="{sz}" font-weight="{wt}" '
              f'fill="{col}" text-anchor="middle">{t}</text>')
    return s


def arrow(x1, y1, x2, y2, col=GREY, w=1.8):
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="{w}" '
            f'marker-end="url(#ah)"/>')


def label(x, y, t, size=15, col=GREY, anchor="middle", weight=400):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{col}" text-anchor="{anchor}" font-weight="{weight}">{t}</text>'


def page(svg, w, h):
    return f"""<html><head><style>{faces} body{{margin:0;background:#fff}} text{{font-family:K}}</style></head>
<body><svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs><marker id="ah" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">
<path d="M0,0 L10,4 L0,8 z" fill="{GREY}"/></marker></defs>{svg}</svg></body></html>"""


def d1_one_vs_fleet():
    reqs = ["Good morning!", "Rewrite this politely", "Fix this Python bug"]
    s = label(255, 30, "One model for everything", 20, INK, weight=600)
    for i, r in enumerate(reqs):
        y = 55 + i * 75
        s += box(20, y, 210, 52, r, tsize=16)
        s += arrow(230, y + 26, 318, 145 + 25 * (i - 1))
    s += box(320, 100, 170, 90, "Large model", ["answers all three"], accent=TIER["large"])
    s += label(255, 300, "every request pays the large-model price", 15)
    s += f'<line x1="530" y1="15" x2="530" y2="310" stroke="{LINE}" stroke-dasharray="4 4"/>'
    s += label(800, 30, "A routed fleet", 20, INK, weight=600)
    tiers = [("Small model", "small"), ("Medium model", "medium"), ("Large model", "large")]
    for i, r in enumerate(reqs):
        y = 55 + i * 75
        s += box(560, y, 210, 52, r, tsize=16)
        s += arrow(770, y + 26, 818, 145 + 25 * (i - 1))
    s += box(820, 100, 110, 90, "Router", ["decides"], accent=NEUTRAL)
    for i, (t, k) in enumerate(tiers):
        y = 55 + i * 75
        s += box(980, y, 170, 52, t, accent=TIER[k], tsize=16)
        s += arrow(930, 145 + 25 * (i - 1), 978, y + 26)
    s += label(855, 300, "each request pays for the model it needs", 15)
    return page(s, 1170, 315), "01-one-model-vs-fleet.png"


def d2_pipeline():
    s = box(20, 95, 150, 70, "Request", ["vllm-sr/auto"])
    s += f'<rect x="205" y="10" width="245" height="245" rx="10" fill="#f6f7f8" stroke="{LINE}" stroke-dasharray="5 4"/>'
    s += label(327, 278, "one CPU forward pass of the decision model", 14)
    s += box(222, 25, 210, 100, "Task signal", ["chat / facts / writing", "code / stem / analysis"],
             accent=NEUTRAL, tsize=18, ssize=14)
    s += box(222, 140, 210, 100, "Depth signal", ["instant / light", "multi_step / deep"],
             accent=NEUTRAL, tsize=18, ssize=14)
    s += box(490, 65, 200, 130, "Decisions", ["rules over signals,", "highest priority", "match wins"],
             accent=NEUTRAL, tsize=18, ssize=14)
    s += arrow(170, 130, 220, 75) + arrow(170, 130, 220, 190)
    s += arrow(432, 75, 488, 115) + arrow(432, 190, 488, 145)
    tiers = [("Qwen3.5-2B", "easy-to-small", "small"), ("Qwen3.5-4B", "medium-to-4b", "medium"),
             ("Qwen3.5-9B", "hard-to-large", "large")]
    for i, (m, d, k) in enumerate(tiers):
        y = 30 + i * 75
        s += box(750, y, 200, 60, m, [d], accent=TIER[k], tsize=17, ssize=14)
        s += arrow(690, 130, 748, y + 30)
    s += label(850, 278, "vLLM backends on the GPU", 14)
    return page(s, 970, 290), "02-signals-decisions-models.png"


def d3_topology():
    s = box(20, 70, 220, 70, "Notebook / your app", ["model: vllm-sr/auto"], tsize=17, ssize=14)
    s += box(20, 210, 220, 70, "Dashboard :8700", ["signals, decisions, cost"], tsize=17, ssize=14)
    s += box(300, 125, 190, 100, "Router :8899", ["OpenAI API", "decision model on CPU"],
             accent=NEUTRAL, tsize=17, ssize=14)
    s += arrow(240, 105, 298, 160)
    s += f'<line x1="240" y1="245" x2="298" y2="195" stroke="{GREY}" stroke-width="1.6" stroke-dasharray="5 4"/>'
    s += label(150, 310, "Dashboard reads and edits the router config", 13)
    s += f'<rect x="545" y="20" width="320" height="320" rx="10" fill="#f6f7f8" stroke="{LINE}"/>'
    s += label(705, 48, "One 48 GB GPU (Radeon PRO W7900)", 16, INK, weight=600)
    fleet = [("qwen35-2b:8001", "Qwen3.5-2B, 9.6 GiB", "small"),
             ("qwen35-4b:8002", "Qwen3.5-4B, 13.4 GiB", "medium"),
             ("qwen35-9b:8003", "Qwen3.5-9B, 21.1 GiB", "large")]
    for i, (n, d, k) in enumerate(fleet):
        y = 70 + i * 78
        s += box(570, y, 270, 62, n, [d], accent=TIER[k], tsize=17, ssize=14)
        s += arrow(490, 175, 568, y + 31)
    s += label(705, 325, "44.1 GiB of 44.7 GiB (48 GB) budgeted", 13)
    s += label(440, 375, "every container is on the Docker network vllm-sr-network", 14)
    return page(s, 885, 390), "03-workshop-topology.png"


def render(html, name, w):
    tmp = os.path.join(OUT, "_tmp.html")
    open(tmp, "w").write(html)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": w + 40, "height": 900}, device_scale_factor=2)
        pg.goto("file://" + tmp)
        pg.wait_for_timeout(500)
        pg.screenshot(path=os.path.join(OUT, name), full_page=True)
        b.close()
    os.remove(tmp)
    im = Image.open(os.path.join(OUT, name)).convert("RGB")
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    x0, y0, x1, y1 = bbox
    pad = 30
    crop = im.crop((x0, y0, x1, y1))
    canvas = Image.new("RGB", (crop.width + 2 * pad, crop.height + 2 * pad), (255, 255, 255))
    canvas.paste(crop, (pad, pad))
    canvas.save(os.path.join(OUT, name))
    print(name, canvas.size)


if __name__ == "__main__":
    for fn, w in [(d1_one_vs_fleet, 1170), (d2_pipeline, 970), (d3_topology, 885)]:
        html, name = fn()
        render(html, name, w)

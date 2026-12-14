"""Build the vLLM Semantic Router workshop deck on the AMD corporate template.

Run:  ../.venv-build/bin/python build_deck.py
Needs: amd_native.pptx (built from the AMD .potx by make_template.sh),
       ../data/measured.json (numbers taken from the executed notebook),
       ../docs/screens/*.png (Dashboard screenshots).
"""
import copy, json, os, re
from lxml import etree
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.oxml import parse_xml
import qrcode

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
M = json.load(open(os.path.join(ROOT, "data", "measured.json")))
OUT = os.path.join(HERE, "vLLM_SR_masterclass.pptx")

WHITE, BODY, GREY, DIM = "FFFFFF", "D8DADE", "9D9FA2", "6E7076"
CARD, CARD2, EDGE = "1C1C1C", "151515", "333333"
ORANGE, CYAN, RED = "F26522", "00C2DE", "ED1C24"
TIER = {"small": CYAN, "medium": ORANGE, "large": RED}
REG, BOLD = "Klavika Regular", "Klavika Bold"

prs = Presentation(os.path.join(HERE, "amd_native.pptx"))
lst = prs.slides._sldIdLst
for sid in list(lst):
    prs.part.drop_rel(sid.get(qn("r:id")))
    lst.remove(sid)
L = {l.name: l for l in prs.slide_layouts}


def rgb(h):
    return RGBColor.from_string(h)


def rect(s, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):
    r = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    r.fill.solid(); r.fill.fore_color.rgb = rgb(fill)
    if line:
        r.line.color.rgb = rgb(line); r.line.width = Pt(0.75)
    else:
        r.line.fill.background()
    r.shadow.inherit = False
    if r.has_text_frame:
        r.text_frame.text = ""
    return r


def txt(s, x, y, w, h, lines, size=14, color=BODY, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
        spacing=None):
    """lines: list of paragraphs; each paragraph is a str or a list of (text, {bold,color,size}) runs."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Pt(0)
    tf.vertical_anchor = anchor
    for i, para in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if spacing:
            p.space_after = Pt(spacing)
        runs = [(para, {})] if isinstance(para, str) else para
        for t, o in runs:
            r = p.add_run(); r.text = t
            f = r.font
            f.size = Pt(o.get("size", size))
            f.color.rgb = rgb(o.get("color", color))
            f.name = BOLD if o.get("bold") else REG
    return tb


def title(s, t):
    s.shapes.title.text = t


def notes(s, t):
    s.notes_slide.notes_text_frame.text = t.strip()


def lead(s, runs, y=1.40, w=12.05, size=17):
    txt(s, 0.64, y, w, 0.8, [runs], size=size)


def card(s, x, y, w, h, accent, head, body=(), badge=None, top=True, head_size=16, body_size=12.5,
         fill=CARD):
    rect(s, x, y, w, h, fill, EDGE)
    if top:
        rect(s, x, y, w, 0.07, accent)
    else:
        rect(s, x, y, 0.07, h, accent)
    ix = x + 0.26
    ty = y + 0.30
    if badge is not None:
        b = rect(s, ix, y + 0.30, 0.42, 0.42, accent, shape=MSO_SHAPE.OVAL)
        txt(s, ix, y + 0.30, 0.42, 0.42, [[(str(badge), {"bold": True, "color": WHITE})]], size=13,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        ty = y + 0.88
    txt(s, ix, ty, w - 0.5, 0.34, [[(head, {"bold": True, "color": WHITE})]], size=head_size)
    if body:
        txt(s, ix, ty + 0.40, w - 0.5, h - (ty - y) - 0.5, list(body), size=body_size, spacing=3)


def callout(s, y, runs, h=0.92, accent=CYAN, size=14.5):
    rect(s, 0.64, y, 12.05, h, CARD2, EDGE)
    rect(s, 0.64, y, 0.07, h, accent)
    txt(s, 0.96, y, 11.4, h, [runs], size=size, anchor=MSO_ANCHOR.MIDDLE)


def arrow(s, x1, y1, x2, y2, color="B8BAC0", w=1.25):
    cn = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    cn.line.color.rgb = rgb(color); cn.line.width = Pt(w)
    ln = cn.line._get_or_add_ln()
    ln.append(parse_xml('<a:tailEnd xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                        'type="triangle" w="med" len="med"/>'))
    return cn


def terminal(s, x, y, w, h, label, lines, size=12):
    rect(s, x, y, w, h, "101010", EDGE)
    for i, c in enumerate((RED, ORANGE, CYAN)):
        rect(s, x + 0.16 + 0.2 * i, y + 0.15, 0.11, 0.11, c, shape=MSO_SHAPE.OVAL)
    txt(s, x + 0.85, y + 0.11, w - 1, 0.22, [[(label, {"color": "C6C8CC"})]], size=10)
    txt(s, x + 0.18, y + 0.46, w - 0.36, h - 0.56, lines, size=size, color="C6C8CC", spacing=2)


def picture(s, path, x, y, w=None, h=None, frame=True):
    from PIL import Image
    iw, ih = Image.open(path).size
    if w and not h:
        h = w * ih / iw
    elif h and not w:
        w = h * iw / ih
    if frame:
        rect(s, x - 0.06, y - 0.06, w + 0.12, h + 0.12, "FFFFFF")
    s.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    return w, h


def new(layout="Title Only"):
    return prs.slides.add_slide(L[layout])


def divider(t, sub, n):
    s = new("Divider slide")
    s.shapes.title.text = t
    s.placeholders[14].text = sub
    notes(s, n)
    return s


# ============================================================================ slides
# 1. Title
s = new("Title Slide - No Image")
s.shapes.title.text = "Route every prompt to the right model"
s.placeholders[12].text = "vLLM Semantic Router on AMD Radeon PRO W7900"
notes(s, """
Welcome. In the next hour we put three language models on one Radeon PRO W7900 and put a router in front of them, so every request goes to the cheapest model that can answer it well.
By the end you will have run the router yourself, changed its policy live, and measured what it saves.
""")

# 2. Speakers
s = new(); title(s, "Your hosts")
for i, x in enumerate((0.64, 6.80)):
    rect(s, x, 1.60, 5.9, 3.6, CARD, EDGE); rect(s, x, 1.60, 5.9, 0.07, (ORANGE, CYAN)[i])
    rect(s, x + 0.35, 2.05, 1.5, 1.5, "2A2A2A", shape=MSO_SHAPE.OVAL)
    txt(s, x + 2.15, 2.25, 3.5, 0.4, [[("[Speaker name]", {"bold": True, "color": WHITE})]], size=20)
    txt(s, x + 2.15, 2.75, 3.5, 0.6, ["[Role, team]"], size=14)
qr = qrcode.make("https://vllm-sr.ai"); qp = os.path.join(HERE, "qr-vllm-sr.png"); qr.save(qp)
picture(s, qp, 10.95, 5.45, w=1.15, frame=False)
txt(s, 7.2, 5.62, 3.6, 0.8, [[("Project docs", {"bold": True, "color": WHITE})], "vllm-sr.ai"], size=15,
    align=PP_ALIGN.RIGHT)
notes(s, "[Fill in speaker names and roles before the event.] Introduce yourselves. The QR code opens the vLLM Semantic Router documentation.")

# 3. Wi-Fi
divider("Wi-Fi access", "SSID: [event SSID]\nPassword: [event password]",
        "[Fill in the event Wi-Fi.] Get everyone online first; the notebook talks to services on your GPU machine.")

# 4. Prerequisites
s = new(); title(s, "Before you start")
lead(s, [("You need one machine with a ", {}), ("48 GB AMD Radeon PRO W7900", {"bold": True, "color": WHITE}),
         (", Docker, and this repo. Everything else the notebook installs.", {})])
for i, (h, b, c) in enumerate([
        ("GPU", ["Radeon PRO W7900, 48 GB", "ROCm driver loaded", "/dev/kfd and /dev/dri visible"], ORANGE),
        ("Docker", ["Docker or Podman", "your user can run containers", "about 40 GB free disk"], CYAN),
        ("Models", ["Qwen3.5-2B, 4B and 9B", "pre-downloaded into hf-cache/", "about 29 GB on disk"], RED),
        ("Notebook", ["Python 3.12 kernel", "vllm_sr_workshop.ipynb", "sr_utils.py next to it"], ORANGE)]):
    card(s, 0.64 + i * 3.09, 2.35, 2.79, 2.3, c, h, b, badge=i + 1)
callout(s, 4.95, [("Check now: ", {"bold": True, "color": WHITE}),
                  ("run ", {}), ("rocm-smi", {"bold": True, "color": CYAN}),
                  (" in a terminal. You should see one GPU and 48 GB of VRAM.", {})])
notes(s, """
Four things to have ready. The GPU with ROCm, Docker, the three Qwen3.5 models already downloaded (doing that over event Wi-Fi is painful, so we pre-load them), and the notebook.
Ask everyone to run rocm-smi now and raise a hand if they do not see the GPU.
""")

# 5. Agenda
s = new("Agenda"); s.shapes.title.text = "Agenda"
items = [("01", "Why route", "One model for everything overpays"),
         ("02", "What is vLLM Semantic Router", "Signals, decisions, models"),
         ("03", "Three models, one GPU", "Qwen3.5 2B, 4B and 9B on a W7900"),
         ("04", "Start the stack", "Backends, router and Dashboard"),
         ("05", "Dashboard tour and your turn", "See a decision, then change one live"),
         ("06", "What routing saves", "A 30-prompt workload, measured")]
for i, (n, h, b) in enumerate(items):
    y = 1.42 + i * 0.87
    rect(s, 4.55, y, 8.14, 0.74, CARD, EDGE); rect(s, 4.55, y, 0.07, 0.74, (ORANGE, CYAN, RED)[i % 3])
    txt(s, 4.85, y + 0.17, 0.55, 0.38, [[(n, {"bold": True, "color": (ORANGE, CYAN, RED)[i % 3]})]], size=20)
    txt(s, 5.55, y + 0.11, 6.9, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=15)
    txt(s, 5.55, y + 0.42, 6.9, 0.25, [b], size=12, color=GREY)
notes(s, "placeholder")

# 6. Part 1
divider("Part 1: The Concepts", "Why one model for everything overpays, and how a router picks the right one",
        "Quick grounding before we touch the GPU.")

# 7. Why route
s = new(); title(s, "One model for everything overpays")
lead(s, [("Most requests are easy. If every request goes to your biggest model, you pay ", {}),
         ("big-model prices for small-model work.", {"bold": True, "color": ORANGE})])
reqs = ["Good morning!", "Rewrite this politely", "Fix this Python bug"]
txt(s, 0.64, 2.30, 5.6, 0.35, [[("One model for everything", {"bold": True, "color": WHITE})]], size=16)
txt(s, 7.0, 2.30, 5.6, 0.35, [[("A routed fleet", {"bold": True, "color": WHITE})]], size=16)
for i, r in enumerate(reqs):
    y = 2.85 + i * 0.78
    rect(s, 0.64, y, 2.3, 0.58, CARD, EDGE)
    txt(s, 0.64, y, 2.3, 0.58, [r], size=13, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    rect(s, 7.0, y, 2.3, 0.58, CARD, EDGE)
    txt(s, 7.0, y, 2.3, 0.58, [r], size=13, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
rect(s, 3.75, 3.30, 2.1, 1.25, CARD, EDGE); rect(s, 3.75, 3.30, 0.07, 1.25, RED)
txt(s, 3.95, 3.30, 1.8, 1.25, [[("Large model", {"bold": True, "color": WHITE})], "answers all three"], size=14,
    anchor=MSO_ANCHOR.MIDDLE)
for i in range(3):
    arrow(s, 2.94, 3.14 + i * 0.78, 3.74, 3.62 + i * 0.3)
rect(s, 9.75, 3.30, 1.1, 1.25, CARD, EDGE); rect(s, 9.75, 3.30, 0.07, 1.25, WHITE)
txt(s, 9.85, 3.30, 0.95, 1.25, [[("Router", {"bold": True, "color": WHITE})]], size=14,
    align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
for i in range(3):
    arrow(s, 9.30, 3.14 + i * 0.78, 9.74, 3.62 + i * 0.3)
for i, (t, k) in enumerate([("Small", "small"), ("Medium", "medium"), ("Large", "large")]):
    y = 2.85 + i * 0.78
    rect(s, 11.3, y, 1.39, 0.58, CARD, EDGE); rect(s, 11.3, y, 0.07, 0.58, TIER[k])
    txt(s, 11.45, y, 1.2, 0.58, [[(t, {"bold": True, "color": WHITE})]], size=13, anchor=MSO_ANCHOR.MIDDLE)
    arrow(s, 10.86, 3.62 + i * 0.3, 11.29, y + 0.29)
callout(s, 5.45, [("In our 30-prompt workload, ", {}),
                  (f"{M['split_small_pct']}% of requests", {"bold": True, "color": CYAN}),
                  (" were simple enough for the 2B model. Sending them to the 9B is pure overspend.", {})])
notes(s, f"""
Left: the common setup. One strong model behind one API, so a greeting pays the same as a debugging session.
Right: a router reads each request and sends it to a model that fits. Easy work goes small, hard work still goes large.
In the workload we run later, {M['split_small_pct']} percent of requests landed on the 2B model.
""")

# 8. What is vLLM SR
s = new(); title(s, "vLLM Semantic Router")
lead(s, [("An open-source ", {}), ("decision layer", {"bold": True, "color": ORANGE}),
         (" in front of your models. Your app keeps the OpenAI API and asks for ", {}),
         ("vllm-sr/auto", {"bold": True, "color": CYAN}), (".", {})])
for i, (h, b, c) in enumerate([
        ("One API", ["OpenAI-compatible endpoint", "model: vllm-sr/auto", "no client code changes"], ORANGE),
        ("Policy as config", ["signals and decisions in YAML", "validated against a schema", "applied live, no restart"], CYAN),
        ("Decision model", ["small model answers questions", "about each request", "runs on CPU or GPU"], RED),
        ("Cost and quality", ["per-request cost headers", "savings vs a baseline model", "Dashboard for all of it"], ORANGE)]):
    card(s, 0.64 + i * 3.09, 2.35, 2.79, 2.3, c, h, b, badge=i + 1)
callout(s, 4.95, [("Part of the vLLM project. ", {"bold": True, "color": WHITE}),
                  ("Apache-2.0, github.com/vllm-project/semantic-router. This workshop uses ", {}),
                  ("v0.5.0", {"bold": True, "color": CYAN}), (".", {})])
notes(s, """
vLLM Semantic Router is a project under the vLLM organisation, Apache 2.0 licensed.
Four ideas: one OpenAI-compatible API, a routing policy you write as config, a small decision model that reads each request, and cost tracking built in.
We pin version 0.5.0 today, the version this workshop was tested with.
""")

# 9. Signals -> decisions -> model
s = new(); title(s, "Signals, decisions, model")
lead(s, [("Every request goes through three steps. ", {}),
         ("Signals", {"bold": True, "color": CYAN}), (" describe it, ", {}),
         ("decisions", {"bold": True, "color": ORANGE}), (" apply your rules, the winning rule names the ", {}),
         ("model", {"bold": True, "color": RED}), (".", {})])
rect(s, 0.64, 3.0, 1.9, 1.3, CARD, EDGE)
txt(s, 0.64, 3.0, 1.9, 1.3, [[("Request", {"bold": True, "color": WHITE})], "vllm-sr/auto"], size=14,
    align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
rect(s, 3.0, 2.30, 3.3, 2.85, "121212", "2A2A2A")
txt(s, 3.0, 5.22, 3.3, 0.3, ["one CPU pass of the decision model"], size=12.5, color=BODY, align=PP_ALIGN.CENTER)
card(s, 3.2, 2.45, 2.9, 1.2, CYAN, "Task signal", ["chat, facts, writing", "code, stem, analysis"], top=False,
     head_size=14, body_size=11.5)
card(s, 3.2, 3.80, 2.9, 1.2, CYAN, "Depth signal", ["instant, light", "multi_step, deep"], top=False,
     head_size=14, body_size=11.5)
card(s, 6.75, 2.85, 2.55, 1.6, ORANGE, "Decisions", ["rules over signals", "highest priority wins"], top=False,
     head_size=14, body_size=11.5)
for i, (m, k) in enumerate([("Qwen3.5-2B", "small"), ("Qwen3.5-4B", "medium"), ("Qwen3.5-9B", "large")]):
    y = 2.35 + i * 0.95
    rect(s, 9.9, y, 2.79, 0.72, CARD, EDGE); rect(s, 9.9, y, 0.07, 0.72, TIER[k])
    txt(s, 10.15, y, 2.4, 0.72, [[(m, {"bold": True, "color": WHITE})]], size=14, anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 2.55, 3.65, 3.19, 3.05); arrow(s, 2.55, 3.65, 3.19, 4.40)
arrow(s, 6.11, 3.05, 6.74, 3.50); arrow(s, 6.11, 4.40, 6.74, 3.80)
for i in range(3):
    arrow(s, 9.31, 3.65, 9.89, 2.71 + i * 0.95)
callout(s, 5.75, [("Routing adds about ", {}), (f"{M['route_ms']} ms", {"bold": True, "color": CYAN}),
                  (" per request here: one forward pass of a 0.38B decision model on the CPU.", {})], h=0.8)
notes(s, f"""
Read it left to right. A request arrives. The decision model answers two questions about it in one forward pass on the CPU: what kind of task is it, and how much reasoning does it need. Those answers are signals.
Decisions are rules over signals, checked from the highest priority down. The first match wins and names a model.
Measured on our reference run, routing costs about {M['route_ms']} milliseconds per request.
""")

# 10. Signals in this workshop
s = new(); title(s, "Signals: plain questions about the request")
lead(s, [("A ", {}), ("systemone", {"bold": True, "color": CYAN}),
         (" signal is a multiple-choice question the decision model answers. A ", {}),
         ("keyword", {"bold": True, "color": ORANGE}), (" signal is a regex, no model.", {})])
terminal(s, 0.64, 2.35, 6.2, 3.55, "configs/workshop.yaml", [
    [("systemone:", {"color": CYAN})],
    "  - name: task",
    "    question: What kind of work does this request ask for?",
    "    choices: chat, facts, writing, code, stem, analysis",
    "  - name: depth",
    "    question: How much reasoning does an expert need?",
    "    choices: instant, light, multi_step, deep",
    [("keywords:", {"color": ORANGE})],
    "  - name: explicit_deep_dive",
    "    regex: step by step | prove | derive"], size=13)
card(s, 7.15, 2.35, 5.54, 1.65, CYAN, "Model-answered (systemone)",
     ["Every choice gets a confidence score.", "Both questions share one forward pass."], top=False, body_size=14)
card(s, 7.15, 4.25, 5.54, 1.65, ORANGE, "Heuristic (keyword)",
     ["Deterministic and free.", "Best for patterns you can name: you add one in Part 2."], top=False, body_size=14)
notes(s, """
Two kinds of signals in this workshop.
systemone signals are questions in plain English with fixed choices. The decision model, vela3-fast, scores every choice; both questions are answered in one forward pass.
Keyword signals are regular expressions. They cost nothing and never surprise you, which makes them the right tool to patch a known routing mistake. You will write one later.
[The default decision model only answers choice, noun and span questions; a score question stops the router at startup.]
""")

# 11. Decisions
s = new(); title(s, "Decisions: rules, checked by priority")
lead(s, [("Decisions are checked from the ", {}), ("highest priority number down", {"bold": True, "color": ORANGE}),
         (". The first rule that matches picks the model.", {})])
rows = [("300", "hard-to-large", "code OR stem OR depth multi_step / deep OR keyword", "Qwen3.5-9B", "large"),
        ("200", "medium-to-4b", "task writing OR analysis", "Qwen3.5-4B", "medium"),
        ("100", "easy-to-small", "always (the catch-all)", "Qwen3.5-2B", "small")]
hdr = [("PRIORITY", 0.9), ("DECISION", 3.3), ("MATCHES WHEN", 5.4), ("MODEL", 10.35)]
for h, x in hdr:
    txt(s, x, 2.40, 2.5, 0.3, [[(h, {"bold": True, "color": GREY})]], size=12.5)
for i, (p, d, w, m, k) in enumerate(rows):
    y = 2.80 + i * 0.85
    rect(s, 0.64, y, 12.05, 0.7, CARD, EDGE); rect(s, 0.64, y, 0.07, 0.7, TIER[k])
    txt(s, 0.9, y, 1.2, 0.7, [[(p, {"bold": True, "color": TIER[k]})]], size=20, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 3.3, y, 2.2, 0.7, [[(d, {"bold": True, "color": WHITE})]], size=15, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 5.4, y, 4.8, 0.7, [w], size=13, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 10.35, y, 2.2, 0.7, [[(m, {"bold": True, "color": WHITE})]], size=14, anchor=MSO_ANCHOR.MIDDLE)
callout(s, 5.55, [("The catch-all always ranks last, ", {"bold": True, "color": WHITE}),
                  ("whatever its number. Priority orders your real rules; a request that matches none of them still gets an answer.", {})],
        h=0.8, accent=ORANGE)
notes(s, """
Three decisions. Hard work, code, maths or anything deep, goes to the 9B at priority 300. Writing and analysis go to the 4B at 200. Everything else falls through to the 2B at 100.
In version 0.5 the higher number wins. That catches people out, so say it twice.
""")

# 12. Fleet on one GPU
s = new(); title(s, "Three models, one 48 GB GPU")
lead(s, [("Three ", {}), ("Qwen3.5", {"bold": True, "color": WHITE}),
         (" models from one family, each in its own vLLM server with a fixed VRAM budget.", {})])
fleet = [("Qwen3.5-2B", "small", "9.6", M["w_2b"], "chat, greetings, quick facts", ":8001"),
         ("Qwen3.5-4B", "medium", "13.4", M["w_4b"], "writing, summaries, light analysis", ":8002"),
         ("Qwen3.5-9B", "large", "21.1", M["w_9b"], "code, maths, multi-step reasoning", ":8003")]
for i, (m, k, budget, w, role, port) in enumerate(fleet):
    x = 0.64 + i * 4.1
    card(s, x, 2.35, 3.85, 2.25, TIER[k], m,
         [[("VRAM budget  ", {"color": GREY}), (f"{budget} GiB", {"bold": True, "color": WHITE})],
          [("weights  ", {"color": GREY}), (f"{w} GiB", {"color": WHITE})],
          [("port  ", {"color": GREY}), (port, {"color": WHITE})],
          role], head_size=18, body_size=14)
total = 9.6 + 13.4 + 21.1
rect(s, 0.64, 4.95, 12.05, 0.40, "3A3C40")
x = 0.64
for (m, k, budget, *_r) in fleet:
    w = 12.05 * float(budget) / 44.7
    rect(s, x, 4.95, w, 0.40, TIER[k]); x += w
txt(s, 0.64, 5.50, 12.05, 0.3, [[(f"{total:.1f} GiB of 44.7 GiB (48 GB) budgeted. ", {"bold": True, "color": WHITE}),
                                ("The decision model runs on the CPU, so the GPU is all for the backends.", {})]],
    size=14.5)
notes(s, f"""
Our fleet: Qwen3.5 2B, 4B and 9B, all Apache 2.0. Each runs in its own vLLM container with a fixed memory budget, {total:.1f} GiB of the card's 44.7.
Weights take {M['w_2b']}, {M['w_4b']} and {M['w_9b']} GiB; the rest is KV cache and CUDA graphs.
[Disclosure: the Qwen3.5 family was released in late February 2026, so it is older than our usual three-month freshness rule. No newer family has a 2B / 4B / 9B ladder that fits one 48 GB card today. A Gemma 4 E4B left negative KV cache memory in this budget.]
""")

# 13. Why 2B is the smallest
s = new(); title(s, "Why 2B is the smallest model")
lead(s, [("We tested ", {}), ("Qwen3.5-0.8B", {"bold": True, "color": WHITE}),
         (" as the small model on the 12 prompts the router sends to the 2B, with thinking off.", {})])
for i, (h, a, b, c) in enumerate([
        ("Wrong answers", "3 of 12", "1 of 12", RED),
        ("Mean latency", f"{M['ab_08b_s']} s", f"{M['ab_2b_s']} s", CYAN),
        ("Weights", "1.43 GiB", "3.56 GiB", ORANGE)]):
    x = 0.64 + i * 4.1
    rect(s, x, 2.35, 3.85, 2.2, CARD, EDGE); rect(s, x, 2.35, 0.07, 2.2, c)
    txt(s, x + 0.3, 2.55, 3.4, 0.35, [[(h, {"bold": True, "color": WHITE})]], size=16)
    txt(s, x + 0.3, 3.05, 1.6, 0.3, ["0.8B"], size=12, color=GREY)
    txt(s, x + 0.3, 3.35, 1.6, 0.6, [[(a, {"bold": True, "color": c})]], size=26)
    txt(s, x + 2.0, 3.05, 1.6, 0.3, ["2B"], size=12, color=GREY)
    txt(s, x + 2.0, 3.35, 1.6, 0.6, [[(b, {"bold": True, "color": WHITE})]], size=26)
callout(s, 4.85, [(f"The 0.8B saved about 20 ms, but routing already costs about {M['route_ms']} ms. ", {"bold": True, "color": WHITE}),
                  ("It said Paris is in \"Europe/London\" and a non-leap year has 366 days. Saving 20 ms is not worth wrong facts.", {})],
        h=1.05, accent=RED)
notes(s, f"""
We asked: could the small slot be even smaller? Qwen3.5-0.8B is the only current option below 2B.
On the twelve prompts the router actually sends to the small model, the 0.8B was wrong three times, the 2B once. Mean latency {M['ab_08b_s']} versus {M['ab_2b_s']} seconds, which disappears next to the router's own overhead.
So the 2B stays. Pick the smallest model that is still right, not the smallest model.
""")

# 14. Part 2
divider("Part 2: Hands-On", "Three models, a router and a Dashboard on your GPU",
        "Now you drive. Open the notebook.")

# 15. Topology
s = new(); title(s, "What you are about to start")
lead(s, [("Everything runs on your machine, in Docker, on one network: ", {}),
         ("vllm-sr-network", {"bold": True, "color": CYAN}), (".", {})])
rect(s, 0.64, 2.55, 2.6, 0.95, CARD, EDGE)
txt(s, 0.64, 2.55, 2.6, 0.95, [[("Notebook / your app", {"bold": True, "color": WHITE})], "model: vllm-sr/auto"],
    size=13, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
rect(s, 0.64, 4.35, 2.6, 0.95, CARD, EDGE)
txt(s, 0.64, 4.35, 2.6, 0.95, [[("Dashboard :8700", {"bold": True, "color": WHITE})], "signals, decisions, cost"],
    size=13, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
rect(s, 4.1, 3.2, 2.6, 1.45, CARD, EDGE); rect(s, 4.1, 3.2, 0.07, 1.45, WHITE)
txt(s, 4.25, 3.2, 2.4, 1.45, [[("Router :8899", {"bold": True, "color": WHITE})], "OpenAI API",
                             "decision model on CPU"], size=13, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 3.25, 3.02, 4.09, 3.6)
cn = arrow(s, 3.25, 4.82, 4.09, 4.25); cn.line.dash_style = 4
rect(s, 7.55, 2.30, 5.14, 3.55, "121212", "2A2A2A")
txt(s, 7.55, 2.40, 5.14, 0.3, [[("Radeon PRO W7900, 48 GB", {"bold": True, "color": WHITE})]], size=13,
    align=PP_ALIGN.CENTER)
for i, (n, m, k, b) in enumerate([("qwen35-2b :8001", "Qwen3.5-2B", "small", "9.6"),
                                  ("qwen35-4b :8002", "Qwen3.5-4B", "medium", "13.4"),
                                  ("qwen35-9b :8003", "Qwen3.5-9B", "large", "21.1")]):
    y = 2.85 + i * 0.95
    rect(s, 7.85, y, 4.55, 0.78, CARD, EDGE); rect(s, 7.85, y, 0.07, 0.78, TIER[k])
    txt(s, 8.1, y, 2.6, 0.78, [[(n, {"bold": True, "color": WHITE})], m], size=12.5, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 10.6, y, 1.6, 0.78, [[(f"{b} GiB", {"bold": True, "color": TIER[k]})]], size=15,
        align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    arrow(s, 6.71, 3.92, 7.84, y + 0.39)
txt(s, 0.64, 5.55, 6.5, 0.3, ["Dashed line: the Dashboard reads and edits the router's config."], size=12.5, color=BODY)
notes(s, """
Five containers. Three vLLM backends on the GPU. The router, which serves the OpenAI API on 8899 and runs the decision model on the CPU. And the Dashboard on 8700, which reads and edits the router's config.
Your notebook only talks to the router, with model vllm-sr/auto.
""")

# 16. Notebook parts
s = new(); title(s, "The notebook, part by part")
lead(s, [("Run cells top to bottom. Each cell says what output to expect. ", {}),
         ("In [*]", {"bold": True, "color": CYAN}), (" means still running.", {})])
parts = [("1", "Check the GPU", "gfx1100, about 44.7 GiB", ORANGE),
         ("2", "Start three models", f"about {M['fleet_min']} min on first start", CYAN),
         ("3", "Install and start the router", f"vllm-sr 0.5.0, about {M['serve_min']} min first time", RED),
         ("4", "Tour the Dashboard", "and route preview: why that model?", ORANGE),
         ("5", "Your turn", "fix a routing mistake, live", CYAN),
         ("6", "What routing saves", "30 prompts, spend vs baseline", RED)]
for i, (n, h, b, c) in enumerate(parts):
    x = 0.64 + (i % 3) * 4.1; y = 2.35 + (i // 3) * 1.6
    rect(s, x, y, 3.85, 1.35, CARD, EDGE); rect(s, x, y, 0.07, 1.35, c)
    rect(s, x + 0.28, y + 0.42, 0.5, 0.5, c, shape=MSO_SHAPE.OVAL)
    txt(s, x + 0.28, y + 0.42, 0.5, 0.5, [[(n, {"bold": True, "color": WHITE})]], size=15,
        align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, x + 1.0, y + 0.30, 2.7, 0.35, [[(h, {"bold": True, "color": WHITE})]], size=15)
    txt(s, x + 1.0, y + 0.70, 2.7, 0.5, [b], size=12)
callout(s, 5.70, [("Timings are from our reference run. ", {"bold": True, "color": WHITE}),
                  ("Model and image downloads come on top if your machine was not pre-loaded.", {})], h=0.7)
notes(s, f"""
Six parts. The slow ones are at the start: three vLLM servers take about {M['fleet_min']} minutes the first time, and the router about {M['serve_min']} more while it pulls its images and decision model. Talk through the concepts while they start.
""")

# 17. First routed request
s = new(); title(s, "Your first routed request")
lead(s, [("Same OpenAI call, model ", {}), ("vllm-sr/auto", {"bold": True, "color": CYAN}),
         (". The router tells you what it chose in ", {}), ("x-vsr-*", {"bold": True, "color": WHITE}),
         (" response headers.", {})])
terminal(s, 0.64, 2.35, 6.4, 3.3, "Part 3: four prompts, routed", M["route_lines"], size=12.5)
for i, (h, b, c) in enumerate([("x-vsr-selected-decision", "which rule won", ORANGE),
                               ("x-vsr-selected-model", "which backend answered", CYAN),
                               ("x-vsr-cost", "notional cost of this request", RED)]):
    y = 2.35 + i * 1.13
    rect(s, 7.35, y, 5.34, 0.98, CARD, EDGE); rect(s, 7.35, y, 0.07, 0.98, c)
    txt(s, 7.65, y + 0.17, 4.9, 0.3, [[(h, {"bold": True, "color": c})]], size=14)
    txt(s, 7.65, y + 0.53, 4.9, 0.3, [b], size=12.5)
notes(s, """
The left box is real output from the notebook. A greeting lands on the 2B, a polite rewrite on the 4B, code and maths on the 9B.
Send the header x-vsr-debug true and the router adds these headers. Your app can log them; that is how you audit routing in production.
""")

# 18. Dashboard
s = new(); title(s, "Tour the Dashboard")
lead(s, [("Open ", {}), ("http://localhost:8700", {"bold": True, "color": CYAN}),
         (". The notebook creates the admin account and prints the login.", {})])
for i, (h, b, c) in enumerate([("Decisions", "rules and priorities", ORANGE),
                               ("Signals", "task, depth, keyword", CYAN),
                               ("Topology", "the policy as a graph", RED),
                               ("Requests", "decision, model, cost", ORANGE)]):
    x = 0.64 + i * 3.09
    rect(s, x, 1.90, 2.79, 0.72, CARD, EDGE); rect(s, x, 1.90, 0.07, 0.72, c)
    txt(s, x + 0.25, 1.96, 2.4, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=15)
    txt(s, x + 0.25, 2.28, 2.4, 0.3, [b], size=12.5)
picture(s, os.path.join(ROOT, "docs", "screens", "decisions_table.png"), 0.70, 2.90, w=11.93)
notes(s, """
Open the Dashboard. Walk through Decisions first: the screenshot is that page, with the three rules, their priorities and how many requests each one has handled. Then Signals, then Topology, which draws the whole policy as a graph. Requests lists every call with its decision, model and cost.
""")

# 19. Route preview
s = new(); title(s, "Why did it pick that model?")
lead(s, [("vllm-sr route preview", {"bold": True, "color": CYAN}),
         (" runs only the signals and decisions. No model is called. You see every score.", {})])
terminal(s, 0.64, 2.35, 7.3, 2.05, "Part 5: before the fix", M["preview_404_before"], size=16)
card(s, 8.25, 2.35, 4.44, 2.05, RED, "A cheap question, sent to the 9B",
     ["task is right: facts.", "But depth scores it deep, so hard-to-large wins.",
      "It works, at about 6x the price per token."], top=False, body_size=15)
callout(s, 4.75, [("Signals are probabilities. ", {"bold": True, "color": WHITE}),
                  ("When the decision model is unsure, rules over several signals can pick the wrong tier. ", {}),
                  ("Now you fix it.", {"bold": True, "color": ORANGE})], h=0.9, accent=ORANGE)
notes(s, """
This is the most useful command in the toolkit. Route preview shows every signal score and the winning decision without calling a model.
"What does HTTP status 404 mean" is a lookup. The task signal knows that. But the depth signal leans deep, so the hard rule fires and a one-line answer goes to the 9B. That is your exercise.
""")

# 20. Your turn
s = new(); title(s, "Your turn: fix it, live")
lead(s, [("Add one keyword signal and one decision. ", {}),
         ("Apply it to the running router", {"bold": True, "color": ORANGE}), (". No restart.", {})])
terminal(s, 0.64, 2.35, 6.6, 3.2, "configs/my-workshop.yaml (the new parts)", [
    [("keywords:", {"color": ORANGE})],
    "  - name: definition_lookup",
    "    method: regex",
    r"    keywords: ['^what (does|is) .{1,60}\bmean\??$', '^define\b']",
    [("decisions:", {"color": ORANGE})],
    "  - name: definition-to-small",
    [("    priority: 400", {"color": CYAN}), ("   # beats hard-to-large (300)", {"color": GREY})],
    "    rules: keyword definition_lookup",
    "    model: Qwen/Qwen3.5-2B"], size=13)
terminal(s, 7.55, 2.35, 5.14, 2.55, "after: vllm-sr config apply", M["preview_404_after"], size=14)
callout(s, 5.85, [("Check it with route preview. ", {"bold": True, "color": WHITE}),
                  ("The two definition questions now go to the 2B. Japan and the palindrome route as before.", {})],
        h=0.75)
notes(s, """
Give people five to eight minutes. They edit one cell: a regex keyword signal and a decision at priority 400, so it is checked before the hard rule.
The cell validates the config and applies it to the running router. Then route preview proves the fix and proves nothing else moved.
[Solution: configs/exercise-solution.yaml. The notebook restores the workshop config afterwards so everyone measures the same policy in Part 6.]
""")

# 21. Cost
s = new(); title(s, "What routing saves")
lead(s, [("30 prompts through ", {}), ("vllm-sr/auto", {"bold": True, "color": CYAN}),
         (", priced against sending all of them to the 9B. ", {}),
         ("Notional prices, not a quote.", {"bold": True, "color": WHITE})])
mx = max(M["baseline_usd"], M["actual_usd"])
for i, (lbl, v, c) in enumerate([("all on Qwen3.5-9B", M["baseline_usd"], "6E7076"),
                                 ("routed, vllm-sr/auto", M["actual_usd"], RED)]):
    y = 2.55 + i * 0.95
    txt(s, 0.64, y, 2.6, 0.65, [[(lbl, {"bold": True, "color": WHITE})]], size=14, anchor=MSO_ANCHOR.MIDDLE)
    rect(s, 3.3, y, 5.2 * v / mx, 0.65, c)
    txt(s, 3.3 + 5.2 * v / mx + 0.15, y, 1.6, 0.65, [f"${v:.4f}"], size=14, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
rect(s, 10.0, 2.45, 2.69, 1.9, CARD, EDGE); rect(s, 10.0, 2.45, 0.07, 1.9, CYAN)
txt(s, 10.0, 2.65, 2.69, 0.9, [[(f"{M['saved_pct']}%", {"bold": True, "color": CYAN})]], size=44,
    align=PP_ALIGN.CENTER)
txt(s, 10.0, 3.6, 2.69, 0.4, ["saved (estimate)"], size=13, align=PP_ALIGN.CENTER)
for i, (h, b, c) in enumerate([
        ("Request mix", f"2B {M['split_small_pct']}%, 4B {M['split_medium_pct']}%, 9B {M['split_large_pct']}%", CYAN),
        ("Over-routes", f"{M['over_routes']} easy prompts went to a bigger model", ORANGE),
        ("Prices per 1M tokens", "2B $0.05/$0.20, 4B $0.10/$0.40, 9B $0.30/$1.20", RED)]):
    x = 0.64 + i * 4.1
    rect(s, x, 4.65, 3.85, 1.0, CARD, EDGE); rect(s, x, 4.65, 0.07, 1.0, c)
    txt(s, x + 0.3, 4.77, 3.45, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=14)
    txt(s, x + 0.3, 5.12, 3.45, 0.45, [b], size=12.5)
notes(s, f"""
The router records, for every request, what it spent and what the same tokens would have cost on the baseline model. Over 30 prompts it spent {M['actual_usd']:.4f} dollars against {M['baseline_usd']:.4f}: {M['saved_pct']} percent less. These are notional prices we put in the config, chosen to keep the ratio between model sizes realistic.
Look at the over-routes too. Each one is money left on the table and a rule you could add, exactly like the one you wrote.
""")

# 22. Troubleshooting
s = new(); title(s, "Troubleshooting")
rows = [("A backend exits at start", "\"Available KV cache memory\" is negative: raise its VRAM budget in sr_utils.FLEET"),
        ("Port 3000 already in use", "Start the router with --minimal --dashboard (no Grafana)"),
        ("question_type_unsupported", "vela3-fast answers choice questions only, not score questions"),
        ("Everything goes to one model", "Preview it: vllm-sr route preview. Higher priority wins among real rules"),
        ("Dashboard asks for setup", "Run sr.register_admin() in the notebook"),
        ("Router slow to start", "First run pulls images and the decision model: give it a few minutes")]
txt(s, 0.9, 1.45, 3.8, 0.3, [[("SYMPTOM", {"bold": True, "color": GREY})]], size=12.5)
txt(s, 4.9, 1.45, 7.5, 0.3, [[("FIX", {"bold": True, "color": GREY})]], size=12.5)
for i, (a, b) in enumerate(rows):
    y = 1.85 + i * 0.68
    rect(s, 0.64, y, 12.05, 0.58, CARD, EDGE); rect(s, 0.64, y, 0.07, 0.58, (ORANGE, CYAN, RED)[i % 3])
    txt(s, 0.9, y, 3.9, 0.58, [[(a, {"bold": True, "color": WHITE})]], size=13, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 4.9, y, 7.6, 0.58, [b], size=12.5, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Every row here is something we hit while building this workshop. If a cell fails, check this slide first.")

# 23. Learn more
s = new(); title(s, "Learn more")
for i, (h, u, b, c) in enumerate([
        ("vLLM Semantic Router", "vllm-sr.ai", "Docs, recipes, the v0.5 migration guide", ORANGE),
        ("Source", "github.com/vllm-project/semantic-router", "Apache-2.0, issues and releases", CYAN),
        ("vLLM on ROCm", "docs.vllm.ai", "Serving the backends on AMD GPUs", RED),
        ("Qwen3.5 models", "huggingface.co/Qwen", "Qwen3.5-2B, 4B and 9B model cards", ORANGE)]):
    y = 1.55 + i * 1.05
    rect(s, 0.64, y, 12.05, 0.88, CARD, EDGE); rect(s, 0.64, y, 0.07, 0.88, c)
    txt(s, 0.9, y + 0.12, 4, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=15)
    txt(s, 0.9, y + 0.48, 4.5, 0.3, [b], size=12)
    txt(s, 5.6, y, 6.8, 0.88, [[(u, {"bold": True, "color": CYAN})]], size=18, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Where to go next. The docs site has recipes for guardrails, semantic caching and multi-model plans that we did not cover today.")

# 24. Closing
s = new("Closing logo slide")
notes(s, "Thank you. Questions.")



# ============================================================================ notes + section 2
from talk_notes import talk_notes
WORKSHOP = list(prs.slides)
assert len(WORKSHOP) == 24, len(WORKSHOP)
for i, t in talk_notes(M).items():
    notes(WORKSHOP[i - 1], t)
exec(open(os.path.join(HERE, "deep_dive.py")).read())


def add_sections(prs, sections):
    """sections: [(name, [slides])]. Writes p14:sectionLst, which PowerPoint shows as sections."""
    import uuid
    P = "http://schemas.openxmlformats.org/presentationml/2006/main"
    P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
    pres = prs.part._element
    ext_lst = pres.find(qn("p:extLst"))
    if ext_lst is None:
        ext_lst = etree.SubElement(pres, qn("p:extLst"))
    uri = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
    for e in ext_lst.findall(qn("p:ext")):
        if e.get("uri") == uri:
            ext_lst.remove(e)
    ext = etree.Element(qn("p:ext"), uri=uri)
    lst = etree.SubElement(ext, "{%s}sectionLst" % P14, nsmap={"p14": P14})
    for name, slides in sections:
        sec = etree.SubElement(lst, "{%s}section" % P14, name=name, id="{%s}" % str(uuid.uuid4()).upper())
        ids = etree.SubElement(sec, "{%s}sldIdLst" % P14)
        for sl in slides:
            etree.SubElement(ids, "{%s}sldId" % P14, id=str(sl.slide_id))
    ext_lst.insert(0, ext)


add_sections(prs, [("Workshop presentation (10 to 15 min)", WORKSHOP),
                   ("vLLM Semantic Router in depth (support slides)", DD)])


# ============================================================================ fonts
def fix_latin(el):
    for lat in el.iter(qn("a:latin")):
        tf = lat.get("typeface", "")
        if tf.startswith("+"):
            continue
        if not tf.startswith("Klavika"):
            lat.set("typeface", REG)


for s in prs.slides:
    fix_latin(s.element)
    for sh in s.shapes:
        if sh.has_text_frame:
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    if not r.font.name:
                        r.font.name = REG
    if s.has_notes_slide:
        fix_latin(s.notes_slide.element)
for m in prs.slide_masters:
    fix_latin(m.element)
    for l in m.slide_layouts:
        fix_latin(l.element)
for part in prs.part.package.iter_parts():
    pn = str(part.partname)
    if "/theme/" in pn:
        x = part.blob.decode("utf8")
        x = re.sub(r'(<a:majorFont>\s*<a:latin typeface=")[^"]*', r"\1" + BOLD, x)
        x = re.sub(r'(<a:minorFont>\s*<a:latin typeface=")[^"]*', r"\1" + REG, x)
        part._blob = x.encode("utf8")
    elif "notesMaster" in pn or "handoutMaster" in pn:
        fix_latin(part._element) if hasattr(part, "_element") else None

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))

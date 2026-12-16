"""Build the agent routing workshop deck on the AMD corporate template.

Run:  ../.venv/bin/python build_deck.py
Needs: amd_native.pptx (the AMD slide template),
       ../data/measured.json (numbers from the executed notebook),
       ../docs/diagrams/*.png.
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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
M = json.load(open(os.path.join(ROOT, "data", "measured.json")))
OUT = os.path.join(ROOT, "docs", "vLLM_SR_agent_routing.pptx")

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
D = os.path.join(ROOT, "docs", "diagrams")
MODES = {m["mode"]: m for m in M["modes"]}
ALL9, TASK, STEP = MODES["all on 9B"], MODES["per task"], MODES["per step"]

# 1. Title
s = new("Title Slide - No Image")
s.shapes.title.text = "Route every step of an agent"
s.placeholders[12].text = "vLLM Semantic Router for agents on AMD Radeon"
notes(s, """
Good morning. An agent does not ask a model one question. To finish one task it calls the model again and again: to pick a tool, to read what the tool returned, to write the answer.
Today you put a router in front of that agent, so every one of those calls goes to the cheapest model that can handle it, and you measure whether the agent still gets the job done.
""")

# 2. Hosts
s = new(); title(s, "Your hosts")
for i, x in enumerate((0.64, 6.80)):
    rect(s, x, 1.60, 5.9, 3.6, CARD, EDGE); rect(s, x, 1.60, 5.9, 0.07, (ORANGE, CYAN)[i])
    rect(s, x + 0.35, 2.05, 1.5, 1.5, "2A2A2A", shape=MSO_SHAPE.OVAL)
    txt(s, x + 2.15, 2.25, 3.5, 0.4, [[("[Speaker name]", {"bold": True, "color": WHITE})]], size=20)
    txt(s, x + 2.15, 2.75, 3.5, 0.6, ["[Role, team]"], size=14)
picture(s, os.path.join(HERE, "qr-vllm-sr.png"), 10.95, 5.45, w=1.15, frame=False)
txt(s, 7.2, 5.62, 3.6, 0.8, [[("Project docs", {"bold": True, "color": WHITE})], "vllm-sr.ai"], size=15,
    align=PP_ALIGN.RIGHT)
notes(s, """
[Fill in speaker names and roles before the event.] One sentence each on who you are. The QR code opens the vLLM Semantic Router documentation.
""")

# 3. Before you start
s = new(); title(s, "Before you start")
lead(s, [("One machine with a ", {}), ("48 GB Radeon PRO W7900", {"bold": True, "color": WHITE}),
         (", Docker, and the workshop folder. Start the models as soon as the notebook is open.", {})])
for i, (h, b, c) in enumerate([
        ("GPU", ["Radeon PRO W7900, 48 GB", "ROCm driver loaded", "run rocm-smi now"], ORANGE),
        ("Docker", ["vLLM and router images", "already pulled", "ports 8001-8003, 8899, 8700"], CYAN),
        ("Models", ["Qwen3.5-2B, 4B and 9B", "already downloaded", "tool calling switched on"], RED),
        ("Notebook", ["the workshop notebook", "harness.py: the agent", "agent_utils.py: plumbing"], ORANGE)]):
    card(s, 0.64 + i * 3.09, 2.35, 2.79, 2.3, c, h, b, badge=i + 1)
callout(s, 4.95, [("Do it now: ", {"bold": True, "color": WHITE}),
                  ("open the notebook and run Parts 1 and 2. ", {}),
                  ("The three models take a few minutes to start; they load while we talk.", {"color": CYAN})])
notes(s, """
Ask everyone to open the notebook and run the first two parts now. Part 2 starts the three models, and the first start compiles kernels, so it takes a few minutes. That happens while we go through the concepts.
If rocm-smi shows no GPU, raise a hand and one of us comes over.
""")

# 4. Agenda
s = new("Agenda"); s.shapes.title.text = "Agenda"
items = [("01", "An agent is many requests", "Why the router sees every step"),
         ("02", "One step, end to end", "Harness, router, decision model, backend"),
         ("03", "A policy for agent steps", "Choose a tool, read a result, chat"),
         ("04", "Per step or per task", "Two headers change the behaviour"),
         ("05", "Any harness", "Ours, then Hermes Agent, unchanged"),
         ("06", "Measure", "Eight tasks, three modes: cost and success")]
for i, (n, h, b) in enumerate(items):
    y = 1.42 + i * 0.87
    rect(s, 4.55, y, 8.14, 0.74, CARD, EDGE); rect(s, 4.55, y, 0.07, 0.74, (ORANGE, CYAN, RED)[i % 3])
    txt(s, 4.85, y + 0.17, 0.55, 0.38, [[(n, {"bold": True, "color": (ORANGE, CYAN, RED)[i % 3]})]], size=20)
    txt(s, 5.55, y + 0.11, 6.9, 0.3, [[(h, {"bold": True, "color": WHITE})]], size=15)
    txt(s, 5.55, y + 0.42, 6.9, 0.25, [b], size=12, color=GREY)
notes(s, """
Three concepts, about ten minutes, then the notebook for the rest of the hour.
""")

# 5. App vs agent
s = new(); title(s, "An agent is many requests")
picture(s, os.path.join(D, "01-app-vs-agent.png"), 0.9, 1.45, w=11.5)
callout(s, 5.75, [("The router does the same thing in both cases: ", {"bold": True, "color": WHITE}),
                  ("one request in, one model out. The agent just asks more often, so one task can use several models.", {})])
notes(s, """
On the left, what most routing demos show: an app sends one question, the router picks one model, done.
On the right, an agent. The program that runs it is called an agent harness: it sends the conversation to the model, runs the tools the model asks for, and repeats until the task is done. For one task it sends a request to choose a tool, another to read the result, maybe another to answer. Each one reaches the router as its own request.
The rule never changes: one request, one model. What changes is that a single task now crosses the router several times, and each crossing is a chance to pick a cheaper model.
The agent itself knows nothing about this. Its model endpoint is the router, and its model name is vllm-sr/auto.
""")

# 6. Lifecycle
s = new(); title(s, "One step, end to end")
picture(s, os.path.join(D, "02-lifecycle-per-step.png"), 1.2, 1.35, w=10.9)
notes(s, f"""
This is the path of one agent step. The harness sends the conversation so far and its tool list. The router asks the decision model all its questions in one call, a small model on the CPU. It matches a decision and forwards the step to exactly one backend.
The reply comes back with x-vsr headers: which decision, which model, which signals matched. You will read those headers in the notebook.
If the reply is a tool call, the harness runs the tool and the whole path starts again. On our stack the first step of a task spent about {M['route_ms_first']} milliseconds in routing, almost all of it the decision model on the CPU. Later steps took about {M['route_ms_later']} milliseconds: the user message has not changed, so the router reuses the answers. One decision-model call per task, not per step.
""")

# 7. What the router can see
s = new(); title(s, "What the router can see in an agent step")
card(s, 0.64, 1.55, 5.9, 3.3, CYAN, "From the request's structure",
     ["No model involved, so the answer is exact.", "",
      "has_tools: the request declares tools",
      "tool_loop: the latest message is a tool result",
      "", "These change from step to step."], top=False)
card(s, 6.80, 1.55, 5.9, 3.3, ORANGE, "From the user's message",
     ["The decision model answers plain-language questions.", "",
      "task: chat, lookup, writing, analysis",
      "depth: instant, light, multi_step",
      "", "The user's message is the same for every step of a task."], top=False)
callout(s, 5.15, [("So the step is told apart by structure, the task by meaning. ", {"bold": True, "color": WHITE}),
                  ("A policy for agents needs both.", {})])
notes(s, """
This is the key idea of the policy. The decision model reads the user's message. But in an agent loop the user's message does not change: step two of a task carries the same question as step one.
What does change is the request's structure. In step two the last message is a tool result. The router has conversation signals that read exactly that, with no model involved: does the request declare tools, is the agent inside a tool loop.
So meaning tells us what kind of task it is, structure tells us where in the task we are.
""")

# 8. The policy
s = new(); title(s, "A policy for agent steps")
rows = [("300", "hard-to-9b", "multi-step reasoning, at any step", "9B", RED),
        ("250", "tool-results-to-4b", "reading a tool result", "4B", ORANGE),
        ("200", "plan-tools-to-9b", "tools available, not small talk: pick the tool", "9B", RED),
        ("100", "easy-to-2b", "everything else: greetings, thanks", "2B", CYAN)]
for i, (p, n, rule, m, c) in enumerate(rows):
    y = 1.50 + i * 0.95
    rect(s, 0.64, y, 12.05, 0.80, CARD, EDGE); rect(s, 0.64, y, 0.07, 0.80, c)
    txt(s, 0.95, y + 0.22, 0.8, 0.4, [[(p, {"bold": True, "color": GREY})]], size=16)
    txt(s, 1.85, y + 0.22, 3.4, 0.4, [[(n, {"bold": True, "color": WHITE})]], size=16)
    txt(s, 5.3, y + 0.24, 5.6, 0.4, [rule], size=14)
    txt(s, 11.2, y + 0.18, 1.3, 0.45, [[(m, {"bold": True, "color": c})]], size=20, align=PP_ALIGN.RIGHT)
callout(s, 5.45, [("Highest priority that matches wins. ", {"bold": True, "color": WHITE}),
                  ("A typical tool task: the 9B chooses the tool, the 4B reads the result and answers.", {})])
notes(s, """
Four decisions. Hard reasoning always goes to the 9B. A step that reads a tool result goes to the 4B. A fresh request that needs tools goes to the 9B, because picking the right tool is the step small models get wrong. Everything else, greetings and thanks, goes to the 2B.
So a typical tool task becomes: 9B chooses the tool, 4B reads the result and writes the answer.
""")

# 9. Per step vs per task
s = new(); title(s, "Per step or per task")
picture(s, os.path.join(D, "03-per-step-vs-per-task.png"), 0.9, 1.40, w=7.6)
terminal(s, 8.85, 1.50, 3.84, 2.1, "per-task mode: two headers", [
    "x-session-id: task-1234",
    "x-conversation-id: task-1234"], size=12)
txt(s, 8.85, 3.85, 3.84, 2.0, [
    [("Conversation protection ", {"bold": True, "color": WHITE}),
     ("holds the first model while a tool cycle runs. No headers: every step is routed on its own.", {})],
    "",
    [("Why keep one model? ", {"bold": True, "color": WHITE}),
     ("A new model re-reads the whole conversation, and tool-call style can differ.", {})]], size=13)
notes(s, """
Switching models mid-task is not free. A new model has to read the whole conversation again, and two models may format tool calls a little differently. Sometimes you want one model for the whole task.
The router does both with one config. Send two headers that name the conversation, and conversation protection keeps the model the task started with while the tool cycle runs. Send none, and every step is routed on its own.
In the notebook you will see the trace say hold_current when protection keeps the model.
""")

# 10. Any harness
s = new(); title(s, "Any harness: change the endpoint, nothing else")
terminal(s, 0.64, 1.50, 6.0, 2.6, "hermes-home/config.yaml", [
    "model:",
    '  default: "vllm-sr/auto"',
    '  provider: "custom"',
    '  base_url: "http://localhost:8899/v1"'], size=13)
txt(s, 7.0, 1.55, 5.7, 2.6, [
    [("Hermes Agent", {"bold": True, "color": WHITE}), (": open source, its own tools and loop. ", {}),
     (f"On the reference run its first step went to the 9B, the step reading the command output to the 4B.", {})],
    "",
    [("vllm-sr connect", {"bold": True, "color": CYAN}),
     (" writes the same change for Claude Code, Codex and Pi.", {})]], size=14)
callout(s, 4.55, [("The router sees one more client ", {"bold": True, "color": WHITE}),
                  ("that sends tools and tool results. It never needs to know which harness it is.", {})])
notes(s, """
Our notebook agent is small so you can read it. A real harness works the same way. Hermes Agent is an open-source harness from Nous Research; we use it because it is free, runs locally, and talks to any OpenAI-compatible server, and we did not write it, so it shows routing needs no code changes. For Hermes you only change its model settings: the router's base URL and the model name vllm-sr/auto. In the notebook you run Hermes against the router and read the router's log: the same pattern, 9B for the first step, 4B for the step that reads the command output.
The vllm-sr command line can write that change for you for Claude Code, Codex and Pi.
""")

# 11. What you will measure
s = new(); title(s, "What you will measure")
for i, (m, c) in enumerate(((ALL9, GREY), (TASK, ORANGE), (STEP, CYAN))):
    x = 0.64 + i * 4.1
    rect(s, x, 1.55, 3.8, 2.9, CARD, EDGE); rect(s, x, 1.55, 3.8, 0.07, c)
    txt(s, x + 0.3, 1.85, 3.3, 0.4, [[(m["mode"], {"bold": True, "color": WHITE})]], size=18)
    txt(s, x + 0.3, 2.45, 3.3, 0.6, [[(m["vs_first"] if i else "baseline", {"bold": True, "color": c})]], size=30)
    txt(s, x + 0.3, 3.25, 3.3, 1.0, [f"{m['passed']} tasks passed", f"{m['steps']} model calls"], size=14)
callout(s, 4.75, [("Eight tasks, notional prices. ", {"bold": True, "color": WHITE}),
                  ("Cheaper only counts if the tasks still pass, so the notebook checks every answer.", {})])
notes(s, f"""
At the end you run eight tasks three ways: everything on the 9B, routed per task, routed per step. On the reference run per task cost {TASK['vs_first']} and per step {STEP['vs_first']} against the 9B, with {STEP['passed']} tasks passing in per-step mode.
The prices are notional; local models bill nothing. What matters is the comparison, and that we check every answer, because a cheaper agent that fails its task is not cheaper. And count the calls: when we built this, a tool bug made the 4B loop, and per step cost more than the 9B alone.
""")

# 12. Hands-on
divider("Hands-on", "Part 3 onwards in the notebook: the router, the agent, per step or per task, Hermes, your turn, the measurement",
        "Switch to the notebook. Everyone should have the three models up by now; if not, help them while the others start the router.")

# 13. Takeaways
s = new(); title(s, "Takeaways")
for i, (h, b, c) in enumerate([
        ("Every step routed", ["An agent's model endpoint can be a router.", "Nothing else in the agent changes."], CYAN),
        ("Two signal kinds", ["Conversation signals see where the agent is;", "the decision model sees what was asked."], ORANGE),
        ("Step or task", ["Two headers choose between cheaper steps", "and one model per task."], RED),
        ("Check success", ["Cost without the pass rate", "says nothing."], CYAN)]):
    card(s, 0.64 + i * 3.09, 1.6, 2.79, 2.6, c, h, b, badge=i + 1)
notes(s, "[End of the session] Recap the four points, point at the exercises at the end of the notebook, and take questions.")

prs.save(OUT)
print("wrote", OUT, "slides:", len(prs.slides))

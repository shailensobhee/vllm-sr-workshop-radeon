"""Render the notebook diagrams to PNG with matplotlib.

Run: .venv/bin/python docs/diagrams/build_diagrams.py
Colours: 2B cyan, 4B orange, 9B red.
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = os.path.dirname(os.path.abspath(__file__))
plt.rcParams["font.family"] = ["Liberation Sans", "DejaVu Sans"]
INK, GREY, LINE, PANEL = "#1d1f22", "#5e6168", "#c9ccd1", "#f4f5f7"
TIER = {"2B": "#00A3BF", "4B": "#F26522", "9B": "#ED1C24"}


def box(ax, x, y, w, h, title, sub=None, accent=None, fill="white", size=13, subsize=10.5, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc=fill, ec=LINE, lw=1.3, zorder=3))
    if accent:
        ax.add_patch(FancyBboxPatch((x, y), 0.07, h, boxstyle="square,pad=0", fc=accent, ec="none", zorder=4))
    n = sub.count("\n") + 1 if sub else 0
    line = subsize / 72 * 1.25                      # one sub line, in inches (canvas units)
    cy = y + h / 2 + (n * line / 2 if sub else 0)
    ax.text(x + w / 2, cy, title, ha="center", va="center", fontsize=size, color=INK,
            fontweight="bold" if bold else "normal", zorder=5)
    if sub:
        ax.text(x + w / 2, cy - size / 72 * 0.95 - n * line / 2, sub, ha="center", va="center",
                fontsize=subsize, color=GREY, linespacing=1.25, zorder=5)


def arrow(ax, x1, y1, x2, y2, col=GREY, ls="-", lw=1.5):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13,
                                 color=col, lw=lw, linestyle=ls, shrinkA=0, shrinkB=0))


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=160)
    ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), bbox_inches="tight", facecolor="white", pad_inches=0.15)
    plt.close(fig)
    print("wrote", name)


def d1_one_request_vs_agent():
    """Left: an app sends one request. Right: an agent sends one request per step."""
    fig, ax = canvas(12, 4.6)
    ax.text(2.9, 4.35, "An app: one question, one request", ha="center", fontsize=14, fontweight="bold", color=INK)
    box(ax, 0.2, 2.0, 1.7, 0.8, "App", "one question")
    box(ax, 2.5, 2.0, 1.5, 0.8, "Router", "picks 1 model")
    box(ax, 4.5, 2.0, 1.2, 0.8, "9B", accent=TIER["9B"])
    arrow(ax, 1.9, 2.4, 2.5, 2.4); arrow(ax, 4.0, 2.4, 4.5, 2.4)
    ax.text(2.9, 1.2, "1 question = 1 request = 1 model", ha="center", fontsize=11, color=GREY)
    ax.plot([6.15, 6.15], [0.3, 4.4], color=LINE, ls="--", lw=1)
    ax.text(9.1, 4.35, "An agent: one task, one request per step", ha="center", fontsize=14, fontweight="bold", color=INK)
    box(ax, 6.5, 1.2, 1.6, 2.4, "Agent", "plan\ncall tools\nanswer", subsize=10)
    box(ax, 8.6, 1.2, 1.4, 2.4, "Router", "picks 1 model\nper request", subsize=10)
    steps = [("step 1: choose a tool", "9B", 3.1), ("step 2: read the result", "4B", 2.4), ("step 3: short reply", "2B", 1.7)]
    for label, tier, y in steps:
        arrow(ax, 8.1, y, 8.6, y)
        box(ax, 10.5, y - 0.27, 1.3, 0.54, tier, accent=TIER[tier], size=12)
        arrow(ax, 10.0, y, 10.5, y)
        ax.text(8.35, y + 0.1, label.split(":")[0], ha="center", fontsize=8.5, color=GREY)
    ax.text(9.1, 0.65, "1 task = several requests; each request still goes to 1 model", ha="center", fontsize=11, color=GREY)
    save(fig, "01-app-vs-agent.png")


def d2_lifecycle_per_step():
    """The request lifecycle, repeated for every step of the agent loop."""
    fig, ax = canvas(12, 6.0)
    lanes = [("Harness", "the agent loop", 1.0), ("Router", "vllm-sr :8899", 4.0),
             ("Decision model", "vela3-fast, CPU", 7.0), ("Chat backend", "2B / 4B / 9B, GPU", 10.2)]
    for name, sub, x in lanes:
        box(ax, x - 0.9, 5.15, 1.8, 0.7, name, sub, fill=PANEL, size=12, subsize=9.5)
        ax.plot([x, x], [0.35, 5.15], color=LINE, lw=1.2, zorder=1)
    y = 4.75
    rows = [("request: messages + tools, model vllm-sr/auto", 1.0, 4.0, "-"),
            ("signal questions, one call", 4.0, 7.0, "-"),
            ("typed answers", 7.0, 4.0, "--")]
    for text, a, b, ls in rows:
        arrow(ax, a, y, b, y, ls=ls); ax.text((a + b) / 2, y + 0.08, text, ha="center", fontsize=9.5, color=INK)
        y -= 0.45
    ax.add_patch(FancyBboxPatch((3.0, y - 0.22), 2.0, 0.42, boxstyle="round,pad=0,rounding_size=0.05",
                                fc="#3c3f44", ec="none", zorder=3))
    ax.text(4.0, y - 0.01, "match a decision", ha="center", va="center", fontsize=9.5, color="white", fontweight="bold", zorder=5)
    y -= 0.6
    arrow(ax, 4.0, y, 10.2, y); ax.text(7.1, y + 0.08, "the step goes to ONE model", ha="center", fontsize=9.5, color=INK)
    y -= 0.45
    arrow(ax, 10.2, y, 4.0, y, ls="--"); ax.text(7.1, y + 0.08, "reply: a tool call or the answer", ha="center", fontsize=9.5, color=INK)
    y -= 0.45
    arrow(ax, 4.0, y, 1.0, y, ls="--"); ax.text(2.5, y + 0.08, "reply + x-vsr-* headers", ha="center", fontsize=9.5, color=INK)
    ax.add_patch(FancyBboxPatch((0.15, 0.35), 1.7, y - 0.55, boxstyle="round,pad=0,rounding_size=0.06",
                                fc="#fff4f4", ec=TIER["9B"], lw=1.2, zorder=3))
    ax.text(1.0, (0.35 + y - 0.2) / 2, "tool call?\nrun it, then\nsend the next step", ha="center",
            va="center", fontsize=9.5, color=INK, zorder=5)
    ax.text(6.4, 0.5, "The whole sequence repeats for every step, and every step can land on a different model.",
            ha="center", fontsize=11, color=GREY, style="italic",
            bbox=dict(fc="white", ec="none", pad=2), zorder=5)
    save(fig, "02-lifecycle-per-step.png")


def d3_per_step_vs_per_task():
    fig, ax = canvas(12, 3.6)
    rows = [("Per step  (default)", ["9B", "4B", "2B"], "each step routed on its own", 2.45),
            ("Per task  (session headers)", ["9B", "9B", "9B"], "the first choice holds for the whole task", 0.85)]
    for title, tiers, note, y in rows:
        ax.text(0.2, y + 0.3, title, fontsize=13, fontweight="bold", color=INK, va="center")
        ax.text(0.2, y - 0.1, note, fontsize=10.5, color=GREY, va="center")
        for i, (t, lab) in enumerate(zip(tiers, ["choose a tool", "read the result", "reply"])):
            x = 5.0 + i * 2.35
            box(ax, x, y - 0.25, 1.9, 0.75, t, lab, accent=TIER[t], size=12, subsize=9.5)
            if i:
                arrow(ax, x - 0.45, y + 0.12, x, y + 0.12)
    save(fig, "03-per-step-vs-per-task.png")


def d4_topology():
    fig, ax = canvas(12, 4.2)
    box(ax, 0.2, 1.5, 2.3, 1.2, "Jupyter", "notebook + harness.py")
    ax.add_patch(FancyBboxPatch((3.1, 0.6), 3.2, 3.1, boxstyle="round,pad=0,rounding_size=0.08", fc=PANEL, ec=LINE, lw=1))
    ax.text(4.7, 3.45, "CPU", ha="center", fontsize=11, color=GREY)
    box(ax, 3.35, 2.15, 2.7, 0.95, "Router", ":8899 API   :8080 admin")
    box(ax, 3.35, 0.85, 2.7, 0.95, "Decision model", "vela3-fast", bold=True)
    box(ax, 6.7, 2.95, 1.8, 0.7, "Dashboard", ":8700", size=11, subsize=9.5)
    ax.add_patch(FancyBboxPatch((8.9, 0.3), 2.9, 3.6, boxstyle="round,pad=0,rounding_size=0.08", fc=PANEL, ec=LINE, lw=1))
    ax.text(10.35, 3.6, "GPU, 48 GB budget", ha="center", fontsize=11, color=GREY)
    for i, (t, port, gib) in enumerate([("9B", 8003, 21.1), ("4B", 8002, 13.4), ("2B", 8001, 9.6)]):
        box(ax, 9.15, 2.5 - i * 1.0, 2.4, 0.8, f"Qwen3.5-{t}", f":{port}   {gib} GiB", accent=TIER[t], size=11.5, subsize=9.5)
    arrow(ax, 2.5, 2.3, 3.35, 2.6)
    arrow(ax, 4.7, 2.15, 4.7, 1.8)
    for i in range(3):
        arrow(ax, 6.05, 2.6, 9.15, 2.9 - i * 1.0)
    save(fig, "04-topology.png")


if __name__ == "__main__":
    d1_one_request_vs_agent()
    d2_lifecycle_per_step()
    d3_per_step_vs_per_task()
    d4_topology()

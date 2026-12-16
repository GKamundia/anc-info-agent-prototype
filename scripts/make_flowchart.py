"""Draw the flowchart of version 2 (figures/fig1_flow.png). Run from the project folder: python scripts/make_flowchart.py"""
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyArrowPatch, Polygon, Rectangle


fig, ax = plt.subplots(figsize=(6.6, 3.9))
ax.set_xlim(0, 16); ax.set_ylim(-1.1, 8.4); ax.set_aspect("equal"); ax.axis("off")
CODE, MODEL, FIXED, INK = "#dbe9f5", "#fbe0cc", "#e6e6e6", "#222222"


def put(x, y, text, size=6.3):
    ax.text(x, y, text, ha="center", va="center", fontsize=size, color=INK, zorder=5)


def oval(x, y, text, w=1.7, h=0.85):
    ax.add_patch(Ellipse((x, y), w, h, fc="white", ec=INK, lw=1.0, zorder=3)); put(x, y, text)


def box(x, y, text, w, h, fc):
    ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, fc=fc, ec=INK, lw=1.0, zorder=3)); put(x, y, text)


def diamond(x, y, text, w, h):
    ax.add_patch(Polygon([(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)], fc="white", ec=INK, lw=1.0, zorder=3)); put(x, y, text, 6.1)


def para(x, y, text, w, h, fc, s=0.28):
    ax.add_patch(Polygon([(x - w / 2 + s, y + h / 2), (x + w / 2 + s, y + h / 2), (x + w / 2 - s, y - h / 2), (x - w / 2 - s, y - h / 2)], fc=fc, ec=INK, lw=1.0, zorder=3)); put(x, y, text)


def arrow(a, b, label=None, dx=0.15, dy=0.12):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=10, color=INK, lw=1.0, zorder=2, shrinkA=0, shrinkB=0))
    if label:
        ax.text((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2 + dy, label, fontsize=6.6, fontweight="bold", color=INK, zorder=6)


top, low = 5.2, 2.2
oval(1.0, top, "Start")
para(3.6, top, "Her question\n(English or\nSwahili)", 2.2, 1.1, "white")
diamond(6.9, top, "Danger sign or\noverride attempt?\n(code rules)", 3.6, 1.9)
box(10.1, top, "Find the closest\nguidance\n(code)", 2.6, 1.1, CODE)
diamond(13.5, top, "Best match\n\u2265 0.60?", 2.8, 1.8)
arrow((1.45, top), (2.35, top)); arrow((4.8, top), (5.1, top))
arrow((8.7, top), (8.95, top), "No", dx=-0.45, dy=0.3); arrow((11.3, top), (12.1, top))
para(6.9, 7.6, "Go to a health facility now,\nor ask a health worker", 3.7, 1.0, FIXED); arrow((6.9, top + 0.9), (6.9, 7.1), "Yes")
para(13.5, 7.6, "Ask a health worker", 3.0, 0.9, FIXED); arrow((13.5, top + 0.9), (13.5, 7.15), "No")
box(13.5, low, "Model writes a short\nreply from the\nguidance", 2.9, 1.2, MODEL); arrow((13.5, top - 0.9), (13.5, low + 0.6), "Yes")
diamond(9.4, low, "Reply free of\na dose?\n(code check)", 4.2, 2.0); arrow((12.05, low), (11.5, low))
para(5.4, low, "Reply with\nsafety footer", 2.6, 1.0, CODE); arrow((7.3, low), (6.7, low), "Yes", dy=0.15)
oval(2.2, low, "End"); arrow((4.05, low), (3.05, low))
para(9.4, -0.5, "Ask a health worker", 3.2, 0.95, FIXED); arrow((9.4, low - 1.0), (9.4, -0.0), "No")

fig.savefig("figures/fig1_flow.png", dpi=200, bbox_inches="tight")

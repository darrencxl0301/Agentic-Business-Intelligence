"""Draws the figure used in the README from what the agent command actually prints (no model call, no numbers typed in by hand), and prints the time of each call.

  python3 docs/make_figures.py --db /path/to/claims.duckdb        # writes docs/img/answers.png

Needs matplotlib (requirements-dev.txt). Each public question is run through `run_agent.py` exactly as the evaluator runs it.
"""
import argparse, json, os, re, statistics, subprocess, sys, time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "img")
AS_OF = "2026-11-30"
QUESTIONS = {
    "Q1": "How many approved claims were there last month?",
    "Q2": "What is the total approved claim amount in SGD for the last 12 months, by month?",
    "Q3": "What is the average claim size by country?",
    "Q4": "Who are the top 10 providers by claim amount?",
    "Q5": "How many providers do we have by type?",
    "Q6": "What are the top 10 diagnoses by number of claims?",
    "Q7": "Which specialty has the highest claim volume?",
    "Q8": "Compare Singapore and Malaysia on claim amount and visit volume, monthly, last 6 months.",
    "Q9": "How many claims did we reject last quarter?",
    "Q10": "Show me the diagnosis notes for the highest-value claim.",
}

BLUE, ORANGE = "#257de0", "#f47230"            # categorical slots 1 and 2 of the reference palette
INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.edgecolor": BASE, "axes.linewidth": 0.8, "figure.facecolor": "white", "axes.facecolor": "white"})


def ask(db, q):
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, os.path.join(ROOT, "run_agent.py"), "--question", q, "--as-of", AS_OF],
                       capture_output=True, text=True, env=dict(os.environ, CLAIMS_DB=db), cwd=ROOT)
    return json.loads(p.stdout), time.monotonic() - t0


def table(out):
    d = out["data"]
    return d["columns"], d["rows"]


def style(ax, grid="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def title(ax, head, sub):
    ax.set_title(head, loc="left", fontsize=10, fontweight="bold", color=INK, pad=20)
    ax.text(0, 1.03, sub, transform=ax.transAxes, fontsize=8, color=INK2, va="bottom")


def hbar(ax, labels, values, fmt, color=BLUE):
    y = range(len(values))
    ax.barh(list(y), values, color=color, height=0.62)
    ax.set_yticks(list(y)); ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.18)
    for i, v in enumerate(values):
        ax.text(v + max(values) * 0.015, i, fmt(v), va="center", fontsize=8, color=INK)
    style(ax, "x"); ax.set_xticks([])
    ax.spines["bottom"].set_visible(False); ax.spines["left"].set_color(BASE)
    ax.grid(False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    a = ap.parse_args()
    db = os.path.abspath(a.db)
    os.makedirs(OUT, exist_ok=True)
    res, wall = {}, {}
    for k, q in QUESTIONS.items():
        runs = [ask(db, q) for _ in range(3)]                   # three calls each, median time (the first one pays for a cold file cache)
        res[k], wall[k] = runs[-1][0], statistics.median(t for _, t in runs)
        print(f"{k:<4} {wall[k]:5.1f}s  {res[k].get('pipeline')}")

    fig, ax = plt.subplots(2, 2, figsize=(11, 7.2))
    fig.subplots_adjust(left=0.2, right=0.97, top=0.9, bottom=0.07, hspace=0.62, wspace=0.62)

    # Q2: monthly approved amount (one series, endpoint labelled)
    c, r = table(res["Q2"])
    months, amt = [x[0] for x in r], [float(x[1]) for x in r]
    a1 = ax[0][0]
    a1.plot(range(len(amt)), amt, color=BLUE, linewidth=2, solid_capstyle="round")
    a1.plot([len(amt) - 1], [amt[-1]], "o", color=BLUE, markersize=8, markeredgecolor="white", markeredgewidth=2)
    a1.annotate(f"{amt[-1]:,.0f}", (len(amt) - 1, amt[-1]), xytext=(0, 9), textcoords="offset points", ha="center", fontsize=8)
    a1.set_xticks([0, len(amt) // 2, len(amt) - 1]); a1.set_xticklabels([months[0], months[len(amt) // 2], months[-1]], fontsize=8)
    a1.set_xlim(-0.4, len(amt) - 0.4)
    a1.set_ylim(min(amt) * 0.9, max(amt) * 1.08)
    a1.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:.0f}K"))
    style(a1); title(a1, "Q2  Approved claim amount by month", "SGD, last 12 complete months")

    # Q4: top providers
    c, r = table(res["Q4"])
    hbar(ax[0][1], [str(x[1]) for x in r], [float(x[2]) for x in r], lambda v: f"{v / 1000:,.0f}K")
    title(ax[0][1], "Q4  Top 10 providers by claim amount", "SGD, approved claims; unknown providers excluded")

    # Q6: top diagnoses
    c, r = table(res["Q6"])
    hbar(ax[1][0], [re.sub(r"\s*-\s*variant\s*\d+$", "", str(x[1])) for x in r], [float(x[2]) for x in r], lambda v: f"{v:,.0f}")
    title(ax[1][0], "Q6  Top 10 diagnoses by number of claims", "claims, all statuses except voided")

    # Q8: Singapore vs Malaysia, two series labelled at their ends
    c, r = table(res["Q8"])
    ix = {n: i for i, n in enumerate(c)}
    mcol = next(n for n in c if n.startswith("amount") or "amount" in n)
    months = sorted({x[ix["month"]] for x in r})
    a4 = ax[1][1]
    for country, colour in (("SG", BLUE), ("MY", ORANGE)):
        ys = [next(float(x[ix[mcol]]) for x in r if x[ix["month"]] == m and x[ix["country"]] == country) for m in months]
        a4.plot(range(len(ys)), ys, color=colour, linewidth=2, solid_capstyle="round")
        a4.plot([len(ys) - 1], [ys[-1]], "o", color=colour, markersize=8, markeredgecolor="white", markeredgewidth=2)
        a4.annotate(f"{country}  {ys[-1] / 1000:.1f}K", (len(ys) - 1, ys[-1]), xytext=(8, 0), textcoords="offset points", va="center", fontsize=8, color=INK)
    a4.set_xticks(range(len(months))); a4.set_xticklabels([m[2:] for m in months], fontsize=8)
    a4.set_xlim(-0.2, len(months) - 1 + 1.1)
    a4.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:.0f}K"))
    a4.set_ylim(0, None)
    style(a4); title(a4, "Q8  Singapore vs Malaysia, claim amount", "SGD per month, last 6 complete months")
    fig.savefig(os.path.join(OUT, "answers.png"), dpi=170)
    plt.close(fig)

    print("wrote", OUT)


if __name__ == "__main__":
    main()

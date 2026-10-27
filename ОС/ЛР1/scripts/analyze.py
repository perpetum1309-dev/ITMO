#!/usr/bin/env python3
# analyze.py - mean, sd, 95% CI, needed N and a bar chart for the 4 series.
# Reads results/series_rw.csv and results/series_mmap.csv (+ noise/overhead csv).
# Run from lab/intro-exp: python3 scripts/analyze.py
import csv
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats

WARMUP = 1      # first run of every config is dropped (decided before measuring)
CONF = 0.95     # confidence level
REL_E = 0.05    # wanted CI half-width: 5% of mean

rows = []
for name in ["rw", "mmap"]:
    with open(f"results/series_{name}.csv") as f:
        rows += list(csv.DictReader(f))

out = open("results/summary.txt", "w")


def show(line):
    print(line)
    out.write(line + "\n")


def ci(x):
    n = len(x)
    mean = np.mean(x)
    sd = np.std(x, ddof=1)
    t = stats.t.ppf(1 - (1 - CONF) / 2, n - 1)
    half = t * sd / math.sqrt(n)
    return mean, sd, half, t


show(f"first {WARMUP} run(s) dropped, CI {CONF:.0%}, times in seconds per run")
show(f"{'config':<16}{'N':>4}{'mean':>10}{'sd':>9}{'CI low':>10}{'CI high':>10}"
     f"{'median':>9}{'N need':>8}{'user':>8}{'sys':>8}{'vctx':>9}{'ivctx':>7}{'minflt':>8}")

names, means, halfs, colors = [], [], [], []
series = {}
for prog in ["rw", "mmap"]:
    for mode in ["cache", "nocache"]:
        sel = [r for r in rows if r["prog"] == prog and r["mode"] == mode
               and int(r["run_id"]) > WARMUP]
        wall = [float(r["wall_s"]) for r in sel]
        iters = int(sel[0]["iterations"])
        mean, sd, half, t = ci(wall)
        n_need = math.ceil((t * sd / (REL_E * mean)) ** 2)
        label = f"{prog} {mode} x{iters}"
        show(f"{label:<16}{len(wall):>4}{mean:>10.3f}{sd:>9.3f}{mean - half:>10.3f}"
             f"{mean + half:>10.3f}{np.median(wall):>9.3f}{n_need:>8}"
             f"{np.mean([float(r['user_s']) for r in sel]):>8.3f}"
             f"{np.mean([float(r['sys_s']) for r in sel]):>8.3f}"
             f"{np.mean([int(r['vol_ctx']) for r in sel]):>9.0f}"
             f"{np.mean([int(r['invol_ctx']) for r in sel]):>7.0f}"
             f"{np.mean([int(r['minflt']) for r in sel]):>8.0f}")
        series[(prog, mode)] = (mean, half, wall)
        # per one traversal, so rw and mmap fit on one chart
        names.append(f"{prog}\n{mode}")
        means.append(mean / iters)
        halfs.append(half / iters)
        colors.append("tab:blue" if mode == "cache" else "tab:orange")

show("")
for prog in ["rw", "mmap"]:
    m1, h1, x1 = series[(prog, "cache")]
    m2, h2, x2 = series[(prog, "nocache")]
    overlap = (m1 + h1 >= m2 - h2) and (m2 + h2 >= m1 - h1)
    p = stats.ttest_ind(x1, x2, equal_var=False).pvalue
    show(f"{prog}: nocache/cache = {m2 / m1:.2f}x, CI overlap = {overlap}, Welch p = {p:.2g}")

for name, key in [("noise", "load"), ("overhead", "tool")]:
    try:
        with open(f"results/{name}.csv") as f:
            data = list(csv.DictReader(f))
    except FileNotFoundError:
        continue
    show("")
    show(f"{name}.csv:")
    for g in ["quiet", "loaded", "plain", "strace"]:
        x = [float(r["wall_s"]) for r in data if r[key] == g]
        if len(x) < 2:
            continue
        mean, sd, half, t = ci(x)
        ivctx = np.mean([int(r["invol_ctx"]) for r in data if r[key] == g])
        show(f"  {g:<7} N={len(x)} mean={mean:.3f} sd={sd:.3f} "
             f"CI=[{mean - half:.3f}; {mean + half:.3f}] invol_ctx={ivctx:.0f}")
out.close()

# bar chart of mean time per traversal with CI whiskers
plt.figure(figsize=(7, 4))
plt.bar(names, means, yerr=halfs, capsize=6, color=colors)
plt.yscale("log")
plt.ylabel("time per traversal, s (log scale)")
plt.title("Write, 10M, Rand: mean and 95% CI")
for i, m in enumerate(means):
    plt.text(i, m, f"{m:.3g}", ha="center", va="bottom")
plt.tight_layout()
plt.savefig("results/bar_ci.png", dpi=150)

# histograms of every series
plt.figure(figsize=(12, 3))
for i, key in enumerate(series):
    plt.subplot(1, 4, i + 1)
    plt.hist(series[key][2], bins=10, color=colors[i])
    plt.title(f"{key[0]} {key[1]}", fontsize=9)
    plt.xlabel("wall time, s", fontsize=8)
plt.tight_layout()
plt.savefig("results/hist.png", dpi=150)
print("plots: results/bar_ci.png results/hist.png")

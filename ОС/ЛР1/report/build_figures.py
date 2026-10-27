import csv
import math
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

# %% 0
RESULTS = Path(__file__).resolve().parent.parent / "results"
OUT_DIR = Path(__file__).resolve().parent
WARMUP = 1          # первый запуск каждой серии отбрасывается
CONF = 0.95
DPI = 200
COLOR_CACHE = "#1f77b4"
COLOR_NOCACHE = "#ff7f0e"
IQR_FACTOR = 1.5
SERIES = [
    ("rw", "cache", "read/write\nс кэшем"),
    ("rw", "nocache", "read/write\nбез кэша"),
    ("mmap", "cache", "mmap\nс кэшем"),
    ("mmap", "nocache", "mmap\nбез кэша"),
]

# %% 1
def read_rows(name):
    with open(RESULTS / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def summary(values):
    n = len(values)
    mean = statistics.mean(values)
    sd = statistics.stdev(values)
    t = stats.t.ppf(1 - (1 - CONF) / 2, n - 1)
    half = t * sd / math.sqrt(n)
    return mean, sd, half


def color_of(mode):
    return COLOR_CACHE if mode == "cache" else COLOR_NOCACHE


def short(label):
    return label.replace("\n", " ")


series = {}
for prog, mode, label in SERIES:
    rows = [r for r in read_rows(f"series_{prog}.csv") if r["mode"] == mode]
    times = [float(r["wall_s"]) for r in rows]
    iters = int(rows[0]["iterations"])
    series[(prog, mode)] = {"all": times, "used": times[WARMUP:], "iters": iters, "label": label}

# %% 2 столбики: время одного обхода, лог-шкала, усы - ДИ 95%
fig, ax = plt.subplots(figsize=(7, 4))
for i, (prog, mode, label) in enumerate(SERIES):
    s = series[(prog, mode)]
    mean, sd, half = summary(s["used"])
    per_pass = mean / s["iters"]
    ax.bar(i, per_pass, yerr=half / s["iters"], capsize=6, color=color_of(mode))
    ax.text(i, per_pass * 1.15, f"{per_pass:.3g} с".replace(".", ","), ha="center")
ax.set_xticks(range(len(SERIES)))
ax.set_xticklabels([x[2] for x in SERIES])
ax.set_yscale("log")
ax.set_ylabel("время одного обхода, с (лог. шкала)")
ax.set_ylim(top=600)
fig.tight_layout()
fig.savefig(OUT_DIR / "fig1_means.png", dpi=DPI)
plt.close(fig)

# %% 3 гистограммы распределения времени запуска
fig, axes = plt.subplots(1, 4, figsize=(11, 2.8))
for ax, (prog, mode, label) in zip(axes, SERIES):
    s = series[(prog, mode)]
    mean, sd, half = summary(s["used"])
    ax.hist(s["used"], bins=8, color=color_of(mode))
    ax.axvline(mean, color="black", linestyle="--", linewidth=1)
    ax.set_title(short(label), fontsize=9)
    ax.set_xlabel("время запуска, с", fontsize=8)
axes[0].set_ylabel("число запусков")
fig.tight_layout()
fig.savefig(OUT_DIR / "fig2_hist.png", dpi=DPI)
plt.close(fig)

# %% 4 время по номеру запуска: дрейф и выбросы
fig, axes = plt.subplots(2, 2, figsize=(9, 5.5))
for ax, (prog, mode, label) in zip(axes.flat, SERIES):
    s = series[(prog, mode)]
    mean, sd, half = summary(s["used"])
    runs = list(range(1, len(s["all"]) + 1))
    ax.axhspan(mean - half, mean + half, color=color_of(mode), alpha=0.2)
    ax.axhline(mean, color="black", linewidth=0.8)
    ax.plot(runs[WARMUP:], s["used"], "o", color=color_of(mode), markersize=4)
    ax.plot(runs[:WARMUP], s["all"][:WARMUP], "o", mfc="white", color=color_of(mode), markersize=5)
    ax.set_title(short(label), fontsize=9)
    ax.set_xlabel("номер запуска", fontsize=8)
    ax.set_ylabel("время, с", fontsize=8)
fig.tight_layout()
fig.savefig(OUT_DIR / "fig3_runs.png", dpi=DPI)
plt.close(fig)

# %% 5 шум и интрузивность
noise = read_rows("noise.csv")
overhead = read_rows("overhead.csv")
fig, (ax_noise, ax_tool) = plt.subplots(1, 2, figsize=(8, 3.4))
panels = [
    (ax_noise, noise, "load", [("quiet", "без нагрузки"), ("loaded", "с stress-ng")], False),
    (ax_tool, overhead, "tool", [("plain", "без инструмента"), ("strace", "под strace")], True),
]
for ax, rows, key, groups, log in panels:
    for i, (name, label) in enumerate(groups):
        values = [float(r["wall_s"]) for r in rows if r[key] == name]
        mean, sd, half = summary(values)
        ax.bar(i, mean, yerr=half, capsize=6, color=COLOR_CACHE if i == 0 else COLOR_NOCACHE)
        top = mean + half
        ax.text(i, top * (1.15 if log else 1.03), f"{mean:.3g} с".replace(".", ","), ha="center")
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([g[1] for g in groups])
    ax.set_ylabel("время обхода, с")
    if log:
        ax.set_yscale("log")
        ax.set_ylim(top=600)
    else:
        ax.set_ylim(top=2.6)
fig.tight_layout()
fig.savefig(OUT_DIR / "fig4_noise.png", dpi=DPI)
plt.close(fig)

# %% 6 проверка: числа и выбросы по 1.5*IQR (в отчёт пойдут из этой печати)
for prog, mode, label in SERIES:
    s = series[(prog, mode)]
    x = s["used"]
    q1, _, q3 = statistics.quantiles(x, n=4)
    low, high = q1 - IQR_FACTOR * (q3 - q1), q3 + IQR_FACTOR * (q3 - q1)
    out = [round(v, 3) for v in x if v < low or v > high]
    mean, sd, half = summary(x)
    print(f"{prog} {mode}: n={len(x)} mean={mean:.3f} sd={sd:.3f} half={half:.4f} "
          f"({100 * half / mean:.1f}%) median={statistics.median(x):.3f} "
          f"min={min(x):.3f} max={max(x):.3f} first={s['all'][0]:.3f} iqr_out={out}")

# %% 0
from pathlib import Path
import json

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
from IPython.display import display

SEED = 42
ZERO = 0
ONE = 1
DECIMALS = 3
NORMALITY_SAMPLE = 5000
SCATTER_SAMPLE = 8000
SIGNIFICANCE_LEVEL = 0.05
HYPOTHESIS_COUNT = 3
MIN_GROUP_SIZE = 30
TOP_MANUFACTURERS = 8
TOP_ERRORS = 10
FIGURE_DPI = 140
FIGURE_WIDE = (13, 5)
PAIR_COLUMNS = 2
DOT_SIZE = 8
DOT_ALPHA = 0.25
PLOT_COLOR = "#3978a8"
JSON_INDENT = 2
CSV_ENCODING = "utf-8-sig"
UNKNOWN = "unknown"
VIN_PATTERN = r"[A-HJ-NPR-Z0-9]{17}"
CORRELATION_COLUMNS = ["price", "year", "odometer", "description_length", "lat", "long"]

ROOT = Path(__file__).resolve().parent
INPUT_PATH = ROOT / "data" / "vehicles_clean.csv"
PROJECT_OUTPUT = ROOT / "results"

plt.rcParams["font.family"] = "DejaVu Sans"


# %% 1
def make_groups(frame):
    vin = frame["VIN"].astype("string").str.strip().str.upper()
    known = vin.str.fullmatch(VIN_PATTERN, na=False)
    groups = "ad:" + frame["id"].astype("string")
    groups.loc[known] = "vin:" + vin.loc[known]
    return groups.astype(str)


def main():
    PROJECT_OUTPUT.mkdir(parents=True, exist_ok=True)
    data = pd.read_csv(INPUT_PATH, low_memory=False)
    data = data.copy()
    data["posting_date"] = pd.to_datetime(data["posting_date"], utc=True, errors="coerce")
    assert len(data) > ZERO and data["price"].gt(ZERO).all()
    all_groups = make_groups(data)
    independent_rows = data.loc[~all_groups.duplicated()].copy()
    print("Объявлений:", len(data), "Условно отдельных групп:", len(independent_rows))
    print("Группировка известна только для VIN правильного формата")

    normality_sample = independent_rows.sample(n=min(NORMALITY_SAMPLE, len(independent_rows)), random_state=SEED)
    distributions = {"price": normality_sample["price"],
                     "log1p_price": np.log1p(normality_sample["price"]),
                     "log1p_odometer": np.log1p(normality_sample["odometer"])}
    normality_rows = []
    for name, values in distributions.items():
        values = values.dropna()
        statistic, p_value = stats.shapiro(values)
        normality_rows.append({"feature": name, "n": len(values), "W": float(statistic),
                               "p_value": float(p_value), "skewness": float(values.skew()),
                               "reject_normal": bool(p_value < SIGNIFICANCE_LEVEL)})
    normality_table = pd.DataFrame(normality_rows)
    display(normality_table)
    normality_table.to_csv(PROJECT_OUTPUT / "normality.csv", index=False, encoding=CSV_ENCODING)
    figure, axes = plt.subplots(ONE, PAIR_COLUMNS, figsize=FIGURE_WIDE)
    stats.probplot(normality_sample["price"], dist="norm", plot=axes[ZERO])
    stats.probplot(np.log1p(normality_sample["price"]), dist="norm", plot=axes[ONE])
    for axis, title in zip(axes, ["Q-Q исходной цены", "Q-Q log1p(price)"]):
        axis.set_title(title)
        axis.set_xlabel("Квантили нормального распределения")
        axis.set_ylabel("Квантили наблюдений")
    figure.tight_layout()
    figure.savefig(PROJECT_OUTPUT / "normality_qq.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)

    pearson = data[CORRELATION_COLUMNS].corr(method="pearson")
    spearman = data[CORRELATION_COLUMNS].corr(method="spearman")
    display(pearson.round(DECIMALS))
    display(spearman.round(DECIMALS))
    pearson.to_csv(PROJECT_OUTPUT / "pearson.csv", encoding=CSV_ENCODING)
    spearman.to_csv(PROJECT_OUTPUT / "spearman.csv", encoding=CSV_ENCODING)
    figure, axes = plt.subplots(ONE, PAIR_COLUMNS, figsize=FIGURE_WIDE)
    for axis, matrix, title in zip(axes, [pearson, spearman], ["Пирсон", "Спирмен"]):
        sns.heatmap(matrix, annot=True, fmt=".2f", vmin=-ONE, vmax=ONE, center=ZERO, cmap="vlag", ax=axis)
        axis.set_title(title)
    figure.tight_layout()
    figure.savefig(PROJECT_OUTPUT / "correlations.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)
    display(data.nlargest(TOP_ERRORS, "price")[["id", "price", "year", "manufacturer", "model", "odometer"]])
    scatter = data.sample(n=min(SCATTER_SAMPLE, len(data)), random_state=SEED)
    figure, axes = plt.subplots(ONE, PAIR_COLUMNS, figsize=FIGURE_WIDE)
    axes[ZERO].scatter(scatter["year"], scatter["price"], s=DOT_SIZE, alpha=DOT_ALPHA, color=PLOT_COLOR)
    axes[ZERO].set_xlabel("Модельный год")
    axes[ONE].scatter(np.log1p(scatter["odometer"]), scatter["price"], s=DOT_SIZE, alpha=DOT_ALPHA, color=PLOT_COLOR)
    axes[ONE].set_xlabel("log1p(показание одометра)")
    for axis, title in zip(axes, ["Год и цена", "Пробег и цена"]):
        axis.set_yscale("log")
        axis.set_ylabel("Цена объявления, логарифмическая шкала")
        axis.set_title(title)
    figure.tight_layout()
    figure.savefig(PROJECT_OUTPUT / "scatter.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)

    manufacturer_table = data.groupby("manufacturer", observed=True)["price"].agg(["size", "median", "mean"])
    condition_table = data.groupby("condition", observed=True)["price"].agg(["size", "median", "mean"])
    manufacturer_table = manufacturer_table.sort_values("size", ascending=False)
    display(manufacturer_table.head(TOP_MANUFACTURERS))
    display(condition_table.sort_values("median"))
    manufacturer_table.to_csv(PROJECT_OUTPUT / "manufacturer_prices.csv", encoding=CSV_ENCODING)
    condition_table.to_csv(PROJECT_OUTPUT / "condition_prices.csv", encoding=CSV_ENCODING)
    top_brands = manufacturer_table.drop(index=UNKNOWN, errors="ignore").head(TOP_MANUFACTURERS).index.tolist()
    conditions = condition_table.sort_values("median").index.tolist()
    figure, axes = plt.subplots(ONE, PAIR_COLUMNS, figsize=FIGURE_WIDE)
    for axis, column, categories, title in [
        (axes[ZERO], "manufacturer", top_brands, "Частые производители"),
        (axes[ONE], "condition", conditions, "Состояние автомобиля")]:
        values = [data.loc[data[column].eq(category), "price"].to_numpy() for category in categories]
        positions = np.arange(len(categories)) + ONE
        axis.boxplot(values, positions=positions, showfliers=False)
        axis.set_xticks(positions, categories, rotation=45, ha="right")
        axis.set_yscale("log")
        axis.set_ylabel("Цена объявления, логарифмическая шкала")
        axis.set_title(title)
    figure.tight_layout()
    figure.savefig(PROJECT_OUTPUT / "boxplots.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)

    hypotheses = []
    for feature, hypothesis in [("year", "Связь цены и модельного года"), ("odometer", "Связь цены и пробега")]:
        paired = independent_rows[[feature, "price"]].dropna()
        rho, p_value = stats.spearmanr(paired[feature], paired["price"])
        hypotheses.append({"hypothesis": hypothesis, "test": "Spearman", "n": len(paired),
                           "statistic": float(rho), "p_value": float(p_value)})
    known_conditions = independent_rows.loc[independent_rows["condition"].ne(UNKNOWN)]
    condition_groups = [group["price"].to_numpy() for _, group in known_conditions.groupby("condition", observed=True)
                        if len(group) >= MIN_GROUP_SIZE]
    statistic, p_value = stats.kruskal(*condition_groups)
    hypotheses.append({"hypothesis": "Различия цен по состоянию", "test": "Kruskal", "n": sum(map(len, condition_groups)),
                       "statistic": float(statistic), "p_value": float(p_value)})
    hypothesis_table = pd.DataFrame(hypotheses)
    hypothesis_table["p_adjusted"] = np.minimum(hypothesis_table["p_value"] * HYPOTHESIS_COUNT, ONE)
    hypothesis_table["reject_null"] = hypothesis_table["p_adjusted"].lt(SIGNIFICANCE_LEVEL)
    display(hypothesis_table)
    hypothesis_table.to_csv(PROJECT_OUTPUT / "hypotheses.csv", index=False, encoding=CSV_ENCODING)

    dated = data.dropna(subset=["posting_date"]).copy()
    daily = dated.groupby(dated["posting_date"].dt.floor("D"))["price"].agg(["size", "median"])
    display(daily)
    daily.to_csv(PROJECT_OUTPUT / "daily.csv", encoding=CSV_ENCODING)
    figure, axes = plt.subplots(ONE, PAIR_COLUMNS, figsize=FIGURE_WIDE)
    axes[ZERO].plot(daily.index, daily["size"], color=PLOT_COLOR)
    axes[ZERO].set_title("Количество объявлений по датам")
    axes[ZERO].set_ylabel("Объявления")
    axes[ONE].plot(daily.index, daily["median"], color=PLOT_COLOR)
    axes[ONE].set_title("Медианная цена по датам")
    axes[ONE].set_ylabel("Цена объявления")
    for axis in axes:
        axis.set_xlabel("Дата публикации UTC")
        axis.tick_params(axis="x", rotation=45)
    figure.tight_layout()
    figure.savefig(PROJECT_OUTPUT / "daily.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)


    summary = {"rows": len(data), "independent_groups_for_tests": len(independent_rows),
               "normality": normality_table.to_dict(orient="records"),
               "hypotheses": hypothesis_table.to_dict(orient="records")}
    (PROJECT_OUTPUT / "summary_lr2.json").write_text(json.dumps(summary, ensure_ascii=False, indent=JSON_INDENT), encoding="utf-8")


if __name__ == "__main__":
    main()

# %% 0
from pathlib import Path
from urllib.request import urlretrieve
import hashlib
import json
import math

import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display

ROOT = Path(__file__).resolve().parent
INPUT_PATH = ROOT / "data" / "used_cars_v10.zip"
OUTPUT_DIR = ROOT / "results"
DOWNLOAD_URL = "https://www.kaggle.com/api/v1/datasets/download/austinreese/craigslist-carstrucks-data?datasetVersionNumber=10"
ARCHIVE_SHA256 = "eb2ad6c7dedd3c73ffed4bf47929ab66e55d7da186ed240230caa1fad85d2e8f"
HASH_BLOCK_BYTES = 1024 * 1024
CSV_ENCODING = "utf-8-sig"
ZERO = 0
ONE = 1
MIN_MODEL_YEAR = 1900
FUTURE_MODEL_YEARS = 1
LATITUDE_LIMIT = 90
LONGITUDE_LIMIT = 180
Q1_LEVEL = 0.25
Q3_LEVEL = 0.75
IQR_FACTOR = 1.5
ROUND_DIGITS = 2
PERCENT = 100
FIRST_ROWS = 5
MAX_COLUMN_WIDTH = 60
UNKNOWN = "unknown"
FIGURE_SIZE = (12, 8)
PLOT_ROWS = 2
PLOT_COLUMNS = 2
HISTOGRAM_BINS = 30
PLOT_DPI = 140
GRID_ALPHA = 0.25
PLOT_COLOR = "#3978a8"
JSON_INDENT = 2
NUMERIC_COLUMNS = ["price", "year", "odometer", "lat", "long"]
CATEGORY_COLUMNS = ["region", "manufacturer", "model", "condition", "cylinders", "fuel", "title_status", "transmission", "drive", "size", "type", "paint_color", "state"]
LINK_COLUMNS = ["url", "region_url", "image_url"]
RAW_COLUMNS = ["id", "url", "region", "region_url", "price", "year", "manufacturer", "model", "condition", "cylinders", "fuel", "odometer", "title_status", "transmission", "VIN", "drive", "size", "type", "paint_color", "image_url", "description", "county", "state", "lat", "long", "posting_date"]
OUTLIER_COLUMNS = ["price", "year", "odometer"]

pd.set_option("display.max_colwidth", MAX_COLUMN_WIDTH)

def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(HASH_BLOCK_BYTES), b""):
            digest.update(block)
    return digest.hexdigest()

def load_data():
    INPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not INPUT_PATH.exists():
        print("Загрузка Used Cars v10…")
        urlretrieve(DOWNLOAD_URL, INPUT_PATH)
    if file_hash(INPUT_PATH) != ARCHIVE_SHA256:
        raise ValueError("Архив отличается от проверенной версии 10. Проверьте файл.")
    return pd.read_csv(INPUT_PATH, low_memory=False)

# %% 1
def prepare_data(raw):
    if raw.empty or not set(RAW_COLUMNS).issubset(raw.columns):
        raise ValueError("Пустая таблица или отсутствуют обязательные поля")
    data = raw.copy()
    data["source_row_id"] = range(len(data))
    exact_duplicates = data.duplicated(subset=RAW_COLUMNS)
    audit = {"raw_rows": len(raw), "raw_columns": len(raw.columns),
             "exact_duplicates": int(exact_duplicates.sum()),
             "repeated_ad_ids": int(raw["id"].duplicated().sum())}
    data = data.loc[~exact_duplicates].copy()
    for column in CATEGORY_COLUMNS + ["VIN", "description"]:
        data[column] = data[column].astype("string").str.strip().replace("", pd.NA)
    for column in CATEGORY_COLUMNS:
        data[column] = data[column].str.lower()
    audit["numeric_conversion_failures"] = {}
    for column in NUMERIC_COLUMNS:
        original = data[column]
        converted = pd.to_numeric(original, errors="coerce")
        audit["numeric_conversion_failures"][column] = int((original.notna() & converted.isna()).sum())
        data[column] = converted
    original_dates = data["posting_date"]
    data["posting_date"] = pd.to_datetime(original_dates, utc=True, errors="coerce")
    audit["invalid_dates"] = int((original_dates.notna() & data["posting_date"].isna()).sum())
    audit["date_min"] = str(data["posting_date"].min())
    audit["date_max"] = str(data["posting_date"].max())
    if data["posting_date"].notna().any():
        reference_year = int(data["posting_date"].dt.year.max())
    else:
        reference_year = pd.Timestamp.now(tz="UTC").year
    invalid_year = (data["year"].lt(MIN_MODEL_YEAR)
                    | data["year"].gt(reference_year + FUTURE_MODEL_YEARS)
                    | data["year"].mod(ONE).ne(ZERO)) & data["year"].notna()
    audit["invalid_year"] = int(invalid_year.sum())
    data.loc[invalid_year, "year"] = float("nan")
    negative_odometer = data["odometer"].lt(ZERO)
    audit["negative_odometer"] = int(negative_odometer.sum())
    data.loc[negative_odometer, "odometer"] = float("nan")
    for column, limit in [("lat", LATITUDE_LIMIT), ("long", LONGITUDE_LIMIT)]:
        invalid = data[column].notna() & ~data[column].between(-limit, limit)
        audit["invalid_" + column] = int(invalid.sum())
        data.loc[invalid, column] = float("nan")
    print("Точные повторы:", audit["exact_duplicates"])
    print("Повторные ID объявлений:", audit["repeated_ad_ids"])
    print("Период UTC:", audit["date_min"], "-", audit["date_max"])

    outside_scope = data["price"].isna() | data["price"].le(ZERO)
    excluded = data.loc[outside_scope, ["source_row_id", "id", "price", "year", "manufacturer", "model"]].copy()
    excluded["reason"] = "Цена отсутствует или не положительная"
    audit["excluded_price"] = len(excluded)
    data = data.loc[~outside_scope].copy()
    if data.empty:
        raise ValueError("После отбора положительных цен данных не осталось")
    print("Вынесено из анализа:", len(excluded))
    print("Осталось:", len(data))

    data["category_missing_count"] = data[CATEGORY_COLUMNS].isna().sum(axis="columns")
    for column in CATEGORY_COLUMNS:
        data[column] = data[column].fillna(UNKNOWN).astype("category")
    data["has_description"] = data["description"].notna()
    data["description_length"] = data["description"].str.len().fillna(ZERO).astype("int64")
    data["model_age_years"] = data["posting_date"].dt.year - data["year"]
    data["posting_month"] = data["posting_date"].dt.month
    data["vin_repeated"] = data["VIN"].notna() & data["VIN"].duplicated(keep=False)
    audit["rows_with_repeated_vin"] = int(data["vin_repeated"].sum())
    audit["unknown_categories"] = {column: int(data[column].eq(UNKNOWN).sum()) for column in CATEGORY_COLUMNS}
    audit["missing_numeric"] = {column: int(data[column].isna().sum()) for column in NUMERIC_COLUMNS}
    display(data[NUMERIC_COLUMNS].isna().sum().rename("Оставленные пропуски"))

    outlier_rows = []
    for column in OUTLIER_COLUMNS:
        values = data[column].dropna()
        q1 = values.quantile(Q1_LEVEL)
        q3 = values.quantile(Q3_LEVEL)
        iqr = q3 - q1
        lower = q1 - IQR_FACTOR * iqr
        upper = q3 + IQR_FACTOR * iqr
        mask = data[column].notna() & (data[column].lt(lower) | data[column].gt(upper))
        data[column + "_iqr_flag"] = mask
        outlier_rows.append({"column": column, "q1": q1, "q3": q3, "lower": lower,
                             "upper": upper, "flagged": int(mask.sum())})
    outlier_table = pd.DataFrame(outlier_rows)
    display(outlier_table)
    display(data.nlargest(FIRST_ROWS, "price")[["id", "price", "year", "manufacturer", "model", "odometer"]])

    drop_columns = LINK_COLUMNS + ["description"]
    if data["county"].isna().all():
        drop_columns.append("county")
    data = data.drop(columns=drop_columns).reset_index(drop=True)
    audit["dropped_columns"] = drop_columns
    audit["clean_rows"] = len(data)
    audit["clean_columns"] = len(data.columns)
    audit["missing_after"] = {column: int(data[column].isna().sum()) for column in data.columns}
    audit["iqr"] = outlier_rows
    print("Итог:", data.shape)
    display(data.head(FIRST_ROWS))

    return data, excluded, audit, outlier_table

# %% 2
def main():
    raw = load_data()
    assert list(raw.columns) == RAW_COLUMNS, "Изменился состав полей"
    print("Исходный размер:", raw.shape)
    display(raw.head(FIRST_ROWS))
    raw.info()

    overview = pd.DataFrame({
        "Тип": raw.dtypes.astype(str), "Заполнено": raw.notna().sum(),
        "Пропуски": raw.isna().sum(),
        "Пропуски, %": (raw.isna().mean() * PERCENT).round(ROUND_DIGITS),
    })
    display(overview)
    display(raw[NUMERIC_COLUMNS].describe().T.round(ROUND_DIGITS))
    display(raw[CATEGORY_COLUMNS].describe().T)

    figure, axes = plt.subplots(PLOT_ROWS, PLOT_COLUMNS, figsize=FIGURE_SIZE)
    positive_prices = raw.loc[raw["price"].gt(ZERO), "price"]
    valid_odometer = raw.loc[raw["odometer"].ge(ZERO), "odometer"]
    plots = [
        (positive_prices.map(math.log10), "Положительные цены", "log10(цена объявления)"),
        (raw["year"].dropna(), "Модельный год", "Год"),
        (valid_odometer.add(ONE).map(math.log10), "Пробег", "log10(показание одометра + 1)"),
        (raw["description"].dropna().str.len(), "Длина описания", "Количество символов"),
    ]
    for axis, (values, title, label) in zip(axes.flat, plots):
        axis.hist(values, bins=HISTOGRAM_BINS, color=PLOT_COLOR, edgecolor="white")
        axis.set_title(title)
        axis.set_xlabel(label)
        axis.set_ylabel("Количество объявлений")
        axis.grid(axis="y", alpha=GRID_ALPHA)
    figure.tight_layout()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUTPUT_DIR / "distributions.png", dpi=PLOT_DPI)
    plt.show()
    plt.close(figure)

    data, excluded, audit, outlier_table = prepare_data(raw)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    assert len(raw) == len(data) + len(excluded) + audit["exact_duplicates"], "Нарушен баланс строк"
    assert data["source_row_id"].is_unique, "Повторяется номер исходной строки"
    assert data["price"].gt(ZERO).all(), "В рабочую таблицу попала неположительная цена"
    assert not data[CATEGORY_COLUMNS].isna().any().any(), "Остались пустые категории"
    assert file_hash(INPUT_PATH) == ARCHIVE_SHA256, "Исходник изменился"

    data.to_csv(OUTPUT_DIR / "vehicles_clean.csv", index=False, encoding=CSV_ENCODING)
    excluded.to_csv(OUTPUT_DIR / "excluded_prices.csv", index=False, encoding=CSV_ENCODING)
    overview.to_csv(OUTPUT_DIR / "columns_before.csv", encoding=CSV_ENCODING)
    raw[NUMERIC_COLUMNS].describe().T.to_csv(OUTPUT_DIR / "statistics_before.csv", encoding=CSV_ENCODING)
    data[NUMERIC_COLUMNS + ["model_age_years", "description_length"]].describe().T.to_csv(OUTPUT_DIR / "statistics_after.csv", encoding=CSV_ENCODING)
    outlier_table.to_csv(OUTPUT_DIR / "iqr_candidates.csv", index=False, encoding=CSV_ENCODING)
    (OUTPUT_DIR / "summary.json").write_text(json.dumps(audit, ensure_ascii=False, indent=JSON_INDENT), encoding="utf-8")
    print("Проверки пройдены. Файлы:", OUTPUT_DIR)
    display(data[NUMERIC_COLUMNS].describe().T.round(ROUND_DIGITS))


if __name__ == "__main__":
    main()

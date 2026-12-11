# 0
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.datasets import load_diabetes, load_wine
from sklearn.model_selection import train_test_split

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
PLOTS_DIR = BASE_DIR / "plots"
SEED = 421
TRAIN_SHARE = 0.6
VAL_SHARE = 0.2
K_VALUES = (3, 5, 10, 15)
DEFAULT_K = 5
GRID_ALPHA = 0.3
LABEL_ROTATION = 60
DISTANCES = ("euclidean", "manhattan", "chebyshev")
DISTANCE_NAMES = {"euclidean": "Евклидово", "manhattan": "Манхэттенское", "chebyshev": "Чебышёва"}
TASKS = ("classification", "regression")
MIN_STD = 1e-12
ZERO = 0
ONE = 1
TWO = 2
FIGURE_SIZE = (10, 6)
WIDE_FIGURE_SIZE = (14, 6)
DPI = 150
CSV_ENCODING = "utf-8-sig"
JSON_INDENT = 2
TRAIN_COLOR = "tab:blue"
PREDICTION_COLOR = "tab:orange"


# 1
class KNN:
    def __init__(self, k=DEFAULT_K, task="classification", distance="euclidean"):
        if isinstance(k, bool) or not isinstance(k, (int, np.integer)) or k < ONE:
            raise ValueError("k должен быть положительным целым числом")
        if task not in TASKS or distance not in DISTANCES:
            raise ValueError("Неизвестная задача или метрика расстояния")
        self.k = k
        self.task = task
        self.distance = distance
        self.x_train = None
        self.y_train = None

    def fit(self, x, y):
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        if x.ndim != TWO or y.ndim != ONE or len(x) != len(y):
            raise ValueError("Нужны матрица X и вектор y одинаковой длины")
        if x.shape[ONE] == ZERO or len(x) < self.k:
            raise ValueError("Нет признаков или k больше числа объектов")
        if not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("Данные содержат NaN или бесконечность")
        self.x_train = x.copy()
        self.y_train = y.copy()
        return self

    def predict(self, x):
        if self.x_train is None:
            raise ValueError("Сначала вызовите fit")
        x = np.asarray(x, dtype=float)
        if x.ndim != TWO or x.shape[ONE] != self.x_train.shape[ONE]:
            raise ValueError("Неверная форма признаков")
        if not np.isfinite(x).all():
            raise ValueError("Данные содержат NaN или бесконечность")
        predictions = []
        for row in x:
            difference = np.abs(self.x_train - row)
            if self.distance == "euclidean":
                distances = np.sqrt(np.sum(difference ** TWO, axis=ONE))
            elif self.distance == "manhattan":
                distances = np.sum(difference, axis=ONE)
            else:
                distances = np.max(difference, axis=ONE)
            # Стабильная сортировка сохраняет порядок train при равных расстояниях.
            nearest = np.argsort(distances, kind="stable")[:self.k]
            targets = self.y_train[nearest]
            if self.task == "regression":
                predictions.append(float(np.mean(targets)))
                continue
            labels, counts = np.unique(targets, return_counts=True)
            candidates = labels[counts == counts.max()]
            best_label = candidates[ZERO]
            best_sum = np.inf
            for label in candidates:
                distance_sum = distances[nearest][targets == label].sum()
                # Метки отсортированы: при равной сумме остаётся меньшая.
                if distance_sum < best_sum:
                    best_label = label
                    best_sum = distance_sum
            predictions.append(best_label)
        return np.asarray(predictions, dtype=float)


# 2
def check_targets(actual, predicted):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if actual.ndim != ONE or actual.shape != predicted.shape or actual.size == ZERO:
        raise ValueError("Нужны непустые векторы одинаковой длины")
    if not np.isfinite(actual).all() or not np.isfinite(predicted).all():
        raise ValueError("Целевые значения должны быть конечными")
    return actual, predicted


def classification_metrics(actual, predicted):
    actual, predicted = check_targets(actual, predicted)
    labels = np.union1d(actual, predicted)
    precision_values, recall_values, f1_values = [], [], []
    matrix = np.zeros((len(labels), len(labels)), dtype=int)
    for row, label in enumerate(labels):
        true_positive = np.sum((actual == label) & (predicted == label))
        predicted_count = np.sum(predicted == label)
        actual_count = np.sum(actual == label)
        precision = true_positive / predicted_count if predicted_count else ZERO
        recall = true_positive / actual_count if actual_count else ZERO
        f1 = TWO * precision * recall / (precision + recall) if precision + recall else ZERO
        precision_values.append(precision)
        recall_values.append(recall)
        f1_values.append(f1)
        for column, predicted_label in enumerate(labels):
            matrix[row, column] = np.sum((actual == label) & (predicted == predicted_label))
    metrics = {"accuracy": float(np.mean(actual == predicted)),
               "precision_macro": float(np.mean(precision_values)),
               "recall_macro": float(np.mean(recall_values)),
               "f1_macro": float(np.mean(f1_values))}
    return metrics, matrix, labels


def regression_metrics(actual, predicted):
    actual, predicted = check_targets(actual, predicted)
    errors = actual - predicted
    squared_error = np.sum(errors ** TWO)
    total_variance = np.sum((actual - actual.mean()) ** TWO)
    # Для постоянной цели: 1 при точном ответе, иначе 0; для одного объекта R² не определён.
    if len(actual) < TWO:
        r2 = np.nan
    elif total_variance == ZERO:
        r2 = ONE if squared_error == ZERO else ZERO
    else:
        r2 = ONE - squared_error / total_variance
    return {"mae": float(np.mean(np.abs(errors))),
            "mse": float(np.mean(errors ** TWO)), "r2": float(r2)}


def fit_standardizer(x_train):
    mean = x_train.mean(axis=ZERO)
    std = x_train.std(axis=ZERO)
    std[std < MIN_STD] = ONE
    return mean, std


def split_indices(y, task):
    indices = np.arange(len(y))
    stratify = y if task == "classification" else None
    train, remaining = train_test_split(indices, train_size=TRAIN_SHARE,
                                        random_state=SEED, stratify=stratify)
    stratify = y[remaining] if task == "classification" else None
    val, test = train_test_split(remaining, train_size=VAL_SHARE / (ONE - TRAIN_SHARE),
                               random_state=SEED, stratify=stratify)
    return train, val, test


# 3
def save_plot(name):
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / f"{name}.png", dpi=DPI)
    plt.close()


def save_statistics(frame, target, dataset_name, task):
    full_frame = frame.copy()
    full_frame["target"] = target
    full_frame.to_csv(DATA_DIR / f"{dataset_name}.csv", index=False, encoding=CSV_ENCODING)
    full_frame.describe().T.to_csv(RESULTS_DIR / f"{dataset_name}_statistics.csv", encoding=CSV_ENCODING)
    quality = {"rows": len(frame), "features": len(frame.columns),
               "missing": int(full_frame.isna().sum().sum()),
               "duplicate_rows": int(full_frame.duplicated().sum())}
    plt.figure(figsize=WIDE_FIGURE_SIZE)
    plt.bar(frame.columns, frame.std().to_numpy(), label="Стандартное отклонение")
    plt.yscale("log")
    plt.xticks(rotation=LABEL_ROTATION, ha="right")
    plt.ylabel("Стандартное отклонение (log)")
    plt.xlabel("Признак")
    plt.title(f"{dataset_name}: различия масштаба исходных признаков")
    plt.legend()
    save_plot(f"{dataset_name}_feature_scales")
    plt.figure(figsize=FIGURE_SIZE)
    if task == "classification":
        labels, counts = np.unique(target, return_counts=True)
        plt.bar(labels.astype(str), counts, label="Число объектов")
        plt.xlabel("Класс")
    else:
        plt.hist(target, bins="auto", edgecolor="black", label="Число объектов")
        plt.xlabel("Целевое значение")
    plt.ylabel("Число объектов")
    plt.title(f"{dataset_name}: распределение целевой переменной")
    plt.legend()
    save_plot(f"{dataset_name}_target")
    return quality


def plot_validation(table, task, dataset_name):
    metric = "f1_macro" if task == "classification" else "mse"
    plt.figure(figsize=FIGURE_SIZE)
    for distance in DISTANCES:
        rows = table[table["distance"] == distance]
        plt.plot(rows["k"], rows[metric], marker="o", label=DISTANCE_NAMES[distance])
    plt.xticks(K_VALUES)
    plt.xlabel("Количество соседей k")
    plt.ylabel("Macro F1 на val" if task == "classification" else "MSE на val")
    plt.title(f"{dataset_name}: подбор k и расстояния на валидационной выборке")
    plt.legend()
    plt.grid(alpha=GRID_ALPHA)
    save_plot(f"{dataset_name}_validation")


# 4
def run_experiment(dataset, name, task):
    x = np.asarray(dataset.data, dtype=float)
    y = np.asarray(dataset.target, dtype=float)
    frame = pd.DataFrame(x, columns=dataset.feature_names)
    quality = save_statistics(frame, y, name, task)
    train, val, test = split_indices(y, task)
    mean, std = fit_standardizer(x[train])
    x_train = (x[train] - mean) / std
    x_val = (x[val] - mean) / std
    x_test = (x[test] - mean) / std
    np.savez(DATA_DIR / f"{name}_split.npz", train=train, val=val, test=test,
             mean=mean, std=std)
    membership = np.full(len(y), "", dtype=object)
    for label, indices in (("train", train), ("val", val), ("test", test)):
        membership[indices] = label
    pd.DataFrame({"row_id": np.arange(len(y)), "split": membership}).to_csv(
        DATA_DIR / f"{name}_split.csv", index=False, encoding=CSV_ENCODING)
    rows = []
    for distance in DISTANCES:
        for k in K_VALUES:
            model = KNN(k=k, task=task, distance=distance).fit(x_train, y[train])
            prediction = model.predict(x_val)
            if task == "classification":
                metrics, _, _ = classification_metrics(y[val], prediction)
            else:
                metrics = regression_metrics(y[val], prediction)
            rows.append({"k": k, "distance": distance, **metrics})
    table = pd.DataFrame(rows)
    table.to_csv(RESULTS_DIR / f"{name}_validation.csv", index=False, encoding=CSV_ENCODING)
    # При равной метрике берём первую строку: порядок расстояний и k фиксирован.
    best_index = table["f1_macro"].idxmax() if task == "classification" else table["mse"].idxmin()
    best = table.loc[best_index]
    model = KNN(k=int(best["k"]), task=task, distance=best["distance"]).fit(x_train, y[train])
    prediction = model.predict(x_test)
    if task == "classification":
        metrics, matrix, labels = classification_metrics(y[test], prediction)
        pd.DataFrame(matrix, index=labels.astype(int), columns=labels.astype(int)).to_csv(
            RESULTS_DIR / f"{name}_confusion_matrix.csv", encoding=CSV_ENCODING)
        plt.figure(figsize=FIGURE_SIZE)
        plt.imshow(matrix, cmap="Blues")
        plt.colorbar(label="Число объектов")
        plt.xticks(np.arange(len(labels)), labels.astype(int))
        plt.yticks(np.arange(len(labels)), labels.astype(int))
        for row in range(len(labels)):
            for column in range(len(labels)):
                plt.text(column, row, str(matrix[row, column]), ha="center", va="center")
        plt.xlabel("Предсказанный класс")
        plt.ylabel("Истинный класс")
        plt.title("Wine: матрица ошибок на test")
        save_plot("wine_confusion_matrix")
    else:
        metrics = regression_metrics(y[test], prediction)
        order = np.argsort(y[test], kind="stable")
        plt.figure(figsize=FIGURE_SIZE)
        plt.plot(y[test][order], label="Фактическое", color=TRAIN_COLOR)
        plt.plot(prediction[order], label="Предсказанное", color=PREDICTION_COLOR)
        plt.xlabel("Объект test (по возрастанию фактической цели)")
        plt.ylabel("Целевое значение")
        plt.title("Diabetes: фактические и предсказанные значения на test")
        plt.legend()
        save_plot("diabetes_predictions")
    pd.DataFrame({"row_id": test, "actual": y[test], "predicted": prediction}).to_csv(
        RESULTS_DIR / f"{name}_test_predictions.csv", index=False, encoding=CSV_ENCODING)
    plot_validation(table, task, name)
    result = {"dataset": name, "task": task, "data_quality": quality,
              "split_sizes": {"train": len(train), "val": len(val), "test": len(test)},
              "best_k": int(best["k"]), "best_distance": best["distance"],
              "selection_metric": "f1_macro" if task == "classification" else "mse",
              "validation_metrics": {key: float(best[key]) for key in metrics},
              "test_metrics": metrics}
    print(f"\n{name}: train={len(train)}, val={len(val)}, test={len(test)}")
    print(table.to_string(index=False))
    print(f"Выбрано: k={result['best_k']}, расстояние={result['best_distance']}")
    print("Test:", metrics)
    return result


# 5
def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for directory in (DATA_DIR, RESULTS_DIR, PLOTS_DIR):
        directory.mkdir(exist_ok=True)
    results = [run_experiment(load_wine(), "wine", "classification"),
               run_experiment(load_diabetes(scaled=False), "diabetes", "regression")]
    summary = {"seed": SEED, "k_values": list(K_VALUES), "distances": list(DISTANCES),
               "experiments": results}
    (RESULTS_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=JSON_INDENT, allow_nan=False), encoding="utf-8")
    lines = ["# Результаты ЛР4", "", f"Seed: {SEED}. Подбор только по val; финальная оценка по test.", ""]
    for result in results:
        lines.extend([f"## {result['dataset']}", "", f"Разбиение: {result['split_sizes']}",
                      f"Лучший k: {result['best_k']}; расстояние: {result['best_distance']}",
                      f"Val: {result['validation_metrics']}", f"Test: {result['test_metrics']}", ""])
    (RESULTS_DIR / "results.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()

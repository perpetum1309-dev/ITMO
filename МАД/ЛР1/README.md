# ЛР1. Подготовка данных

Набор Used Cars v10: аудит пропусков и повторов, подготовка признаков, проверка аномальных значений.

[Код](main.py) · [Сводка](results/summary.json) · [Общее описание проекта и источник данных](../README.md)

![Распределения](results/distributions.png)

Из папки этой работы:

```bash
python -m pip install -r requirements.txt
python main.py
```

Скрипт загружает исходный архив в `data/`, проверяет SHA-256 и создаёт `results/vehicles_clean.csv`. Если Kaggle требует авторизацию, способ ручной загрузки указан в общем описании.

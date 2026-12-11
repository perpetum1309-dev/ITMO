# %% 0
from pathlib import Path
import shutil
import json

from ЛР1 import main as lr1
from ЛР2 import main as lr2
from ЛР3 import main as lr3

ROOT = Path(__file__).resolve().parent


# %% 1
def copy_prepared_data():
    source = lr1.OUTPUT_DIR / "vehicles_clean.csv"
    for destination in [lr2.INPUT_PATH, lr3.INPUT_PATH]:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def run_lr2_lr3():
    copy_prepared_data()
    print("ЛР2 - исследование данных", flush=True)
    lr2.main()
    print("ЛР3 - модели и оценка ошибок", flush=True)
    lr3.main()


def main():
    print("ЛР1 - обзор и предобработка", flush=True)
    lr1.main()
    run_lr2_lr3()


if __name__ == "__main__":
    main()

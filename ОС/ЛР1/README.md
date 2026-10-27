# ОС, ЛР1 «Экспериментальное введение» (intro-exp)

Вариант: Write, Cache/NoCache, 10M, Rand. Автор: Карасев Александр Дмитриевич, P3312.

Сравнивается время обхода графа (файл 10 МиБ) через `read()`/`lseek()`/`write()` и через `mmap()`, с файловым кэшем и без него (`--no-cache`).

## Что где
| Папка | Содержимое |
|---|---|
| `scripts/` | `prepare.sh` (сборка, граф, паспорт системы), `explore.sh` (разведка, шум, интрузивность), `collect.sh rw\|mmap` (финальные серии), `analyze.py` (статистика и графики) |
| `results/` | сырые данные `series_rw.csv`, `series_mmap.csv`, `noise.csv`, `overhead.csv`; `passport.txt`, `explore.txt`, `summary.txt`, `graphgen.log`, графики |
| `report/` | исходник отчёта (`report.typ`, Typst), графики, `build_figures.py` |

Исходники обходчиков (`graph_traverse.c`, `graph_traverse_mmap.c`, `graph_io.h`) и генератор графа (`lab/util/graphgen.py`) взяты из репозитория курса без изменений и здесь не дублируются.

## Как воспроизвести
Из каталога `lab/intro-exp` репозитория курса (Linux или WSL2), скопировав сюда `scripts/`:
```bash
./scripts/prepare.sh
./scripts/explore.sh
./scripts/collect.sh rw
./scripts/collect.sh mmap
python3 scripts/analyze.py
```
Полный прогон занимает больше часа: серия `read`/`write` без кэша — 20 запусков по 2,5 минуты.

## Результаты (N = 19 после отбрасывания прогрева)
| Серия | Среднее, с | ДИ 95%, с |
|---|---|---|
| read/write, Cache | 0,533 | 0,526 – 0,540 |
| read/write, NoCache | 152,0 | 150,3 – 153,7 |
| mmap ×20, Cache | 0,399 | 0,390 – 0,408 |
| mmap ×20, NoCache | 0,607 | 0,550 – 0,664 |

Сборка отчёта: `typst compile report/report.typ`; графики: `py -3 report/build_figures.py`.

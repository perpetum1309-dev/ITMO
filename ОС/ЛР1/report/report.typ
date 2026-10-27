// Заполнить перед отправкой (две строки ниже). Значения в << >> подсвечиваются жёлтым.
#let teacher = "<<ФИО преподавателя практики полностью>>"
#let repo-url = "https://github.com/perpetum1309-dev/ITMO/tree/main/ОС/ЛР1"

#let student = "Карасев Александр Дмитриевич"
#let group = "P3312"
#let year = "2026"

#let fill(value) = if value.starts-with("<<") { highlight(fill: yellow)[#value] } else { value }

#set page(
  paper: "a4",
  margin: (left: 30mm, right: 15mm, top: 20mm, bottom: 20mm),
)
#set text(font: ("Times New Roman", "Tinos", "Liberation Serif", "Libertinus Serif"), size: 14pt, lang: "ru")
#set par(justify: true, leading: 0.85em, spacing: 0.85em, first-line-indent: (amount: 1.25cm, all: true))
#set heading(numbering: "1.1")
#show heading: set text(size: 14pt, weight: "bold")
#show heading: set block(above: 1.2em, below: 0.8em)
#show figure.where(kind: table): set figure.caption(position: top)
#show figure.caption: set text(size: 12pt)
#show table: set text(size: 11pt)
#show table: set par(justify: false, first-line-indent: 0pt)
#show figure.where(kind: image): set figure(supplement: [Рисунок])
#show raw: set text(font: ("Consolas", "DejaVu Sans Mono", "Liberation Mono"), size: 12pt)
#set table(stroke: 0.5pt, inset: 5pt)
#show raw.where(block: true): set text(size: 9pt)
#show raw.where(block: true): set par(justify: false, leading: 0.5em)

// Титульный лист
#set align(center)
#text(size: 14pt)[
  Федеральное государственное автономное образовательное учреждение высшего образования \
  «Национальный исследовательский университет ИТМО» \
  Факультет программной инженерии и компьютерной техники
]
#v(5cm)
#text(size: 14pt)[
  Дисциплина «Операционные системы» \
  *Лабораторная работа № 1* \
  *«Экспериментальное введение в курс (Introductory Experiment)»* \
  Вариант: Write, Cache/NoCache, 10M, Rand
]
#v(1fr)
#set align(left)
#block(inset: (left: 7cm))[
  Выполнил: #student \
  Группа: #group \
  Преподаватель практики: #fill(teacher)
]
#v(3cm)
#set align(center)
Санкт-Петербург, #year
#pagebreak()
#set align(left)
#set page(numbering: "1")
#counter(page).update(2)

= Цель работы

Сравнить время обхода графа в файле при доступе через `read()`/`lseek()`/`write()` и через `mmap()` в режимах с файловым кэшем ОС и без него, и отработать постановку эксперимента: паспорт системы, подготовка окружения, гипотезы, выбор числа измерений, статистическая обработка (доверительный интервал).

= Ход работы

Репозиторий с кодом, скриптами и сырыми данными: #fill(repo-url)

== Паспорт системы

#figure(
  table(
    columns: (4.2cm, 1fr),
    align: (left, left),
    [*Параметр*], [*Значение*],
    [ОС], [Ubuntu в WSL2, ядро 6.18.40.1-microsoft-standard-WSL2, x86_64],
    [Процессор], [Intel Core i9-13900H: 20 логических CPU (10 ядер × 2 потока), L2 12,5 МиБ, L3 24 МиБ],
    [Память], [15 ГиБ ОЗУ, swap 4 ГиБ],
    [NUMA], [`NUMA node(s) = 1` — система типа UMA],
    [Диск], [Гостевой: виртуальный диск, ext4, 1 ТБ. Физический (по `Get-PhysicalDisk` на хосте): NVMe SSD WD PC SN560, 1 ТБ],
    [Виртуализация], [Hypervisor: Microsoft (WSL2), full],
    [CPU governor], [недоступен в WSL (`scaling_governor` отсутствует)],
    [`vm.dirty_*`], [`dirty_ratio` = 20, `dirty_background_ratio` = 10, `dirty_expire_centisecs` = 3000],
    [Компилятор], [gcc 15.2.0, сборка без флагов оптимизации (как в задании)],
  ),
  caption: [Паспорт системы (`results/passport.txt`, снят 12.10.2026)],
)

В WSL2 `lsblk` показывает для виртуальных дисков `ROTA=1`: это артефакт виртуализации, а не признак HDD. Тип физического накопителя определён на хосте, граф лежит в домашнем каталоге гостя (ext4 на виртуальном диске), а не в `/mnt/c`.

== Подготовка окружения и данных

#figure(
  table(
    columns: (4.6cm, 1fr),
    align: (left, left),
    [*Что сделано*], [*Зачем*],
    [`taskset -c 1`], [исключить миграции между ядрами; ядро 0 по методичке часто принимает много прерываний],
    [`sync; cat файл > /dev/null` перед каждым запуском], [одинаковое начальное состояние: грязные страницы сброшены, файл в страничном кэше],
    [Режим Cache], [файл прогрет, чтения и записи идут через страничный кэш],
    [Режим NoCache], [флаг `--no-cache`: у `graph_traverse` это `O_DIRECT`, у `graph_traverse_mmap` лишь рекомендация (`madvise`), кэш остаётся],
    [Размер графа 10 МиБ], [много меньше ОЗУ (15 ГиБ): в режиме Cache весь файл в кэше, major page faults = 0],
    [Не контролировалось], [частота и turbo CPU (в WSL недоступно), фоновая активность Windows, температура и троттлинг],
  ),
  caption: [Настройка окружения],
)

Граф: `graphgen.py -s 10M --seed 427 --topology chain -b 0.5 --min-step-pages 2`. Получено 10 485 760 байт (10 МиБ), 436 905 вершин по 24 байта; соседние в обходе вершины в основном лежат на разных страницах файла.

== Гипотезы

#figure(
  table(
    columns: (0.9cm, 1fr, 1fr),
    align: (center, left, left),
    [*№*], [*Ожидание*], [*Почему*],
    [1], [`read`/`write` без кэша медленнее, чем с кэшем, не менее чем на порядок], [`O_DIRECT`: каждая из ≈1,7 млн операций идёт на устройство и блокирует процесс],
    [2], [`mmap` с кэшем быстрее `read`/`write` с кэшем], [нет системного вызова на каждую вершину, обращения к памяти],
    [3], [у `mmap` разница Cache/NoCache заметно меньше, чем у `read`/`write`], [`--no-cache` там рекомендательный, страницы всё равно проходят через кэш],
    [4], [фоновая нагрузка и `strace` увеличивают время], [конкуренция за CPU; `strace` перехватывает каждый системный вызов],
  ),
  caption: [Гипотезы, сформулированные до серии],
)

== План эксперимента

- Метрика одного запуска: wall time (`%e` из `/usr/bin/time`); сохраняются также user/sys, добровольные и принудительные переключения контекста, minor/major page faults. Разрешение `%e` — 0,01 с.
- Конфигурации: {`graph_traverse`, `graph_traverse_mmap`} × {Cache, NoCache}, все с `--write`, граф `graph-rand.bin`. Итераций: 1 для `read`/`write`, 20 для `mmap` (один проход слишком короткий для измерения).
- $N = 20$ запусков на конфигурацию, режимы Cache и NoCache чередуются, порядок меняется каждый раунд (интерливинг).
- Прогрев: первый запуск каждой серии отбрасывается; решение принято до замеров. В расчёт идут 19 запусков.
- Финальные серии сняты только через `/usr/bin/time`. `strace` и `perf stat` использовались на этапе разведки (`explore.sh`).
- ДИ 95% по распределению Стьюдента: $overline(x) plus.minus t_(0.975; N-1) dot s \/ sqrt(N)$. Нужное число запусков: $N approx (t dot s \/ E)^2$, где $E$ — 5% от среднего.
- $N = 20$ взято с запасом: в пилотных пяти запусках разброс составлял около 1% среднего. После серии нужное $N$ пересчитано (@tab-final).

== Этап 1. Обход через `read`/`lseek`/`write`

В режиме NoCache процесс почти всё время ждёт устройство: загрузка CPU около 9% (user + sys = 13,8 с при 152 с на запуск), добровольных переключений контекста 1 324 261 против 2 с кэшем. Число системных вызовов (`strace -c`) тоже растёт, поскольку при `O_DIRECT` запись вершины требует прочитать весь выровненный блок, изменить его и записать обратно:

#figure(
  table(
    columns: (3.6cm, 1fr, 1fr, 1fr),
    align: (left, right, right, right),
    [*Конфигурация*], [*`lseek`*], [*`read`*], [*`write`*],
    [Cache], [873 811], [436 908], [436 907],
    [NoCache], [1 324 369], [887 466], [436 907],
  ),
  caption: [`graph_traverse --write`: системные вызовы за один обход],
)

Результат: NoCache медленнее Cache в 285 раз (@tab-final). Гипотеза 1 подтвердилась.

== Этап 2. Обход через `mmap`

Системные вызовы на вершину отсутствуют: за 20 обходов `strace` показывает лишь служебные вызовы (в режиме NoCache добавляются 20 `msync` и 40 `madvise`). Вместо них происходят page faults: 54 559 minor faults за запуск, то есть 2560 страниц × 20 обходов плюс служебные. Major faults равны 0, файл в кэше.

Режим NoCache у `mmap` вызывает `madvise(MADV_SEQUENTIAL)` до обхода, а после каждого обхода `msync(MS_SYNC)` и `madvise(MADV_DONTNEED)`. Кэш при этом остаётся, а процесс дожидается синхронной записи грязных страниц: добровольных переключений 55 против 2, а разница между wall time и CPU-временем составляет 0,607 − 0,373 − 0,093 ≈ 0,14 с, при Cache — около 0. Замедление в 1,52 раза объясняется этим ожиданием, а не чтением с диска. Гипотеза 3 подтвердилась.

== Этап 3. Итоговое сравнение

#figure(
  table(
    columns: (3.8cm, 1.5cm, 2.1cm, 1.6cm, 3cm, 2.2cm, 1.9cm),
    align: (left, center, right, right, center, right, right),
    [*Серия*], [*Итер.*], [*Среднее, с*], [*СКО, с*], [*ДИ 95%, с*], [*Медиана, с*], [*Нужное $N$*],
    [`read`/`write`, Cache], [1], [0,533], [0,014], [0,526 – 0,540], [0,530], [2],
    [`read`/`write`, NoCache], [1], [152,0], [3,59], [150,3 – 153,7], [151,3], [1],
    [`mmap`, Cache], [20], [0,399], [0,018], [0,390 – 0,408], [0,400], [4],
    [`mmap`, NoCache], [20], [0,607], [0,118], [0,550 – 0,664], [0,580], [67],
  ),
  caption: [Четыре серии, $N = 19$ после отбрасывания прогрева (`results/summary.txt`)],
) <tab-final>

#figure(
  image("fig1_means.png", width: 82%),
  caption: [Время одного обхода: среднее и 95% ДИ (логарифмическая шкала)],
)

#figure(
  table(
    columns: (3.8cm, 1.8cm, 1.8cm, 3cm, 3cm, 2.6cm),
    align: (left, right, right, right, right, right),
    [*Серия*], [*user, с*], [*sys, с*], [*добр. перекл.*], [*принуд. перекл.*], [*minor faults*],
    [`read`/`write`, Cache], [0,147], [0,378], [2], [2], [160],
    [`read`/`write`, NoCache], [1,621], [12,212], [1 324 261], [5], [161],
    [`mmap`, Cache], [0,334], [0,058], [2], [2], [54 559],
    [`mmap`, NoCache], [0,373], [0,093], [55], [2], [54 559],
  ),
  caption: [Средние характеристики процесса за запуск],
)

Сравнение. Для `read`/`write` NoCache медленнее Cache в 285 раз (Welch $p = 6 dot 10^(-31)$), для `mmap` в 1,52 раза ($p = 4 dot 10^(-7)$). В пересчёте на один обход `mmap` с кэшем быстрее `read`/`write` с кэшем примерно в 27 раз (0,020 с против 0,533 с): вместо трёх системных вызовов на вершину обращение к памяти. Гипотеза 2 подтвердилась.

Погрешность. Полуширина ДИ составляет 1,3%, 1,1%, 2,2% и 9,3% от среднего. Интервалы Cache и NoCache не пересекаются ни для `read`/`write`, ни для `mmap`, поэтому качественный вывод устойчив. Широкий ДИ у `mmap` NoCache вызван одним запуском 1,09 с при медиане 0,58 с (запуск оставлен в данных, см. приложение).

Достаточность. Для трёх серий нужное $N$ (1–4) меньше выполненного. Для `mmap` NoCache оценка даёт $N approx 67$: чтобы сузить ДИ до 5% среднего, нужно около 67 запусков; для сравнения серий с неперекрывающимися ДИ выполненных 19 достаточно.

== Шум и интрузивность инструментов

#figure(
  image("fig4_noise.png", width: 80%),
  caption: [Слева: `read`/`write` Cache без нагрузки и с `stress-ng` ($N = 5$). Справа: без инструмента и под `strace` ($N = 5$)],
)

Фоновая нагрузка (`stress-ng --cpu 20 --io 1`) увеличила время с 0,540 до 2,150 с (в 4 раза), принудительные переключения контекста выросли с 3 до 410, разброс стал заметно больше. `strace` увеличил время с 0,540 до 175,1 с (в 324 раза), потому что перехватывает каждый из ≈1,7 млн системных вызовов. Гипотеза 4 подтвердилась; финальные серии поэтому сняты только через `/usr/bin/time`.

#figure(
  image("fig2_hist.png", width: 100%),
  caption: [Распределения времени запуска по сериям (пунктир — среднее)],
)

= Выводы

+ Без файлового кэша `read`/`write` замедляется в 285 раз (152,0 против 0,533 с): `O_DIRECT` отправляет каждую из миллионов операций на устройство, процесс блокируется (≈1,3 млн добровольных переключений контекста), загрузка CPU падает до 9%.
+ Для `mmap` `--no-cache` не отключает кэш: замедление всего в 1,52 раза даёт ожидание синхронной записи (`msync`). Выводы этапа 2 отличаются от этапа 1, как и предполагало задание.
+ При случайном порядке вершин `mmap` с кэшем быстрее `read`/`write` с кэшем примерно в 27 раз на один обход: нет системных вызовов на вершину, их заменяют page faults (54 559 minor против 160).
+ Критичными условиями оказались режим кэша, фоновая нагрузка (×4) и инструмент измерения (`strace`, ×324). Модель диска не влияет в режиме Cache: файл 10 МиБ целиком в кэше при 15 ГиБ ОЗУ. Закрепление на ядре (`taskset`) в отдельной серии не проверялось.
+ Результаты статистически различимы (ДИ не пересекаются). Точность оценки отношения для `mmap` NoCache (ДИ 9,3%) можно повысить, увеличив $N$ примерно до 67.

#pagebreak()
#heading(numbering: none)[Приложение А. Прогрев, выбросы, повторяемость]

#figure(
  image("fig3_runs.png", width: 78%),
  caption: [Время по номеру запуска. Пустой маркер — отброшенный прогрев, линия — среднее, полоса — 95% ДИ],
)

- Первый запуск каждой серии отброшен по решению до замеров. По данным он от остальных не отличается (0,54; 151,3; 0,39; 0,59 с), то есть систематического прогрева не наблюдалось.
- Выбросы не исключались, критерий исключения до замеров не задавался. Заметный выброс один: запуск 19 серии `mmap` NoCache, 1,09 с при медиане 0,58 с; из-за него среднее (0,607 с) выше медианы, а ДИ шире. Запуски 8 и 9 в сериях с кэшем выше среднего (0,58 и 0,55 с; 0,44 и 0,45 с), причина не установлена: фон хоста в WSL2 не контролировался.
- Время в сериях с кэшем дискретизировано шагом 0,01 с (разрешение `%e`), поэтому СКО около 0,014–0,018 с соизмеримо с шагом.

#heading(numbering: none)[Приложение Б. Состав сдачи и воспроизведение]

Всё лежит в репозитории (ссылка в начале раздела «Ход работы»), папка `ОС/ЛР1`:

- `scripts/` — `prepare.sh` (сборка, граф, паспорт), `explore.sh` (разведка: `time`, `strace -c`, `perf stat`, шум, накладные расходы), `collect.sh rw|mmap` (серии), `analyze.py` (статистика и графики); тексты в приложении В.
- `results/` — сырые данные: `series_rw.csv`, `series_mmap.csv` (четыре серии), `noise.csv`, `overhead.csv`, а также `passport.txt`, `explore.txt`, `summary.txt`, `graphgen.log`.
- `report/` — исходник отчёта (Typst), графики и скрипт их построения.
- Исходники `graph_traverse.c`, `graph_traverse_mmap.c`, `graph_io.h` и генератор `graphgen.py` взяты из репозитория курса без изменений.
- Порядок запуска (из `lab/intro-exp` репозитория курса): `prepare.sh`, `explore.sh`, `collect.sh rw`, `collect.sh mmap`, `analyze.py`; полный прогон занимает больше часа (серия `read`/`write` NoCache — 20 запусков по 2,5 минуты).

#pagebreak()
#heading(numbering: none)[Приложение В. Скрипты эксперимента]

*prepare.sh*

````bash
#!/usr/bin/env bash
# prepare.sh - build traversers, generate the graph, save system passport.
# Variant: Write, Cache/NoCache, 10M, Rand.
# Run from lab/intro-exp: ./scripts/prepare.sh
set -euo pipefail

SIZE=10M        # graph size from variant
SEED=427        # seed from task README
BACKPROB=0.5    # -b from task README
MIN_STEP=2      # --min-step-pages from task README

mkdir -p out data results

# build without optimization flags, same as in README
gcc -o out/graph_traverse src/graph_traverse.c
gcc -o out/graph_traverse_mmap src/graph_traverse_mmap.c

python3 ../util/graphgen.py -s $SIZE --seed $SEED --topology chain \
    -b $BACKPROB --min-step-pages $MIN_STEP -o data/graph-rand.bin > results/graphgen.log 2>&1
ls -l data/graph-rand.bin

# system passport
P=results/passport.txt
{
    echo "### date";        date
    echo "### uname -a";    uname -a
    echo "### lscpu";       lscpu
    echo "### lscpu -e";    lscpu -e
    echo "### nproc";       nproc
    echo "### free -h";     free -h
    # these may be missing in a VM / WSL, then just note it
    echo "### lsblk";       lsblk -o NAME,SIZE,ROTA,TYPE,MODEL,MOUNTPOINT || echo "not available"
    echo "### df -hT data"; df -hT data
    echo "### governor";    cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor || echo "not available"
    echo "### vm.dirty_ratio / dirty_background_ratio / dirty_expire_centisecs"
    cat /proc/sys/vm/dirty_ratio /proc/sys/vm/dirty_background_ratio /proc/sys/vm/dirty_expire_centisecs
    echo "### gcc";         gcc --version | head -1
} > $P 2>&1
echo "saved $P"
````

*explore.sh*

````bash
#!/usr/bin/env bash
# explore.sh - first look at all 4 configs (step 4.3): time, /usr/bin/time -v,
# strace -c, perf stat (if installed), then a noisy run and a strace overhead check.
# Run from lab/intro-exp after prepare.sh: ./scripts/explore.sh
set -uo pipefail

G=data/graph-rand.bin
CORE=1          # pin to cpu1, cpu0 gets most interrupts
ITER_RW=1       # iterations for graph_traverse
ITER_MMAP=20    # iterations for graph_traverse_mmap (one pass is too short)
CHECK_RUNS=5    # runs for noise and overhead checks
LOG=results/explore.txt

CONFIGS=(
    "out/graph_traverse --write $ITER_RW $G"
    "out/graph_traverse --write --no-cache $ITER_RW $G"
    "out/graph_traverse_mmap --write $ITER_MMAP $G"
    "out/graph_traverse_mmap --write --no-cache $ITER_MMAP $G"
)

: > $LOG
for cmd in "${CONFIGS[@]}"; do
    echo "===== $cmd" >> $LOG

    # before every run: flush dirty pages, warm the file for cache runs
    sync; cat $G > /dev/null
    echo "--- time" >> $LOG
    { time taskset -c $CORE $cmd 2> /dev/null ; } 2>> $LOG

    sync; cat $G > /dev/null
    echo "--- /usr/bin/time -v" >> $LOG
    /usr/bin/time -v taskset -c $CORE $cmd 2>&1 | grep -v "^Iteration" >> $LOG

    sync; cat $G > /dev/null
    echo "--- strace -c" >> $LOG
    strace -c -f -S calls taskset -c $CORE $cmd 2>&1 | grep -v "^Iteration" >> $LOG

    if command -v perf > /dev/null; then
        sync; cat $G > /dev/null
        echo "--- perf stat" >> $LOG
        perf stat -e task-clock,context-switches,cpu-migrations,page-faults \
            taskset -c $CORE $cmd 2>&1 | grep -v "^Iteration" >> $LOG
    fi
    echo >> $LOG
    echo "done: $cmd"
done

# noisy measurement: same config without and with background load
CMD="out/graph_traverse --write $ITER_RW $G"
F="%e,%U,%S,%w,%c,%R,%F"
echo "load,run,wall_s,user_s,sys_s,vol_ctx,invol_ctx,minflt,majflt" > results/noise.csv
for i in $(seq $CHECK_RUNS); do
    sync; cat $G > /dev/null
    /usr/bin/time -f "quiet,$i,$F" -a -o results/noise.csv taskset -c $CORE $CMD 2> /dev/null
done
if command -v stress-ng > /dev/null; then
    stress-ng --cpu $(nproc) --io 1 --timeout 300s > /dev/null 2>&1 &
else
    for c in $(seq $(nproc)); do yes > /dev/null & done
fi
sleep 1
for i in $(seq $CHECK_RUNS); do
    sync; cat $G > /dev/null
    /usr/bin/time -f "loaded,$i,$F" -a -o results/noise.csv taskset -c $CORE $CMD 2> /dev/null
done
kill $(jobs -p) 2> /dev/null
wait 2> /dev/null
echo "done: noise check"

# tool overhead: plain run vs run under strace
echo "tool,run,wall_s,user_s,sys_s,vol_ctx,invol_ctx,minflt,majflt" > results/overhead.csv
for i in $(seq $CHECK_RUNS); do
    sync; cat $G > /dev/null
    /usr/bin/time -f "plain,$i,$F" -a -o results/overhead.csv taskset -c $CORE $CMD 2> /dev/null
    sync; cat $G > /dev/null
    /usr/bin/time -f "strace,$i,$F" -a -o results/overhead.csv \
        strace -c -f -o /dev/null taskset -c $CORE $CMD 2> /dev/null
done
echo "done: overhead check, log in $LOG"
````

*collect.sh*

````bash
#!/usr/bin/env bash
# collect.sh - final series for one program: Cache and NoCache runs interleaved.
# Usage: ./scripts/collect.sh rw    (graph_traverse)
#        ./scripts/collect.sh mmap  (graph_traverse_mmap)
set -euo pipefail

G=data/graph-rand.bin
N=${N:-20}      # runs per config, chosen from pilot (see report)
CORE=1          # pin to cpu1, cpu0 gets most interrupts
ITER_RW=1       # iterations for graph_traverse
ITER_MMAP=20    # iterations for graph_traverse_mmap (one pass is too short)

if [ "$1" = "rw" ]; then
    BIN=out/graph_traverse; ITER=$ITER_RW
else
    BIN=out/graph_traverse_mmap; ITER=$ITER_MMAP
fi
OUT=results/series_$1.csv

echo "timestamp,prog,mode,iterations,run_id,wall_s,user_s,sys_s,vol_ctx,invol_ctx,minflt,majflt" > $OUT
for i in $(seq $N); do
    # flip order every round so neither mode always goes first
    if [ $((i % 2)) -eq 1 ]; then ORDER="cache nocache"; else ORDER="nocache cache"; fi
    for mode in $ORDER; do
        FLAGS="--write"
        if [ $mode = nocache ]; then FLAGS="--write --no-cache"; fi
        # same state before every run: dirty pages flushed, file in page cache
        sync; cat $G > /dev/null
        /usr/bin/time -f "$(date +%s),$1,$mode,$ITER,$i,%e,%U,%S,%w,%c,%R,%F" -a -o $OUT \
            taskset -c $CORE $BIN $FLAGS $ITER $G 2> /dev/null
    done
    echo "$1: round $i/$N"
done
echo "saved $OUT"
````

*analyze.py*

````python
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
````


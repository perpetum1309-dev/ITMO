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

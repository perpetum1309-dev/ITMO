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

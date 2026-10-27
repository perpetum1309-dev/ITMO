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

#!/bin/bash
# usage: run_bg.sh <CASE> <logfile> <phases...>
CASE=$1; LOG=$2; shift 2
cd /public/home/maxue/RSI/kp-transport/work/hyypaper2-batch
python3 drive.py "$CASE" "$@" > "$LOG" 2>&1
echo "EXIT=$?" >> "$LOG"

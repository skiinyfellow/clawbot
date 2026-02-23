#!/bin/bash
# Keep CLAWBOT running - auto-restart if it crashes

LOG_FILE="/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_monitor.log"
SCRIPT_DIR="/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp"
LOCK_FILE="/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/keep_alive.lock"

# Exit if already running
if [ -f "$LOCK_FILE" ]; then
    exit 0
fi
touch "$LOCK_FILE"

trap "rm -f $LOCK_FILE" EXIT

while true; do
    if ! pgrep -f "clawbot_monitor_v2" > /dev/null; then
        echo "$(date): CLAWBOT not running, starting..." >> $LOG_FILE
        cd $SCRIPT_DIR
        python3 clawbot_monitor_v2.py >> $LOG_FILE 2>&1 &
    fi
    sleep 60
done

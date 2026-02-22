#!/bin/bash
# Keep CLAWBOT LIVE running - auto-restart if it crashes

LOG_FILE="/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_live.log"
SCRIPT_DIR="/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp"

while true; do
    if ! pgrep -f "clawbot_live_v2" > /dev/null; then
        echo "$(date): CLAWBOT LIVE not running, starting..." >> $LOG_FILE
        cd $SCRIPT_DIR
        python3 clawbot_live_v2.py >> $LOG_FILE 2>&1 &
    fi
    sleep 60
done

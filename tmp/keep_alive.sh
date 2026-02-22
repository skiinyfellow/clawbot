#!/bin/bash
# Keep CLAWBOT running - auto-restart if it crashes

while true; do
    echo "$(date): Checking CLAWBOT..."

    if ! pgrep -f "clawbot_monitor" > /dev/null; then
        echo "$(date): CLAWBOT not running, starting..."
        cd /home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp
        python3 clawbot_monitor_v2.py >> /tmp/clawbot.log 2>&1 &
    else
        echo "$(date): CLAWBOT is running"
    fi

    sleep 60
done

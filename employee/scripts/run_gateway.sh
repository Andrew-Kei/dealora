#!/bin/bash
# Run the Hermes gateway in the foreground and start it again whenever it exits.
#
# dealora start runs it in the background; dealora service install has launchd (macOS) or systemd
# (Linux) run it at login. On a Mac the computer is kept awake for as long as it runs
# (caffeinate; a closed lid still sleeps). Ctrl-C, or dealora stop, stops it for good.
#
#     bash employee/scripts/run_gateway.sh
#
# Every start and exit is written to $HERMES_HOME/logs/dealora-gateway-runs.log (HERMES_HOME
# defaults to ~/.hermes) with the time, so a report can show when the gateway was down.

HERMES="${HERMES:-hermes}"
# The workbench bundle next to this script's repository, unless another one is given.
if [ -z "${HERMES_WEBAPP_DIST:-}" ]; then
    dist="$(cd "$(dirname "$0")/../.." && pwd)/workbench/dist"
    [ -f "$dist/index.html" ] && export HERMES_WEBAPP_DIST="$dist"
fi
LOG="${HERMES_HOME:-$HOME/.hermes}/logs/dealora-gateway-runs.log"
mkdir -p "$(dirname "$LOG")"

stamp() { date "+%Y-%m-%dT%H:%M:%S%z"; }
child=""
# Stopped (Ctrl-C here, or `dealora stop`): stop the gateway too, and wait for it to finish.
trap 'echo "$(stamp) stopped by hand" | tee -a "$LOG"; [ -n "$child" ] && kill "$child" 2>/dev/null && wait "$child" 2>/dev/null; exit 0' INT TERM

cd /tmp || exit 1          # never start it inside a project folder: its tools would run there
if command -v caffeinate >/dev/null 2>&1; then
    caffeinate -i -w $$ &  # macOS: no idle sleep while this script is alive
fi

while true; do
    echo "$(stamp) gateway starting" | tee -a "$LOG"
    "$HERMES" gateway run -v &
    child=$!
    wait "$child"
    code=$?
    echo "$(stamp) gateway exited with $code; starting again in 5s" | tee -a "$LOG"
    sleep 5
done

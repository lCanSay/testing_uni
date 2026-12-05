#!/usr/bin/env bash
# Runs every load level one after another, each in its own Locust process.
# Start the target first in another terminal:  python target.py
set -euo pipefail
cd "$(dirname "$0")"

HOST="http://127.0.0.1:8000"
LEVELS=(${LEVELS:-50 105 130 155 210})
RUN_TIME="${RUN_TIME:-150s}"
PAUSE="${PAUSE:-10}"
PY="${PYTHON:-python}"

mkdir -p results

if ! curl -fs "$HOST/items" >/dev/null; then
  echo "target is not answering on $HOST, start it with: python target.py" >&2
  exit 1
fi
TARGET_PID="$(pgrep -f '^[^ ]*python[0-9.]* ([^ ]*/)?target\.py' | head -n1 || true)"

for N in "${LEVELS[@]}"; do
  echo "== pause ${PAUSE}s before level $N users"
  sleep "$PAUSE"
  echo "== level $N users, $RUN_TIME"
  locust -f locustfile.py --host "$HOST" --headless \
    --users "$N" --spawn-rate "$N" --run-time "$RUN_TIME" --reset-stats \
    --csv "results/u$N" --only-summary &
  LOCUST_PID=$!
  "$PY" monitor.py --pid "$LOCUST_PID" --out "results/u${N}_cpu.csv" \
    ${TARGET_PID:+--target-pid "$TARGET_PID"} &
  MON_PID=$!
  wait "$LOCUST_PID" || echo "locust exited with $? at level $N (failures present?)"
  wait "$MON_PID" || true
done

echo "done, now run: $PY summarize.py"

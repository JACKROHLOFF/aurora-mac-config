#!/usr/bin/env bash
# Substitute all input and output commands for a synthetic charge cycle.
set -euo pipefail
cd "$(dirname "$0")"
source ./attended-charge.sh
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
sw=$tmp
printf '#!/bin/sh\nexit 0\n' > "$tmp/poppyos-login-check"
printf '#!/bin/sh\necho "$@" >> "$0.log"\n' > "$tmp/aurora-desktop"
chmod +x "$tmp/poppyos-login-check" "$tmp/aurora-desktop"
sample() {
  ac=1 capacity=100 suspended=0 status=Full enabled='b true' start=75 end=80
}
next_sample() {
  read -r ac capacity suspended status
  if [[ -f $tmp/aurora-desktop.log ]]; then
    enabled='b false' start=100 end=100
  fi
}
(
  cycle <<'SAMPLES'
0 98 0 Discharging
1 98 0 Full
0 74 1 Discharging
1 74 1 Charging
1 79 1 Charging
1 80 1 Not charging
1 80 1 Not charging
1 80 1 Not charging
1 80 1 Not charging
1 80 1 Not charging
1 81 1 Charging
SAMPLES
) > "$tmp/ok"
grep -q 'Normal charging resumed' "$tmp/ok"
grep -q 'Suspend and wake observed' "$tmp/ok"
test "$(cat "$tmp/aurora-desktop.log")" = 'set battery.chargeLimitPercent null'
# Abort on an out-of-range reading and restore the starting policy.
set +e
(
  set -e
  next_sample() { end=90; }
  cycle
) > "$tmp/failed" 2>&1
code=$?
set -e
test "$code" = 1
grep -q 'Charge policy changed' "$tmp/failed"
test "$(wc -l < "$tmp/aurora-desktop.log")" = 2
echo 'Charge cycle and interrupted policy restoration passed with simulated readings.'

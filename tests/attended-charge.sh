#!/usr/bin/env bash
# Start after the attended boot. Keep this terminal open through the cycle.
set -euo pipefail
sw=/run/current-system/sw/bin
bat=/sys/class/power_supply/macsmc-battery
ac_path=/sys/class/power_supply/macsmc-ac/online
suspend_path=/sys/power/suspend_stats/success

sample() {
  ac=$(<"$ac_path")
  capacity=$(<"$bat/capacity")
  status=$(<"$bat/status")
  suspended=$(<"$suspend_path")
  start=$(<"$bat/charge_control_start_threshold")
  end=$(<"$bat/charge_control_end_threshold")
  enabled=$(busctl --system get-property org.freedesktop.UPower \
    /org/freedesktop/UPower/devices/battery_macsmc_battery \
    org.freedesktop.UPower.Device ChargeThresholdEnabled)
  printf '%(%F %T)T  AC=%s  %s%%  %s  %s/%s  sleeps=%s\n' -1 "$ac" "$capacity" "$status" "$start" "$end" "$suspended"
}

restore_limit() {
  echo "Restoring No limit."
  if ! "$sw/aurora-desktop" set battery.chargeLimitPercent null; then
    echo "Restoration failed. Follow docs/ATTENDED-BOOT.md now." >&2
    return 1
  fi
}

next_sample() {
  sleep 30
  sample
}

cycle() {
  "$sw/poppyos-login-check" post-boot
  trap restore_limit EXIT
  trap 'exit 130' INT TERM HUP
  sample
  local baseline=$suspended unplugged=0 reconnected=0 woke=0 low=0 began=-1 held=0
  echo "Disconnect AC for one reading, then reconnect for one reading. Close the lid and wake the Mac. Check the lock screen."
  echo "Then use it unplugged until below 75%. Leave this terminal open. Ctrl+C restores No limit."
  while true; do
    if [[ $enabled != 'b true' || $start != 75 || $end != 80 ]]; then
      echo "Charge policy changed during the test." >&2
      return 1
    fi
    if (( suspended > baseline && !woke )); then
      woke=1
      echo "Suspend and wake observed. Limits retained."
    fi
    if (( !ac )); then
      unplugged=1
      began=-1
      held=0
      if (( capacity < 75 && !low )); then
        low=1
        echo "Below 75%. Connect AC now and leave it connected."
      fi
    elif (( unplugged )); then
      if (( !reconnected )); then
        echo "AC reconnection observed. Limits retained."
        reconnected=1
      fi
      if (( low && began < 0 && capacity <= 75 )) && [[ $status == Charging ]]; then
        began=$capacity
        echo "Charging observed. Waiting for the cutoff."
      fi
      if (( began >= 0 && capacity > 81 )); then
        echo "Exceeded the cutoff range." >&2
        return 1
      fi
      if (( began >= 0 && capacity > began && capacity >= 79 && capacity <= 81 )) &&
         [[ $status == 'Not charging' || $status == Full ]]; then
        held=$((held + 1))
        if (( held >= 5 )); then
          echo "Charging stopped near 80% for five consecutive readings."
          if (( !woke )); then echo "Suspend and wake with the limit enabled still need testing."; fi
          break
        fi
      else
        held=0
      fi
    fi
    next_sample
  done
  restore_limit
  trap - EXIT
  echo "Leave AC connected until capacity rises above the observed cutoff."
  local cutoff=$capacity
  while true; do
    next_sample
    if [[ $enabled != 'b false' || $start != 100 || $end != 100 || $ac != 1 ]]; then
      echo "Check No limit and the AC connection. Charging resumption is unconfirmed." >&2
      return 1
    fi
    if (( capacity > cutoff && capacity > 80 )) && [[ $status == Charging || $status == Full ]]; then
      echo "Normal charging resumed above the cutoff. No limit is active."
      break
    fi
  done
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then cycle; fi

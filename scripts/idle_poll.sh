# SPDX-License-Identifier: GPL-3.0-or-later
# Only the parent shell owns the rollback list. Never read privileged write
# destinations from a saved run or assume that state0 means POLL.
poll_changed=()

poll_restore() {
 local path
 local -a targets=() failed=()
 (( ${#poll_changed[@]} )) || return 0
 for path in "${poll_changed[@]}"; do
  if [[ -f $path/disable && $(<"$path/name") == POLL ]]; then
   targets+=("$path/disable")
  fi
 done
 if (( ${#targets[@]} )); then
  printf '0\n' | sudo -n tee -- "${targets[@]}" >/dev/null || :
 fi
 for path in "${poll_changed[@]}"; do
  if [[ ! -f $path/disable || $(<"$path/name") != POLL || $(<"$path/disable") != 0 ]]; then
   failed+=("$path")
   echo "WARNING: Cannot verify POLL restoration at $path. Check name and restore disable=0 for POLL." >&2
  fi
 done
 poll_changed=("${failed[@]}")
 (( ${#failed[@]} == 0 )) || return 1
 echo 'CPU idle: restored original POLL settings.'
}

poll_prepare() {
 local workload=$1 path name flag state= enabled=0 total=0
 local -a states=() targets=()
 for path in /sys/devices/system/cpu/cpu[0-9]*/cpuidle/state[0-9]*; do
  [[ -d $path ]] || continue
  if ! read -r name < "$path/name"; then
   if [[ $DISABLE_IDLE_POLLING == false ]]; then state=Unknown; break; fi
   die "Cannot identify idle state: $path"
  fi
  [[ $name == POLL ]] || continue
  if ! read -r flag < "$path/disable" || [[ $flag != [01] ]]; then
   if [[ $DISABLE_IDLE_POLLING == false ]]; then state=Unknown; break; fi
   die "Cannot read POLL setting: $path"
  fi
  states+=("$path")
  if [[ $flag == 0 ]]; then targets+=("$path/disable"); fi
 done
 total=${#states[@]}
 enabled=${#targets[@]}
 if [[ $state == Unknown ]]; then echo "WARNING: CPU idle settings could not be read." >&2
 elif (( !total )); then state="No POLL state"
 elif (( !enabled )); then state=Disabled
 elif [[ $DISABLE_IDLE_POLLING == true ]]; then
  # Arm cleanup before the first write, including partial failures.
  poll_changed=("${targets[@]%/disable}")
  printf 'Original POLL disable=0: %s\n' "${poll_changed[@]}" > "$RUN/logs/poll-$workload.txt"
  printf '1\n' | sudo -n tee -- "${targets[@]}" >/dev/null || die "Could not disable POLL for $workload"
  for path in "${states[@]}"; do
   [[ $(<"$path/name") == POLL && $(<"$path/disable") == 1 ]] || die "POLL verification failed: $path"
  done
  state=Disabled
 elif (( enabled == total )); then state=Enabled
 else state="Mixed ($enabled of $total enabled)"
 fi
 echo "CPU idle: $workload · POLL $state (temporary disable requested: $DISABLE_IDLE_POLLING)"
 printf 'CPUIDLE_POLL_%s=%s\n' "$workload" "$state" >> "$RUN/metadata.txt"
}

# SPDX-License-Identifier: GPL-3.0-or-later
# Resolve before recording. A saved run never switches games on resume.
GAMING_PLAN=xonotic
UE5_SIZE=
UE5_DISPLAY=fullscreen
UE5_TEST_FPS=
UE5_CACHE="$BASE/ue5-tests/ready.json"
install_xonotic(){
 local answer
 if command -v xonotic-sdl >/dev/null; then
  echo "Xonotic SDL already available at $(command -v xonotic-sdl). No changes made."
  return 0
 fi
 command -v pacman >/dev/null || die 'pacman unavailable. Install Xonotic manually and make xonotic-sdl available in PATH.'
 command -v sudo >/dev/null || die 'sudo unavailable. Ask an administrator to install Xonotic with pacman.'
 cat <<'NOTICE'
Install Xonotic (required for Gaming)

  Package          xonotic and required dependencies
  Installation     System-wide via pacman
  Privileges       sudo for this installation only
  Command          sudo pacman -S --needed xonotic

Review the package list and size in pacman before accepting.
NOTICE
 if ! read -r -p 'Continue to pacman? [y/N] ' answer || [[ ${answer,,} != y && ${answer,,} != yes ]]; then
  echo 'Cancelled. No package command was run.'
  return 1
 fi
 sudo pacman -S --needed xonotic || die 'Xonotic installation cancelled or failed. Review the pacman output above.'
 command -v xonotic-sdl >/dev/null || die 'xonotic-sdl is still missing. Check PATH and the installed xonotic package.'
 echo "Xonotic SDL ready at $(command -v xonotic-sdl)."
 echo 'Check the gaming preset with ./autofdo.sh check --preset gaming'
}

ue5_validate(){
 [[ $UE5_TIMEOUT =~ ^[1-9][0-9]{0,3}$ && $UE5_RUNS =~ ^[1-9][0-9]?$ && $PERIOD_UE5 =~ ^[1-9][0-9]{0,8}$ && $UE5_WEIGHT =~ ^[1-9][0-9]?$ ]] || die "Invalid UE5 timeout, runs, period or weight (1-99%)"
 [[ $UE5_DIR == /* ]] || die 'Set UE5_DIR to an absolute path'
}
ue5_status(){
 python3 -I "$BASE/workloads/ue5.py" status "$UE5_DIR" "$UE5_RESOLUTION" "$UE5_CACHE" "$UE5_TIMEOUT" 1 "$BASE/ue5-tests" "$UE5_DISPLAY"
}
game_plan(){
 active gaming || return 0
 # Local one-off presets retain their Xonotic-only contract.
 [[ $PRESET == gaming ]] || return 0
 case $GAMING_MODE in
  xonotic) return 0;;
  auto|mixed) ue5_validate;;
  *) die 'GAMING_MODE must be auto, mixed or xonotic';;
 esac
 local result rating
 if [[ ! -f $UE5_DIR/Benchmark.sh ]]; then
  [[ $GAMING_MODE == auto ]] || die 'Mixed mode requires UE5. Check UE5_DIR or run ./autofdo.sh install-ue5'
  echo 'UE5 not installed (optional). Auto: Xonotic only.'
 elif result=$(python3 -I "$BASE/workloads/ue5.py" plan "$UE5_DIR" "$UE5_RESOLUTION" "$UE5_CACHE" "$UE5_TIMEOUT" 1 "$BASE/ue5-tests"); then
  read -r UE5_SIZE UE5_DISPLAY UE5_TEST_FPS rating <<< "$result"
  if [[ $rating == low && $GAMING_MODE == auto ]]; then
   echo 'Auto: Xonotic only. UE5 passed but averaged under 15 FPS.'
   return 0
  fi
  if [[ $rating == low ]]; then echo 'Mixed mode selected explicitly. Including UE5 despite low FPS.'; fi
  GAMING_PLAN=mixed
  GAMING_DURATION=$XONOTIC_MIX_SECONDS
 else
  UE5_SIZE=
  [[ $GAMING_MODE == auto ]] || die 'Mixed mode requires a successful ./autofdo.sh test-ue5'
  echo 'Auto: Xonotic only. Optional compatibility test: ./autofdo.sh test-ue5'
 fi
}
mixed(){ [[ $GAMING_PLAN == mixed ]]; }
needs_record(){
 [[ ! -s $RUN/perf/perf-$1.data ]] || { [[ $1 == gaming ]] && mixed && [[ ! -s $RUN/perf/perf-ue5.data ]]; }
}
ue5_failed(){
 rm -f -- "$UE5_CACHE"
 echo "UE5 recording failed. Run ./autofdo.sh test-ue5 before resuming." >&2
 return 1
}
record_ue5(){
 local dir="$RUN/logs/ue5" partial="$RUN/perf/perf-ue5.data.partial"
 # Earlier helpers always used fullscreen and cannot validate the display field.
 local helper="$RUN/ue5.py"
 local digest
 digest=$(sha256sum < "$helper")
 if [[ ${digest%% *} == 69162046f2b87aa57911db564925eeba952f5b7549e6b61ff9301ee0a24a013f || ${digest%% *} == 3cbbf2744b0c0d87d4a74d3d96b6fb7f8d102ef14a5aadeb38bd511c4619089c ]]; then
  helper="$BASE/workloads/ue5.py"
  echo 'Using updated UE5 cache reader for legacy snapshot'
 fi
 [[ $(ue5_status) == "$UE5_SIZE" ]] || return 1
 mkdir -p "$dir"; rm -f "$dir/validated"
 perf record "$PERF_EVENT_OPTION" "$PERF_EVENT" -a -N -b -c "$PERIOD_UE5" -o "$partial" -- \
  python3 -I -u "$helper" capture "$UE5_DIR" "$UE5_SIZE" "$UE5_CACHE" "$UE5_TIMEOUT" "$UE5_RUNS" "$dir" "$UE5_DISPLAY" || { ue5_failed; return 1; }
 [[ -s $partial && -s $dir/validated ]] || { ue5_failed; return 1; }
 mv -- "$partial" "$RUN/perf/perf-ue5.data"
}
gaming_stats(){
 stats_one gaming
 if mixed; then
  stats_one ue5
  python3 "$BASE/scripts/game_mix.py" stats "$RUN"
 fi
}

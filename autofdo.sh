#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
set -Eeuo pipefail
BASE=$(cd -- "$(dirname -- "$0")" && pwd)
VERSION=$(<"$BASE/VERSION")
if [[ ${1:-} == --version ]]; then echo "hC-AutoFDO v$VERSION"; exit; fi
if [[ ${1:-} == tui || ( $# == 0 && -t 0 && -t 1 ) ]]; then
 [[ $# -le 1 ]] || { echo 'Usage: autofdo.sh tui' >&2; exit 1; }
 [[ $EUID != 0 ]] || { echo 'Run as normal user.' >&2; exit 1; }
 exec python3 "$BASE/scripts/tui.py"
fi
# Help also works before setup and while another run holds the recording lock.
case ${1:-help} in
 help|-h|--help)
  echo "hC-AutoFDO v$VERSION"
  cat <<'HELP'
Usage: ./autofdo.sh COMMAND [OPTIONS]

Getting started
  tui                            Open Guided profiling (also the interactive default)
  prepare-desktop [--preset NAME] Prepare shared files for the selected desktop backend
  build-schbench                 Download, verify and build schbench locally
  dependencies [--preset NAME]   List missing packages and manual setup steps
  install-deps [--preset NAME] [PACKAGE ...]
                                 Review and install missing repository packages
  install-xonotic               Offer system-wide installation via pacman
  install-ue5 [--plan]           Review and install the optional Linux benchmark
  test-ue5                       Test one real Vulkan run without perf
  check [--preset NAME]          Check requirements without recording
  all [--preset NAME]            Record, convert, analyse and merge
  resume RUN                     Continue an interrupted run with its saved settings

Existing data
  report RUN_OR_COMPARISON [--redact] [--output FILE.html]
  compare RUN_A RUN_B --output DIR [--preset NAME]
          [--profile-a LABEL] [--profile-b LABEL] [--filter REGEX]
  multi-compare RUN RUN [RUN ...] --output DIR [--preset NAME] [--min-weight PCT]
  Use a new directory for each comparison. Add --help to these three commands
  for details. Refresh an existing comparison with report.

Individual steps
  record WORKLOAD [RUN] [--preset NAME]   Use --preset only for a new run
  convert RUN                   Convert perf recordings to profiles
  analyze RUN                   Check recording quality and profile statistics
  profile-stats RUN             Refresh function statistics
  subsystems RUN                Map functions to kernel subsystems
  merge RUN [--preset NAME]     Combine existing profiles

Presets: balanced (default), interactive, gaming, development, development-release
Development Release produces development and balanced profiles in one session.
Recording order: schbench, desktop, gaming, kernel, llvm (enabled workloads only)
Show the installed version with ./autofdo.sh --version.
HELP
  exit 0;;
esac
if [[ ${1:-} == report ]]; then
 shift
 exec python3 "$BASE/scripts/html_report.py" "$@"
fi
if [[ ( ${1:-} == compare || ${1:-} == multi-compare ) && ${2:-} != --help && ${2:-} != -h ]]; then
 source "$BASE/defaults.conf"
 [[ ! -f $BASE/config.conf ]] || source "$BASE/config.conf"
 export GENERATE_HTML_REPORT
fi
if [[ ${1:-} == compare ]]; then
 shift
 exec python3 "$BASE/scripts/compare.py" "$@"
fi
if [[ ${1:-} == multi-compare ]]; then
 shift
 exec python3 "$BASE/scripts/multi_compare.py" "$@"
fi
source "$BASE/scripts/workloads.sh"
source "$BASE/scripts/idle_poll.sh"
source "$BASE/scripts/gaming.sh"
# Keep the existing weight, conversion and analysis order independent of recording.
ALL_NAMES=(kernel llvm schbench desktop gaming)
RECORD_ORDER=(schbench desktop gaming kernel llvm)
NAMES=()
PRESET=default
RELEASE_BALANCED_WEIGHTS=
die(){ echo "ERROR: $*" >&2; exit 1; }
[[ $EUID != 0 ]] || die 'Run as normal user.'
# Wrap only recording workflows; the TUI itself and analysis-only commands stay uninhibited.
original_args=("$@")
case ${1:-} in
 test-ue5)
  if [[ ${HC_AUTOFDO_INHIBITED:-0} != 1 ]]; then
   exec python3 "$BASE/scripts/inhibit.py" "$BASE/autofdo.sh" "$@"
  fi;;
esac
if [[ ${1:-} != _preset_weights ]]; then
 mkdir -p "$BASE/runs"
 exec 9>"$BASE/.lock"; flock -n 9 || die 'Another run is active.'
fi
# Installation is independent of the profiling kernel and local workload settings.
if [[ ${1:-} == build-schbench ]]; then
 [[ $# == 1 ]] || die "Usage: ./autofdo.sh build-schbench"
 exec python3 -I "$BASE/scripts/build_schbench.py"
fi
if [[ ${1:-} == install-xonotic ]]; then
 [[ $# == 1 ]] || die 'Usage: ./autofdo.sh install-xonotic'
 install_xonotic
 exit 0
fi
source "$BASE/defaults.conf"
[[ ! -f $BASE/config.conf ]] || source "$BASE/config.conf"
cmd=${1:-help}; shift || :
if [[ $cmd == _ue5_dir ]]; then
 printf '%s' "$UE5_DIR"
 exit 0
fi
if [[ $cmd == install-ue5 ]]; then
 [[ $# == 0 || ( $# == 1 && $1 == --plan ) ]] || die 'Usage: ./autofdo.sh install-ue5 [--plan]'
 exec python3 -I "$BASE/scripts/install_ue5.py" "$UE5_DIR" "$@"
fi
if [[ $cmd == test-ue5 ]]; then
 [[ $# == 0 ]] || die 'Usage: ./autofdo.sh test-ue5'
 ue5_validate
 [[ -f $UE5_DIR/Benchmark.sh ]] || die 'Optional UE5 benchmark missing. Check UE5_DIR or run ./autofdo.sh install-ue5. Xonotic alone is available.'
 mkdir -p "$BASE/ue5-tests"
 rm -f -- "$UE5_CACHE"
 exec python3 -I -u "$BASE/workloads/ue5.py" test "$UE5_DIR" "$UE5_RESOLUTION" "$UE5_CACHE" "$UE5_TIMEOUT" 1 "$BASE/ue5-tests"
fi
guided=false
if [[ $cmd == _guided_check ]]; then guided=true; cmd=check; fi
requested_preset=; positional=()
while (( $# )); do
 if [[ $1 == --preset ]]; then
  [[ $# -ge 2 && -z $requested_preset ]] || die 'Specify one preset name'
  requested_preset=$2; shift 2
 else positional+=("$1"); shift; fi
done
set -- "${positional[@]}"
apply_preset(){
 [[ $1 =~ ^[a-zA-Z0-9_-]+$ && -f $BASE/presets/$1.conf ]] || die "Unknown preset: $1"
 WEIGHT_GAMING=0; source "$BASE/presets/$1.conf"; PRESET=$1
}
resolve_settings(){
 if [[ $PERF_EVENT == auto ]]; then
  case $(awk '/^vendor_id/ {print $3; exit}' /proc/cpuinfo) in
   AuthenticAMD) PERF_EVENT=RETIRED_TAKEN_BRANCH_INSTRUCTIONS:k; PERF_EVENT_OPTION=--pfm-events;;
   GenuineIntel) PERF_EVENT=br_inst_retired.near_taken:k; PERF_EVENT_OPTION=-e;;
   *) die 'Unknown CPU vendor; configure PERF_EVENT and PERF_EVENT_OPTION manually';;
  esac
 fi
 [[ $PERF_EVENT_OPTION != auto ]] || die 'Set PERF_EVENT_OPTION for manual event'
 if [[ $SCHBENCH_ARGS == auto ]]; then
  local threads=$(( $(nproc) / 2 )); (( threads > 0 )) || threads=1
  SCHBENCH_ARGS="-m 2 -t $threads -F 1024 -n 2 -s 2000 -r 270"
 fi
}
select_names(){
 NAMES=(); local n v total=0
 for n in "${ALL_NAMES[@]}"; do
  v=WEIGHT_${n^^}; v=${!v}
  [[ $v =~ ^(0|[1-9][0-9]{0,5})$ ]] || die "Invalid weight for $n"
  if (( v > 0 )); then NAMES+=("$n"); total=$((total+v)); fi
 done
 (( total > 0 )) || die 'At least one positive weight required'
}
active(){ [[ " ${NAMES[*]} " == *" $1 "* ]]; }
if [[ $cmd == _preset_weights ]]; then
 # Each preview starts from the same defaults and trusted local settings.
 for preset in "$@"; do
  (
   apply_preset "$preset" >/dev/null
   select_names
   echo "$preset $WEIGHT_KERNEL $WEIGHT_LLVM $WEIGHT_SCHBENCH $WEIGHT_DESKTOP $WEIGHT_GAMING"
  )
 done
 exit
fi
if [[ $cmd == prepare-desktop ]]; then
 [[ $# == 0 ]] || die 'Usage: ./autofdo.sh prepare-desktop [--preset NAME]'
 apply_preset "${requested_preset:-balanced}"
 desktop_resolve
 if [[ $DESKTOP_BACKEND == portable ]]; then portable_action prepare-all
 else bash "$DESKTOP_SCRIPT" prepare-all; fi
 exit
fi
# The package inventory must also work before booting the profiling kernel.
if [[ $cmd == dependencies || $cmd == _dependencies || $cmd == install-deps ]]; then
 [[ $cmd == install-deps || $# == 0 ]] || die 'Use dependencies [--preset NAME]'
 apply_preset "${requested_preset:-balanced}"
 select_names
 HC_WORKLOADS="${NAMES[*]}"
 HC_SESSION_ERROR=
 if active desktop; then
  desktop_resolve
  HC_SESSION_ERROR=$(desktop_session_check 2>&1) || :
 fi
 export HC_WORKLOADS HC_SESSION_ERROR PRESET VMLINUX LLVM_DIR KERNEL_ROOT KERNEL_VARIANT TC_BUILD_DIR
 export DESKTOP_BACKEND DESKTOP_PORTABLE_ROOT DESKTOP_BROWSER BRAVE_BIN
 export GENERATE_SUBSYSTEM_STATS DESKTOP_SCRIPT DESKTOP_ENABLE_BRAVE DESKTOP_ENABLE_SMARTGIT
 export DESKTOP_ENABLE_WRITER DESKTOP_ENABLE_DRAW DESKTOP_ENABLE_NETWORK DESKTOP_ENABLE_MEDIA
 export DESKTOP_ENABLE_VULKAN DESKTOP_ENABLE_OPENGL GAMING_MODE UE5_DIR UE5_RESOLUTION
 exec python3 -I "$BASE/scripts/dependencies.py" "$cmd" "$@"
fi
if [[ $cmd == all || $cmd == check || ( $cmd == record && $# == 1 ) ]]; then
 apply_preset "${requested_preset:-balanced}"
 if [[ $PRESET == development-release ]]; then
  RELEASE_BALANCED_WEIGHTS=$(source "$BASE/presets/balanced.conf"; echo "$WEIGHT_KERNEL $WEIGHT_LLVM $WEIGHT_SCHBENCH $WEIGHT_DESKTOP $WEIGHT_GAMING")
 fi
 resolve_settings
 select_names
 if active desktop; then desktop_resolve; desktop_session_check; fi
 if [[ $cmd != check && ${HC_AUTOFDO_INHIBITED:-0} != 1 ]]; then
  exec 9>&-
  exec python3 "$BASE/scripts/inhibit.py" "$BASE/autofdo.sh" "${original_args[@]}"
 fi
 game_plan
elif [[ -n $requested_preset && $cmd != merge ]]; then die 'Preset override only for new runs, check or merge'; fi
id_file(){ readelf -n "$1" | awk '/Build ID:/ {print $3}'; }
check_kernel(){
 [[ -z $EXPECTED_KERNEL_SUFFIX || $(uname -r) == *"$EXPECTED_KERNEL_SUFFIX" ]] || die "Wrong kernel: $(uname -r)"
 [[ -s $1 ]] || die "Missing $1"
 local a b; a=$(python3 "$BASE/scripts/buildid.py"); b=$(id_file "$1"); [[ -n $a && $a == "$b" ]] || die "Build ID mismatch: $a / $b"
 readelf -SW "$1" | grep -E '\.(debug_info|zdebug_info)[[:space:]]' >/dev/null || die 'No DWARF debug info'
 echo "Kernel build ID: $a"
}
space(){ local avail; avail=$(df -Pk "$1" | awk 'END{print $4}'); (( avail >= $2*1024*1024 )) || die "Insufficient space: $1 (need $2 GiB)"; }
passed(){
 if [[ $guided == true ]]; then echo "[OK] $*"; fi
}
check(){
 if [[ $guided == true ]]; then
  # Keep resolved values separate from human-readable diagnostics.
  printf 'HC_PLAN\0'; printf '%s\0' "$DESKTOP_SCRIPT" "$DESKTOP_DURATION" "$GAMING_DURATION" "$SCHBENCH_ARGS" "$GENERATE_HTML_REPORT" "$GENERATE_SUBSYSTEM_STATS" "$WEIGHT_KERNEL" "$WEIGHT_LLVM" "$WEIGHT_SCHBENCH" "$WEIGHT_DESKTOP" "$WEIGHT_GAMING" "$RELEASE_BALANCED_WEIGHTS" "$VMLINUX" "$KERNEL_VARIANT" "$KERNEL_ROOT" "$BUILD_ROOT" "$LLVM_DIR" "$TC_BUILD_DIR" "$DISABLE_IDLE_POLLING"
 fi
 if active desktop; then echo "Desktop backend: $DESKTOP_BACKEND"; fi
 if active desktop && [[ -f $DESKTOP_SCRIPT ]] && grep -q ENABLE_VULKAN "$DESKTOP_SCRIPT"; then
  passed 'KDE Plasma (Wayland) session'
 fi
 [[ $DISABLE_IDLE_POLLING == true || $DISABLE_IDLE_POLLING == false ]] || die "DISABLE_IDLE_POLLING must be true or false"
 for c in perf python3 readelf sudo sysctl; do command -v "$c" >/dev/null || die "Missing $c"; done
 python3 -c "import dbus" >/dev/null 2>&1 || die "Missing python-dbus (required for run inhibition)"
 passed "Recording tools and Python D-Bus bindings"
 check_kernel "$1"
 passed "Running kernel matches the image and contains debug information"
 [[ -x $LLVM_DIR/bin/llvm-profgen && -x $LLVM_DIR/bin/llvm-profdata ]] || die 'Missing LLVM tools'
 passed "LLVM profile conversion and merging tools"
 if active kernel; then
  command -v makepkg >/dev/null && [[ -x /usr/bin/time && -f $KERNEL_ROOT/$KERNEL_VARIANT/PKGBUILD ]] || die 'Missing kernel build requirements'
  space "$BUILD_ROOT" "$MIN_TMP_GIB"
  passed "Kernel build requirements and build space"
 fi
 if active llvm; then
  [[ -x $TC_BUILD_DIR/build-llvm.py ]] || die 'Missing tc-build'
  [[ $(realpath -m "$LLVM_BENCH_DIR") != $(realpath -m "$LLVM_DIR") ]] || die 'Benchmark install overlaps active LLVM'
  passed 'LLVM build paths and tc-build'
 fi
 if active schbench; then schpath=$(schbench_path) || die 'Missing schbench. Open Manage dependencies.'; passed "Scheduler workload ($schpath)"; fi
 if active desktop; then
  [[ -f $DESKTOP_SCRIPT ]] || die 'Missing desktop script'
  if [[ $DESKTOP_BACKEND == portable ]]; then
   case $DESKTOP_IO_DIAGNOSTICS in true|false) ;; *) die 'Invalid DESKTOP_IO_DIAGNOSTICS';; esac
   [[ $DESKTOP_ENABLE_BRAVE == true ]] || die 'Portable requires a browser. Set DESKTOP_ENABLE_BRAVE=true'
   DESKTOP_BROWSER=$(DESKTOP_BROWSER="$DESKTOP_BROWSER" BRAVE_BIN="" python3 -I "$BASE/scripts/dependencies.py" _browser)
   portable_action check
   passed 'Portable desktop ready'
  elif grep -q ENABLE_VULKAN "$DESKTOP_SCRIPT"; then desktop_check; passed "Desktop dataset and required tools"; else passed "Custom desktop script present (dependencies unchecked)"; fi
 fi
 if active gaming; then
  if mixed; then
   echo "Gaming plan: Xonotic ${GAMING_DURATION}s + UE5 $UE5_RUNS runs at $UE5_SIZE $UE5_DISPLAY (~$((UE5_RUNS*120))s, $UE5_WEIGHT% of gaming)"
   if [[ ! -s ${RUN:-/nonexistent}/perf/perf-ue5.data ]]; then
    [[ $(ue5_status) == "$UE5_SIZE" ]] || die 'UE5 test needed. Run ./autofdo.sh test-ue5 with the saved settings.'
   fi
  else
   echo "Gaming plan: Xonotic only, ${GAMING_DURATION}s"
  fi
  gaming_workload check; passed "Gaming workload requirements"
 fi
 space "$BASE" "$MIN_FREE_GIB"
 passed "Run directory has at least $MIN_FREE_GIB GiB free"
 echo 'Preflight passed (privileged branch-stack test runs before recording).'
}
if [[ $cmd == check ]]; then check "$VMLINUX"; exit; fi
new_run(){
 check "$VMLINUX"
 RUN=$(mktemp -d "$BASE/runs/$(uname -r)_$(date +%Y%m%d-%H%M%S).XXXXXX")
 mkdir "$RUN"/{perf,profiles,analysis,logs}
 # Store resolved values rather than re-evaluating the current preset later.
 local k
 BRAVE_BIN=${BRAVE_BIN:-}
 if [[ $DESKTOP_BACKEND != portable ]] && [[ $DESKTOP_ENABLE_BRAVE != true || ${ENABLE_HEAVY_APPLICATIONS:-true} != true || ${ENABLE_APPLICATIONS:-true} != true ]]; then
  DESKTOP_BROWSER=disabled
 fi
 local extra=(DESKTOP_BACKEND)
 if [[ $DESKTOP_BACKEND == portable ]]; then extra+=(DESKTOP_PORTABLE_ROOT DESKTOP_IO_DIAGNOSTICS DESKTOP_PORTABLE_MEDIA); fi
 for k in "${extra[@]}" BRAVE_BIN DESKTOP_BROWSER GAMING_PLAN GAMING_MODE UE5_DISPLAY UE5_TEST_FPS UE5_DIR UE5_RUNS UE5_WEIGHT UE5_SIZE UE5_RESOLUTION UE5_TIMEOUT PERIOD_UE5 DESKTOP_KWIN_MODE DESKTOP_INPUT_BACKEND SCROLL_TARGET_BRAVE SCROLL_TARGET_DOLPHIN SCROLL_TARGET_KATE SCROLL_TARGET_WRITER SCROLL_TARGET_DRAW SCROLL_TARGET_SMARTGIT GAMING_SCRIPT GAMING_DURATION PERIOD_GAMING WEIGHT_GAMING XONOTIC_RESOLUTION XONOTIC_FULLSCREEN XONOTIC_FPS XONOTIC_QUALITY XONOTIC_BOTS XONOTIC_MATCH_MINUTES XONOTIC_SPECTATE_DELAY XONOTIC_MAPS KERNEL_ROOT KERNEL_VARIANT EXPECTED_KERNEL_SUFFIX BUILD_ROOT TC_BUILD_DIR LLVM_DIR LLVM_BENCH_DIR VMLINUX DESKTOP_SCRIPT DESKTOP_DURATION PERIOD_KERNEL PERIOD_LLVM PERIOD_SCHBENCH PERIOD_DESKTOP WEIGHT_KERNEL WEIGHT_LLVM WEIGHT_SCHBENCH WEIGHT_DESKTOP MIN_FREE_GIB MIN_TMP_GIB SCHBENCH_ARGS DESKTOP_ENABLE_SMARTGIT DESKTOP_ENABLE_BRAVE DESKTOP_ENABLE_WRITER DESKTOP_ENABLE_DRAW DESKTOP_ENABLE_NETWORK DESKTOP_ENABLE_MEDIA DESKTOP_ENABLE_PERSISTENT DESKTOP_MEDIA_SECONDS DESKTOP_MEDIA_HWDEC DESKTOP_ENABLE_VULKAN DESKTOP_ENABLE_OPENGL DESKTOP_VULKAN_SECONDS DESKTOP_OPENGL_SECONDS DESKTOP_GPU_RESOLUTION PERF_EVENT PERF_EVENT_OPTION PRESET RELEASE_BALANCED_WEIGHTS DISABLE_IDLE_POLLING; do
  printf '%s=%q\n' "$k" "${!k}"
 done > "$RUN/config.conf";
 if [[ $PRESET != default ]]; then cp -- "$BASE/presets/$PRESET.conf" "$RUN/preset.conf"; fi; cp --reflink=auto "$VMLINUX" "$RUN/vmlinux.unstripped"
 if active gaming; then cp -- "$GAMING_SCRIPT" "$RUN/gaming-workload.sh"; fi
 if mixed; then cp -- "$BASE/workloads/ue5.py" "$RUN/ue5.py"; fi
 if active desktop && [[ $DESKTOP_BACKEND == portable ]]; then
  mkdir "$RUN/portable"
  cp -r "$BASE"/workloads/portable/{*.py,browser.js,tasks.sh,documents} "$RUN/portable/"
 fi
 if active desktop; then cp -- "$DESKTOP_SCRIPT" "$RUN/desktop-workload.sh"; fi
 { echo "hC AutoFDO v$VERSION"; uname -a; date -Is; lscpu; free -h; findmnt -T "$BASE"; findmnt -T "$HOME"; findmnt -T "$BUILD_ROOT" || :; printf "Desktop: %s / %s\n" "${XDG_CURRENT_DESKTOP:-unknown}" "${XDG_SESSION_TYPE:-unknown}"; sysctl kernel.perf_event_max_sample_rate kernel.perf_cpu_time_max_percent || :; command -v lspci >/dev/null && lspci -nnk || :; id_file "$RUN/vmlinux.unstripped"; "$LLVM_DIR/bin/llvm-profgen" --version; perf --version; if active llvm; then git -C "$TC_BUILD_DIR" rev-parse HEAD || :; fi; if active kernel; then git -C "$KERNEL_ROOT" rev-parse HEAD || :; fi; } > "$RUN/metadata.txt"
 if active desktop; then printf 'Desktop browser: %s\n' "$DESKTOP_BROWSER" >> "$RUN/metadata.txt"; fi
 if [[ $cmd == all && -n ${HC_TUI_RESULT:-} ]]; then
  (set -C; printf '%s' "$RUN" > "$HC_TUI_RESULT")
  unset HC_TUI_RESULT
 fi
 echo "Run: $RUN"
}
load_run(){ RUN=$(realpath -- "$1"); [[ $RUN == "$BASE/runs/"* && -f $RUN/config.conf && -f $RUN/vmlinux.unstripped ]] || die 'Invalid run directory'; SCHBENCH_ARGS="-m 2 -t 16 -F 1024 -n 2 -s 2000 -r 90"; DESKTOP_ENABLE_VULKAN=true; DESKTOP_ENABLE_OPENGL=true; DESKTOP_VULKAN_SECONDS=40; DESKTOP_OPENGL_SECONDS=40; DESKTOP_GPU_RESOLUTION=1280x720; DESKTOP_ENABLE_SMARTGIT=true; DESKTOP_ENABLE_BRAVE=true; DESKTOP_ENABLE_WRITER=true; DESKTOP_ENABLE_DRAW=true; PERF_EVENT=RETIRED_TAKEN_BRANCH_INSTRUCTIONS:k; PERF_EVENT_OPTION=--pfm-events; PRESET=default; RELEASE_BALANCED_WEIGHTS=; WEIGHT_GAMING=0; DISABLE_IDLE_POLLING=false; DESKTOP_BROWSER=brave; DESKTOP_BACKEND=plasma; source "$RUN/config.conf"; if [[ $cmd == convert || $cmd == analyze || $cmd == profile-stats || $cmd == subsystems || $cmd == merge ]]; then LLVM_DIR=${AUTOFDO_CONVERT_LLVM_DIR:-$LLVM_DIR}; fi; select_names; }
case $cmd in
 all) new_run;;
 record) n=${1:-}; [[ " ${ALL_NAMES[*]} " == *" $n "* && -n $n ]] || die 'Unknown workload'; if [[ $# == 2 ]]; then load_run "$2"; else new_run; fi; active "$n" || die "Workload disabled: $n";;
 resume|convert|analyze|profile-stats|subsystems|merge) load_run "${1:?Run directory required}";;
 *) die 'Unknown command';;
esac
DESKTOP_SCRIPT="$RUN/desktop-workload.sh"
GAMING_SCRIPT="$RUN/gaming-workload.sh"
MERGE_LABEL=$PRESET
case $PRESET in default|desktop|laptop|dirk) MERGE_LABEL=;; development-release) MERGE_LABEL=development;; esac
if [[ $cmd == merge && -n $requested_preset ]]; then
 [[ $requested_preset != development-release ]] || die "Use development or balanced for a manual merge"
 saved_llvm=$LLVM_DIR; apply_preset "$requested_preset"; LLVM_DIR=$saved_llvm; select_names; MERGE_LABEL=$requested_preset
fi
# Re-enter through the inhibitor only if this resume still needs perf.
# Recheck under the project lock in the child before doing any work.
pending=()
if [[ $cmd == record && $# == 2 && ${HC_AUTOFDO_INHIBITED:-0} != 1 ]]; then
 if [[ $n == desktop ]]; then desktop_session_check; fi
 exec 9>&-
 exec python3 "$BASE/scripts/inhibit.py" "$BASE/autofdo.sh" "${original_args[@]}"
fi
if [[ $cmd == all || $cmd == resume ]]; then
 for n in "${RECORD_ORDER[@]}"; do
  active "$n" || continue
  if [[ $cmd == all ]] || needs_record "$n"; then pending+=("$n"); fi
 done
fi
if [[ $cmd == resume ]]; then
 if [[ " ${pending[*]} " == *" desktop "* ]]; then desktop_session_check; fi
 if (( ${#pending[@]} )) && [[ ${HC_AUTOFDO_INHIBITED:-0} != 1 ]]; then
  exec 9>&-
  exec python3 "$BASE/scripts/inhibit.py" "$BASE/autofdo.sh" resume "$RUN"
 fi
fi
exec > >(tee -a "$RUN/logs/session.log") 2>&1
restore(){
 local rc=$?
 trap - EXIT
 trap '' INT TERM HUP
 poll_restore || rc=1
 if [[ -n ${keeper:-} ]]; then kill "$keeper" 2>/dev/null || :; fi
 if [[ ${PERMS:-0} == 1 ]]; then
  sudo -n sysctl -w "kernel.kptr_restrict=$OLD_KPTR" "kernel.perf_event_paranoid=$OLD_PERF" ||
   echo "WARNING: restore manually: sudo sysctl -w kernel.kptr_restrict=$OLD_KPTR kernel.perf_event_paranoid=$OLD_PERF" >&2
 fi
 exit "$rc"
}
trap restore EXIT; trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP
permissions(){
 sudo -v; OLD_KPTR=$(sysctl -n kernel.kptr_restrict); OLD_PERF=$(sysctl -n kernel.perf_event_paranoid); PERMS=1
 sudo sysctl -w kernel.kptr_restrict=0 kernel.perf_event_paranoid=0
 local probe; probe=$(mktemp "$RUN/perf/.probe.XXXXXX")
 if ! perf record "$PERF_EVENT_OPTION" "$PERF_EVENT" -a -N -b -c 50009 -o "$probe" -- sleep 0.2; then rm -f "$probe"; die 'Branch-stack recording test failed'; fi
 rm -f "$probe"
}
stats_one(){
 local n=$1
 if [[ -s $RUN/logs/perf-stats-$n.txt && ! $RUN/perf/perf-$n.data -nt $RUN/logs/perf-stats-$n.txt ]]; then :
 elif ! LC_ALL=C perf report --stdio --stats -i "$RUN/perf/perf-$n.data" > "$RUN/logs/perf-stats-$n.txt.partial" 2> "$RUN/logs/perf-stats-$n.stderr"; then
  echo "WARNING: perf statistics failed for $n" >&2; return 0
 else
 mv "$RUN/logs/perf-stats-$n.txt.partial" "$RUN/logs/perf-stats-$n.txt"
 fi
 python3 "$BASE/scripts/perf-stats.py" "$RUN/logs/perf-stats-$n.txt" "$PERF_EVENT" "$n" | tee "$RUN/analysis/perf-stats-$n.txt"
}
record_one(){
 local n=$1
 needs_record "$n" || die 'Recording already exists; use a new run for replacement'
 if [[ $n == desktop ]]; then
  python3 "$BASE/scripts/desktop_context.py" "$RUN" before "${DESKTOP_PORTABLE_ROOT:-${WORKDIR:-$HOME/.local/share/hc-desktop-workload}}" || echo 'WARNING: Desktop context unavailable'
 fi
 # Read the boot clock outside perf. A timing failure must not invalidate a recording.
 poll_prepare "$n"
 local started= ended=
 read -r started _ < /proc/uptime || started=
 if [[ ! -s $RUN/perf/perf-$n.data ]]; then
  record_workload "$n" 2>&1 | tee "$RUN/logs/record-$n.log"
 fi
 if [[ $n == gaming ]] && mixed && [[ ! -s $RUN/perf/perf-ue5.data ]]; then
  record_ue5 2>&1 | tee -a "$RUN/logs/record-ue5.log"
 fi
 read -r ended _ < /proc/uptime || ended=
 poll_restore || die "POLL restoration failed. Check logs/poll-$n.txt"
 if [[ -n $started && -n $ended ]]; then
  python3 "$BASE/scripts/build_history.py" "$RUN" "$n" "$started" "$ended" || echo "WARNING: Timing unavailable for $n" >&2
 fi
 if [[ $n == desktop ]]; then
  python3 "$BASE/scripts/desktop_context.py" "$RUN" after || echo 'WARNING: Desktop counters unavailable'
 fi
 if [[ $n == gaming ]]; then gaming_stats; else stats_one "$n"; fi
}
convert_one(){ local n=$1 dest=${2:-$1}; [[ -s $RUN/perf/perf-$n.data ]] || die "Missing recording $n"; local bid; bid=$(id_file "$RUN/vmlinux.unstripped"); perf buildid-list -i "$RUN/perf/perf-$n.data" > "$RUN/logs/buildid-$n.txt" 2> >(tee "$RUN/logs/buildid-$n.stderr" >&2); grep -iE "^$bid[[:space:]]" "$RUN/logs/buildid-$n.txt" >/dev/null || die "Recording $n lacks matching build ID"; "$LLVM_DIR/bin/llvm-profgen" --kernel --binary="$RUN/vmlinux.unstripped" --perfdata="$RUN/perf/perf-$n.data" --output="$RUN/profiles/$dest.afdo.partial" --format=extbinary --show-detailed-warning --time-profgen 2>&1 | tee "$RUN/logs/convert-$n.log"; [[ -s $RUN/profiles/$dest.afdo.partial ]]; mv "$RUN/profiles/$dest.afdo.partial" "$RUN/profiles/$dest.afdo"; }
analysis(){
 python3 "$BASE/scripts/merge.py" "$cmd" "$RUN" "$LLVM_DIR/bin/llvm-profdata" "$@"
}
merge(){
 analysis "$WEIGHT_KERNEL" "$WEIGHT_LLVM" "$WEIGHT_SCHBENCH" "$WEIGHT_DESKTOP" "$WEIGHT_GAMING" "$MERGE_LABEL"
}
if [[ $cmd == record ]]; then pending=("$n"); fi
if (( ${#pending[@]} )); then
 saved_names=("${NAMES[@]}")
 NAMES=("${pending[@]}")
 if active desktop; then desktop_session_check; fi
 check "$RUN/vmlinux.unstripped"
 permissions
 (
  trap 'kill "${timer:-}" 2>/dev/null || :; exit 0' TERM
  while true; do
   sleep 45 & timer=$!
   wait "$timer" || exit
   unset timer
   sudo -n -v || exit
  done
 ) 9>&- >/dev/null 2>&1 & keeper=$!
 for n in "${pending[@]}"; do record_one "$n"; done
 kill "$keeper" 2>/dev/null || :
 unset keeper
 sudo -n sysctl -w "kernel.kptr_restrict=$OLD_KPTR" "kernel.perf_event_paranoid=$OLD_PERF"
 PERMS=0
 NAMES=("${saved_names[@]}")
elif [[ $cmd == resume ]]; then
 echo "All recordings present. Skipping recording preflight and permissions."
fi
case $cmd in
 all|resume|convert)
  for n in "${NAMES[@]}"; do
   if [[ $n == gaming ]] && mixed; then
    for game in xonotic ue5; do
     raw=$game; if [[ $game == xonotic ]]; then raw=gaming; fi
     if [[ $cmd != resume || ! -s $RUN/profiles/$game.afdo || $RUN/perf/perf-$raw.data -nt $RUN/profiles/$game.afdo ]]; then
      convert_one "$raw" "$game"
     fi
    done
    python3 "$BASE/scripts/game_mix.py" merge "$RUN" "$LLVM_DIR/bin/llvm-profdata" "$UE5_WEIGHT"
    if [[ $cmd != convert ]]; then gaming_stats; fi
    continue
   fi
   if [[ $cmd != resume || ! -s $RUN/profiles/$n.afdo || $RUN/perf/perf-$n.data -nt $RUN/profiles/$n.afdo ]]; then
    convert_one "$n"
   fi
   if [[ $cmd != convert && ( ! -s $RUN/analysis/perf-stats-$n.txt || $RUN/perf/perf-$n.data -nt $RUN/analysis/perf-stats-$n.txt ) ]]; then stats_one "$n"; fi
  done;;
 analyze)
  for n in "${NAMES[@]}"; do if [[ $n == gaming ]]; then gaming_stats; else stats_one "$n"; fi; done
  analysis "${NAMES[@]}";;
 profile-stats) analysis;;
esac
case $cmd in
 all|resume|merge)
  merge
  # A manual preset override has already replaced PRESET above.
  if [[ $PRESET == development-release ]]; then
   read -r WEIGHT_KERNEL WEIGHT_LLVM WEIGHT_SCHBENCH WEIGHT_DESKTOP WEIGHT_GAMING <<< "$RELEASE_BALANCED_WEIGHTS"
   WEIGHT_GAMING=${WEIGHT_GAMING:-0}
   select_names
   MERGE_LABEL=balanced
   merge
  fi;;
esac
case $cmd in
 subsystems) python3 "$BASE/scripts/subsystems.py" "$RUN" --llvm-dir "$LLVM_DIR";;
 all|resume|merge|analyze|profile-stats)
  if [[ ${GENERATE_SUBSYSTEM_STATS:-true} == true ]]; then
   python3 "$BASE/scripts/subsystems.py" "$RUN" --llvm-dir "$LLVM_DIR" || echo 'WARNING: Subsystem analysis failed; profiles are unchanged.' >&2
  fi;;
esac
case $cmd in
 all|resume|merge|analyze|profile-stats|subsystems)
  if [[ ${GENERATE_HTML_REPORT:-true} == true ]]; then
   python3 "$BASE/scripts/html_report.py" "$RUN" || echo "WARNING: HTML report failed; analysis unchanged." >&2
  fi;;
esac
echo "Finished: $RUN"

#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
set -Eeuo pipefail
BASE=$(cd -- "$(dirname -- "$0")" && pwd)
if [[ ${1:-} == tui || ( $# == 0 && -t 0 && -t 1 ) ]]; then
 [[ $# -le 1 ]] || { echo 'Usage: autofdo.sh tui' >&2; exit 1; }
 [[ $EUID != 0 ]] || { echo 'Run as normal user.' >&2; exit 1; }
 exec python3 "$BASE/scripts/tui.py"
fi
if [[ ${1:-} == report ]]; then
 shift
 exec python3 "$BASE/scripts/html_report.py" "$@"
fi
if [[ ${1:-} == compare || ${1:-} == multi-compare ]]; then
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
ALL_NAMES=(kernel llvm schbench desktop gaming)
NAMES=()
SCHBENCH_ARGS="-m 2 -t 16 -F 1024 -n 2 -s 2000 -r 270"
DESKTOP_ENABLE_SMARTGIT=true
DESKTOP_ENABLE_BRAVE=true
DESKTOP_ENABLE_WRITER=true
DESKTOP_ENABLE_DRAW=true
DESKTOP_ENABLE_NETWORK=true
DESKTOP_ENABLE_MEDIA=true
DESKTOP_ENABLE_PERSISTENT=true
DESKTOP_MEDIA_SECONDS=20
DESKTOP_MEDIA_HWDEC=auto-safe
DESKTOP_ENABLE_VULKAN=true
DESKTOP_ENABLE_OPENGL=true
DESKTOP_VULKAN_SECONDS=40
DESKTOP_OPENGL_SECONDS=40
DESKTOP_GPU_RESOLUTION=1280x720
PRESET=default
RELEASE_BALANCED_WEIGHTS=
PERF_EVENT=RETIRED_TAKEN_BRANCH_INSTRUCTIONS:k
PERF_EVENT_OPTION=--pfm-events
die(){ echo "ERROR: $*" >&2; exit 1; }
[[ $EUID != 0 ]] || die 'Run as normal user.'
# Wrap only recording workflows; the TUI itself and analysis-only commands stay uninhibited.
case ${1:-} in
 all|resume|record)
  if [[ ${HC_AUTOFDO_INHIBITED:-0} != 1 ]]; then
   exec python3 "$BASE/scripts/inhibit.py" "$BASE/autofdo.sh" "$@"
  fi;;
esac
mkdir -p "$BASE/runs"
exec 9>"$BASE/.lock"; flock -n 9 || die 'Another run is active.'
source "$BASE/defaults.conf"
[[ ! -f $BASE/config.conf ]] || source "$BASE/config.conf"
cmd=${1:-help}; shift || :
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
if [[ $cmd == all || $cmd == check || ( $cmd == record && $# == 1 ) ]]; then
 apply_preset "${requested_preset:-balanced}"
 if [[ $PRESET == development-release ]]; then
  RELEASE_BALANCED_WEIGHTS=$(source "$BASE/presets/balanced.conf"; echo "$WEIGHT_KERNEL $WEIGHT_LLVM $WEIGHT_SCHBENCH $WEIGHT_DESKTOP $WEIGHT_GAMING")
 fi
 resolve_settings
 select_names
elif [[ -n $requested_preset && $cmd != merge ]]; then die 'Preset override only for new runs, check or merge'; fi
case $cmd in help|-h|--help) echo 'Usage: autofdo.sh [tui] | report RUN_OR_COMPARISON [--redact] [--output FILE] | check | all | resume RUN | record WORKLOAD [RUN] | convert RUN | analyze RUN | profile-stats RUN | subsystems RUN | compare RUN_A RUN_B --output DIR [--preset NAME] | multi-compare RUN RUN [RUN ...] --output DIR [--preset NAME] [--min-weight PCT] | merge RUN [--preset NAME] (new runs/check also accept --preset NAME; default balanced; development-release creates two profiles)'; exit;; esac
id_file(){ readelf -n "$1" | awk '/Build ID:/ {print $3}'; }
check_kernel(){
 [[ -z $EXPECTED_KERNEL_SUFFIX || $(uname -r) == *"$EXPECTED_KERNEL_SUFFIX" ]] || die "Wrong kernel: $(uname -r)"
 [[ -s $1 ]] || die "Missing $1"
 local a b; a=$(python3 "$BASE/scripts/buildid.py"); b=$(id_file "$1"); [[ -n $a && $a == "$b" ]] || die "Build ID mismatch: $a / $b"
 readelf -SW "$1" | grep -E '\.(debug_info|zdebug_info)[[:space:]]' >/dev/null || die 'No DWARF debug info'
 echo "Kernel build ID: $a"
}
space(){ local avail; avail=$(df -Pk "$1" | awk 'END{print $4}'); (( avail >= $2*1024*1024 )) || die "Insufficient space: $1 (need $2 GiB)"; }
check(){
 for c in perf python3 readelf sudo sysctl; do command -v "$c" >/dev/null || die "Missing $c"; done
 python3 -c "import dbus" >/dev/null 2>&1 || die "Missing python-dbus (required for run inhibition)"
 check_kernel "$1"
 [[ -x $LLVM_DIR/bin/llvm-profgen && -x $LLVM_DIR/bin/llvm-profdata ]] || die 'Missing LLVM tools'
 if active kernel; then
  command -v makepkg >/dev/null && [[ -x /usr/bin/time && -f $KERNEL_ROOT/$KERNEL_VARIANT/PKGBUILD ]] || die 'Missing kernel build requirements'
  space "$BUILD_ROOT" "$MIN_TMP_GIB"
 fi
 if active llvm; then
  [[ -x $TC_BUILD_DIR/build-llvm.py ]] || die 'Missing tc-build'
  [[ $(realpath -m "$LLVM_BENCH_DIR") != $(realpath -m "$LLVM_DIR") ]] || die 'Benchmark install overlaps active LLVM'
 fi
 if active schbench; then command -v schbench >/dev/null || die 'Missing schbench'; fi
 if active desktop; then [[ -f $DESKTOP_SCRIPT ]] || die 'Missing desktop script'; if [[ $DESKTOP_SCRIPT == */desktop-workload-v0.6.sh || $DESKTOP_SCRIPT == */desktop-workload-v0.7.sh || $DESKTOP_SCRIPT == */desktop-workload-v0.8.sh || $DESKTOP_SCRIPT == */desktop-workload-v0.9.sh || $DESKTOP_SCRIPT == "${RUN:-}/desktop-workload.sh" && $(grep -c ENABLE_VULKAN "$DESKTOP_SCRIPT") -gt 0 ]]; then desktop_check; fi; fi
 if active gaming; then gaming_workload check; fi
 space "$BASE" "$MIN_FREE_GIB"
 echo 'Preflight passed (privileged branch-stack test runs before recording).'
}
if [[ $cmd == check ]]; then check "$VMLINUX"; exit; fi
new_run(){
 check "$VMLINUX"
 RUN=$(mktemp -d "$BASE/runs/$(uname -r)_$(date +%Y%m%d-%H%M%S).XXXXXX")
 mkdir "$RUN"/{perf,profiles,analysis,logs}
 # Store resolved values rather than re-evaluating the current preset later.
 local k
 for k in SCROLL_TARGET_BRAVE SCROLL_TARGET_DOLPHIN SCROLL_TARGET_KATE SCROLL_TARGET_WRITER SCROLL_TARGET_DRAW SCROLL_TARGET_SMARTGIT GAMING_SCRIPT GAMING_DURATION PERIOD_GAMING WEIGHT_GAMING XONOTIC_RESOLUTION XONOTIC_FULLSCREEN XONOTIC_FPS XONOTIC_QUALITY XONOTIC_BOTS XONOTIC_MATCH_MINUTES XONOTIC_SPECTATE_DELAY XONOTIC_MAPS KERNEL_ROOT KERNEL_VARIANT EXPECTED_KERNEL_SUFFIX BUILD_ROOT TC_BUILD_DIR LLVM_DIR LLVM_BENCH_DIR VMLINUX DESKTOP_SCRIPT DESKTOP_DURATION PERIOD_KERNEL PERIOD_LLVM PERIOD_SCHBENCH PERIOD_DESKTOP WEIGHT_KERNEL WEIGHT_LLVM WEIGHT_SCHBENCH WEIGHT_DESKTOP MIN_FREE_GIB MIN_TMP_GIB SCHBENCH_ARGS DESKTOP_ENABLE_SMARTGIT DESKTOP_ENABLE_BRAVE DESKTOP_ENABLE_WRITER DESKTOP_ENABLE_DRAW DESKTOP_ENABLE_NETWORK DESKTOP_ENABLE_MEDIA DESKTOP_ENABLE_PERSISTENT DESKTOP_MEDIA_SECONDS DESKTOP_MEDIA_HWDEC DESKTOP_ENABLE_VULKAN DESKTOP_ENABLE_OPENGL DESKTOP_VULKAN_SECONDS DESKTOP_OPENGL_SECONDS DESKTOP_GPU_RESOLUTION PERF_EVENT PERF_EVENT_OPTION PRESET RELEASE_BALANCED_WEIGHTS; do
  printf '%s=%q\n' "$k" "${!k}"
 done > "$RUN/config.conf";
 if [[ $PRESET != default ]]; then cp -- "$BASE/presets/$PRESET.conf" "$RUN/preset.conf"; fi; cp --reflink=auto "$VMLINUX" "$RUN/vmlinux.unstripped"
 if active gaming; then cp -- "$GAMING_SCRIPT" "$RUN/gaming-workload.sh"; fi
 if active desktop; then cp -- "$DESKTOP_SCRIPT" "$RUN/desktop-workload.sh"; fi
 { echo "hC AutoFDO v1.2.4"; uname -a; date -Is; lscpu; free -h; findmnt -T "$BASE"; findmnt -T "$HOME"; findmnt -T "$BUILD_ROOT" || :; printf "Desktop: %s / %s\n" "${XDG_CURRENT_DESKTOP:-unknown}" "${XDG_SESSION_TYPE:-unknown}"; sysctl kernel.perf_event_max_sample_rate kernel.perf_cpu_time_max_percent || :; command -v lspci >/dev/null && lspci -nnk || :; id_file "$RUN/vmlinux.unstripped"; "$LLVM_DIR/bin/llvm-profgen" --version; perf --version; if active llvm; then git -C "$TC_BUILD_DIR" rev-parse HEAD || :; fi; if active kernel; then git -C "$KERNEL_ROOT" rev-parse HEAD || :; fi; } > "$RUN/metadata.txt"
 echo "Run: $RUN"
}
load_run(){ RUN=$(realpath -- "$1"); [[ $RUN == "$BASE/runs/"* && -f $RUN/config.conf && -f $RUN/vmlinux.unstripped ]] || die 'Invalid run directory'; SCHBENCH_ARGS="-m 2 -t 16 -F 1024 -n 2 -s 2000 -r 90"; DESKTOP_ENABLE_VULKAN=true; DESKTOP_ENABLE_OPENGL=true; DESKTOP_VULKAN_SECONDS=40; DESKTOP_OPENGL_SECONDS=40; DESKTOP_GPU_RESOLUTION=1280x720; DESKTOP_ENABLE_SMARTGIT=true; DESKTOP_ENABLE_BRAVE=true; DESKTOP_ENABLE_WRITER=true; DESKTOP_ENABLE_DRAW=true; PERF_EVENT=RETIRED_TAKEN_BRANCH_INSTRUCTIONS:k; PERF_EVENT_OPTION=--pfm-events; PRESET=default; RELEASE_BALANCED_WEIGHTS=; WEIGHT_GAMING=0; source "$RUN/config.conf"; if [[ $cmd == convert || $cmd == analyze || $cmd == profile-stats || $cmd == subsystems || $cmd == merge ]]; then LLVM_DIR=${AUTOFDO_CONVERT_LLVM_DIR:-$LLVM_DIR}; fi; select_names; }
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
exec > >(tee -a "$RUN/logs/session.log") 2>&1
restore(){ local rc=$?; trap - EXIT; if [[ -n ${keeper:-} ]]; then kill "$keeper" 2>/dev/null || :; fi; if [[ ${PERMS:-0} == 1 ]]; then sudo -n sysctl -w "kernel.kptr_restrict=$OLD_KPTR" "kernel.perf_event_paranoid=$OLD_PERF" || echo "WARNING: restore manually: sudo sysctl -w kernel.kptr_restrict=$OLD_KPTR kernel.perf_event_paranoid=$OLD_PERF" >&2; fi; exit "$rc"; }
trap restore EXIT; trap 'exit 130' INT; trap 'exit 143' TERM
permissions(){
 sudo -v; OLD_KPTR=$(sysctl -n kernel.kptr_restrict); OLD_PERF=$(sysctl -n kernel.perf_event_paranoid); PERMS=1
 sudo sysctl -w kernel.kptr_restrict=0 kernel.perf_event_paranoid=0
 local probe; probe=$(mktemp "$RUN/perf/.probe.XXXXXX")
 if ! perf record "$PERF_EVENT_OPTION" "$PERF_EVENT" -a -N -b -c 50009 -o "$probe" -- sleep 0.2; then rm -f "$probe"; die 'Branch-stack recording test failed'; fi
 rm -f "$probe"
}
stats_one(){
 local n=$1
 if [[ -s $RUN/logs/perf-stats-$n.txt ]]; then :
 elif ! LC_ALL=C perf report --stdio --stats -i "$RUN/perf/perf-$n.data" > "$RUN/logs/perf-stats-$n.txt.partial" 2> "$RUN/logs/perf-stats-$n.stderr"; then
  echo "WARNING: perf statistics failed for $n" >&2; return 0
 else
 mv "$RUN/logs/perf-stats-$n.txt.partial" "$RUN/logs/perf-stats-$n.txt"
 fi
 python3 "$BASE/scripts/perf-stats.py" "$RUN/logs/perf-stats-$n.txt" "$PERF_EVENT" "$n" | tee "$RUN/analysis/perf-stats-$n.txt"
}
record_one(){ local n=$1; [[ ! -e $RUN/perf/perf-$n.data ]] || die 'Recording already exists; use a new run for replacement'; record_workload "$n" 2>&1 | tee "$RUN/logs/record-$n.log"; stats_one "$n"; }
convert_one(){ local n=$1; [[ -s $RUN/perf/perf-$n.data ]] || die "Missing recording $n"; local bid; bid=$(id_file "$RUN/vmlinux.unstripped"); perf buildid-list -i "$RUN/perf/perf-$n.data" > "$RUN/logs/buildid-$n.txt" 2> >(tee "$RUN/logs/buildid-$n.stderr" >&2); grep -iE "^$bid[[:space:]]" "$RUN/logs/buildid-$n.txt" >/dev/null || die "Recording $n lacks matching build ID"; "$LLVM_DIR/bin/llvm-profgen" --kernel --binary="$RUN/vmlinux.unstripped" --perfdata="$RUN/perf/perf-$n.data" --output="$RUN/profiles/$n.afdo.partial" --format=extbinary --show-detailed-warning --time-profgen 2>&1 | tee "$RUN/logs/convert-$n.log"; [[ -s $RUN/profiles/$n.afdo.partial ]]; mv "$RUN/profiles/$n.afdo.partial" "$RUN/profiles/$n.afdo"; }
stats_label(){ if [[ $1 == gaming ]]; then echo gaming-workload; else echo "$1"; fi; }
analyze_one(){ local n=$1; stats_one "$n"; "$LLVM_DIR/bin/llvm-profdata" show --sample --all-functions "$RUN/profiles/$n.afdo" > "$RUN/analysis/$n.txt.partial"; mv "$RUN/analysis/$n.txt.partial" "$RUN/analysis/$n.txt"; python3 "$BASE/scripts/profile_stats.py" "$RUN/analysis/$n.txt" "$RUN/analysis/profile-stats-$(stats_label "$n")"; }
merge(){ python3 "$BASE/scripts/merge.py" "$RUN" "$LLVM_DIR/bin/llvm-profdata" "$WEIGHT_KERNEL" "$WEIGHT_LLVM" "$WEIGHT_SCHBENCH" "$WEIGHT_DESKTOP" "$WEIGHT_GAMING" "$MERGE_LABEL"; }
case $cmd in
 all|resume|record)
 if [[ $cmd == record ]]; then NAMES=("$n"); fi
 check "$RUN/vmlinux.unstripped"; permissions
 # Keep sudo timestamp alive during long builds; never prompt in background.
 (while sleep 45; do sudo -n -v || exit; done) & keeper=$!
 trap restore EXIT
 if [[ $cmd == record ]]; then record_one "$n"; else for n in "${NAMES[@]}"; do [[ -s $RUN/perf/perf-$n.data ]] || record_one "$n"; done; fi
 kill "$keeper" 2>/dev/null || :; sudo -n sysctl -w "kernel.kptr_restrict=$OLD_KPTR" "kernel.perf_event_paranoid=$OLD_PERF"; PERMS=0; trap restore EXIT
 ;;
esac
case $cmd in all|resume|convert) for n in "${NAMES[@]}"; do if [[ $cmd != resume || ! -s $RUN/profiles/$n.afdo ]]; then convert_one "$n"; fi; done;; esac
case $cmd in all|resume|analyze) for n in "${NAMES[@]}"; do analyze_one "$n"; done;; esac
case $cmd in all|resume|merge)
 merge_if_needed(){
  local suffix=${MERGE_LABEL:+-$MERGE_LABEL}
  if [[ $cmd != resume || ! -s $RUN/hC$suffix.afdo || ! -s $RUN/summary$suffix.txt ]]; then merge; fi
 }
 merge_if_needed
 if [[ $PRESET == development-release && ( $cmd == all || -z $requested_preset ) ]]; then
  read -r WEIGHT_KERNEL WEIGHT_LLVM WEIGHT_SCHBENCH WEIGHT_DESKTOP WEIGHT_GAMING <<< "$RELEASE_BALANCED_WEIGHTS"
  WEIGHT_GAMING=${WEIGHT_GAMING:-0}
  select_names; MERGE_LABEL=balanced; merge_if_needed
 fi;; esac
if [[ $cmd == profile-stats ]]; then
 found=0
 for n in "${ALL_NAMES[@]}"; do
  [[ -s $RUN/profiles/$n.afdo ]] || continue
  found=1
  "$LLVM_DIR/bin/llvm-profdata" show --sample --all-functions "$RUN/profiles/$n.afdo" > "$RUN/analysis/$n.txt.partial"
  mv "$RUN/analysis/$n.txt.partial" "$RUN/analysis/$n.txt"
  python3 "$BASE/scripts/profile_stats.py" "$RUN/analysis/$n.txt" "$RUN/analysis/profile-stats-$(stats_label "$n")"
 done
 for p in "$RUN"/hC.afdo "$RUN"/hC-*.afdo; do
  [[ -s $p ]] || continue
  found=1
  label=${p##*/}; label=${label%.afdo}; label=${label#hC}; label=${label#-}; label=${label:-merged}
  raw="$RUN/analysis/profile-$label.txt"
  "$LLVM_DIR/bin/llvm-profdata" show --sample --all-functions "$p" > "$raw.partial"
  mv "$raw.partial" "$raw"
  python3 "$BASE/scripts/profile_stats.py" "$raw" "$RUN/analysis/profile-stats-$label"
 done
 (( found )) || die "No converted profiles found"
fi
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

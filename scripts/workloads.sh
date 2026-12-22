# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
schbench_path() {
 if type -P schbench >/dev/null; then
  echo schbench
 elif [[ -f $BASE/.local/bin/schbench && -x $BASE/.local/bin/schbench ]]; then
  printf '%s\n' "$BASE/.local/bin/schbench"
 else
  return 1
 fi
}
record_workload() {
 local n=$1 period=${1^^} tmp
 period=PERIOD_$period; period=${!period}
 local out="$RUN/perf/perf-$n.data.partial"
 local -a cmd=(perf record "$PERF_EVENT_OPTION" "$PERF_EVENT" -a -N -b -c "$period" -o "$out" --)
 case $n in
 kernel)
  tmp=$(mktemp -d "$BUILD_ROOT/autofdo-build.XXXXXXXX")
  echo "Kernel build directory: $tmp"
  cp -a -- "$KERNEL_ROOT/$KERNEL_VARIANT" "$tmp/source"
  (cd "$tmp/source"; "${cmd[@]}" /usr/bin/time makepkg -sfc --skipinteg) || { echo "Failed build retained: $tmp"; return 1; }
  rm -rf -- "$tmp";;
 llvm) mkdir -p -- "$(dirname -- "$LLVM_BENCH_DIR")"; (cd "$TC_BUILD_DIR"; "${cmd[@]}" ./build-llvm.py --pgo kernel-defconfig --lto thin --install-folder "$LLVM_BENCH_DIR" --targets X86 --distribution-profile kernel);;
 schbench)
  local binary
  local -a args
  binary=$(schbench_path) || { echo 'Missing schbench. Open Manage dependencies.' >&2; return 1; }
  read -r -a args <<< "$SCHBENCH_ARGS"
  "${cmd[@]}" "$binary" "${args[@]}";;
 desktop)
  if [[ ${DESKTOP_BACKEND:-} == portable ]]; then
   portable_action run "${cmd[@]}" || return 1
  else
  local browser_bin=${BRAVE_BIN:-} browser_enabled=$DESKTOP_ENABLE_BRAVE
  if [[ ${DESKTOP_BROWSER:-} == chromium && ${browser_bin##*/} != chromium ]]; then browser_bin=chromium; fi
  if [[ ${DESKTOP_BROWSER:-} == disabled ]]; then browser_enabled=false; fi
  DESKTOP_BROWSER="${DESKTOP_BROWSER:-brave}" BRAVE_BIN="$browser_bin" DESKTOP_KWIN_MODE="$DESKTOP_KWIN_MODE" DESKTOP_INPUT_BACKEND="$DESKTOP_INPUT_BACKEND" SCROLL_TARGET_BRAVE="${SCROLL_TARGET_BRAVE:-55:60}" SCROLL_TARGET_DOLPHIN="${SCROLL_TARGET_DOLPHIN:-65:60}" SCROLL_TARGET_KATE="${SCROLL_TARGET_KATE:-60:55}" SCROLL_TARGET_WRITER="${SCROLL_TARGET_WRITER:-50:55}" SCROLL_TARGET_DRAW="${SCROLL_TARGET_DRAW:-45:55}" SCROLL_TARGET_SMARTGIT="${SCROLL_TARGET_SMARTGIT:-50:30}" ENABLE_VULKAN="$DESKTOP_ENABLE_VULKAN" ENABLE_OPENGL="$DESKTOP_ENABLE_OPENGL" VULKAN_SECONDS="$DESKTOP_VULKAN_SECONDS" OPENGL_SECONDS="$DESKTOP_OPENGL_SECONDS" GPU_RESOLUTION="$DESKTOP_GPU_RESOLUTION" ENABLE_NETWORK="$DESKTOP_ENABLE_NETWORK" ENABLE_MEDIA="$DESKTOP_ENABLE_MEDIA" ENABLE_PERSISTENT="$DESKTOP_ENABLE_PERSISTENT" MEDIA_SECONDS="$DESKTOP_MEDIA_SECONDS" MEDIA_HWDEC="$DESKTOP_MEDIA_HWDEC" ENABLE_SMARTGIT="$DESKTOP_ENABLE_SMARTGIT" ENABLE_BRAVE="$browser_enabled" ENABLE_WRITER="$DESKTOP_ENABLE_WRITER" ENABLE_DRAW="$DESKTOP_ENABLE_DRAW" DURATION="$DESKTOP_DURATION" "${cmd[@]}" bash "$DESKTOP_SCRIPT" run
  fi;;
 gaming)
  local marker="$RUN/logs/gaming-complete"
  rm -f -- "$marker"
  gaming_workload run "${cmd[@]}" || return 1
  [[ -f $marker ]] || { echo "Gaming workload did not complete" >&2; return 1; };;
 esac
 [[ -s $out ]] || return 1; mv -- "$out" "$RUN/perf/perf-$n.data"
}

# Check the session running the built-in desktop workload, not installed packages.
desktop_detect(){
 local name
 desktop=${XDG_CURRENT_DESKTOP:-}
 plasma=false
 if [[ -n $desktop ]]; then
  case ":${desktop,,}:" in *:kde:*|*:plasma:*) plasma=true;; esac
 elif [[ ${KDE_FULL_SESSION:-} == true || -n ${KDE_SESSION_VERSION:-} ]]; then
  desktop=KDE
  plasma=true
 else
  name=${XDG_SESSION_DESKTOP:-${DESKTOP_SESSION:-}}
  desktop=${name##*/}
  case ${desktop,,} in kde|plasma|plasmawayland|plasma-wayland) plasma=true;; esac
 fi
}

desktop_resolve(){
 local desktop plasma
 desktop_detect
 DESKTOP_BACKEND=${HC_DESKTOP_BACKEND:-$DESKTOP_BACKEND}
 case $DESKTOP_BACKEND in auto|portable|plasma) ;; *) die 'Set DESKTOP_BACKEND to auto, plasma or portable';; esac
 if [[ $DESKTOP_SCRIPT != "$BASE/workloads/desktop-workload-v1.2.0.sh" ]]; then
  DESKTOP_BACKEND=custom
  return
 fi
 if [[ $DESKTOP_BACKEND == auto ]]; then
  if [[ $plasma == true ]]; then DESKTOP_BACKEND=plasma; else DESKTOP_BACKEND=portable; fi
 fi
 if [[ $DESKTOP_BACKEND == portable ]]; then
  DESKTOP_SCRIPT="$BASE/workloads/portable-desktop.sh"
  DESKTOP_PORTABLE_ROOT=${WORKDIR:-$HOME/.local/share/hc-desktop-workload}
  [[ $DESKTOP_PORTABLE_ROOT == /* ]] || die 'Use an absolute WORKDIR for Portable'
  [[ $DESKTOP_DURATION =~ ^[1-9][0-9]{0,7}$ ]] || die 'Invalid DESKTOP_DURATION'
  DESKTOP_DURATION=$(( (DESKTOP_DURATION+299)/300*300 ))
  DESKTOP_INPUT_BACKEND=browser-js
  DESKTOP_KWIN_MODE=disabled
 fi
}

portable_action(){
 local action=$1
 shift
 WORKDIR="$DESKTOP_PORTABLE_ROOT" DESKTOP_BROWSER="$DESKTOP_BROWSER" DESKTOP_DURATION="$DESKTOP_DURATION" \
 DESKTOP_IO_DIAGNOSTICS="$DESKTOP_IO_DIAGNOSTICS" DESKTOP_PORTABLE_MEDIA="$DESKTOP_PORTABLE_MEDIA" \
 "$@" bash "$DESKTOP_SCRIPT" "$action"
}

desktop_session_check(){
 local desktop plasma session=${XDG_SESSION_TYPE:-}
 if [[ ${DESKTOP_BACKEND:-} == portable ]]; then
  [[ -n ${WAYLAND_DISPLAY:-} && ( -z $session || ${session,,} == wayland ) ]] || die 'Portable requires an active Wayland session.'
  return
 fi
 [[ -f $DESKTOP_SCRIPT ]] && grep -q ENABLE_VULKAN "$DESKTOP_SCRIPT" || return 0
 desktop_detect
 if [[ $plasma != true || -z ${WAYLAND_DISPLAY:-} || ( -n $session && ${session,,} != wayland ) ]]; then
  printf 'Desktop detected: %s | Session: %s | Wayland display: %s\n' "${desktop:-unknown}" "${session:-unknown}" "${WAYLAND_DISPLAY:-none}" >&2
  die 'KDE Plasma (Wayland) required. The desktop workload uses KWin to control windows. Recording has not started. Log in to Plasma (Wayland), open a terminal there and try again.'
 fi
}

# Non-invasive check for the supported v0.6 through v1.2.0 desktop workload.
desktop_check() {
 local d=${WORKDIR:-$HOME/.local/share/hc-desktop-workload} c
 local -a deps=(tar zstd rg setsid dbus-run-session flock python3)
 [[ -f $d/.hc-workload-owned && -d $d/data ]] || die 'Desktop dataset missing: run prepare-all'
 if [[ ${ENABLE_APPLICATIONS:-true} == true ]]; then
  deps+=(dolphin kate konsole)
  [[ -n ${WAYLAND_DISPLAY:-} ]] || die 'Plasma Wayland session required'
  if [[ ${ENABLE_KWIN:-true} == true ]]; then
   if grep -q '^helper_start()' "$DESKTOP_SCRIPT"; then
    case $DESKTOP_KWIN_MODE in persistent|legacy) ;; *) die "Invalid DESKTOP_KWIN_MODE";; esac
    case $DESKTOP_INPUT_BACKEND in auto|socket|cli) ;; *) die "Invalid DESKTOP_INPUT_BACKEND";; esac
    python3 -c 'from gi.repository import Gio, GLib' || die "Install python-gobject for KWin integration"
   fi
   c=$(command -v qdbus6 || command -v qdbus) || die 'Missing qdbus6'
   "$c" org.kde.KWin /Scripting >/dev/null || die 'KWin scripting unavailable'
  fi
 fi
 if [[ ${ENABLE_INPUT:-true} == true ]]; then
  deps+=(ydotool)
  if [[ ${ENABLE_KWIN:-true} == true && ${ENABLE_APPLICATIONS:-true} == true ]] && grep -q "^position_pointer()" "$DESKTOP_SCRIPT"; then
   python3 -c "import dbus; from gi.repository import GLib" || die "Install python-dbus and python-gobject for targeted input"
  fi
  pgrep -u "$UID" -x ydotoold >/dev/null || echo 'WARNING: user ydotoold not detected; verify daemon/socket access'
 fi
 if [[ ${ENABLE_HEAVY_APPLICATIONS:-true} == true ]]; then
  [[ -d $d/heavy ]] || die 'Run prepare-all first'
  if [[ $DESKTOP_ENABLE_BRAVE == true && ${ENABLE_APPLICATIONS:-true} == true && $DESKTOP_BROWSER != disabled ]]; then
   DESKTOP_BROWSER=$(DESKTOP_BROWSER="$DESKTOP_BROWSER" BRAVE_BIN="${BRAVE_BIN:-}" python3 -I "$BASE/scripts/dependencies.py" _browser) || die 'Browser check failed'
   passed "Desktop browser ($DESKTOP_BROWSER)"
   [[ -s $d/heavy/web/page0.html ]] || die 'Missing browser dataset'
  fi
  if [[ $DESKTOP_ENABLE_WRITER == true || $DESKTOP_ENABLE_DRAW == true ]]; then deps+=("${LIBREOFFICE_BIN:-libreoffice}"); fi
  [[ $DESKTOP_ENABLE_WRITER != true || -s $d/heavy/document.odt ]] || die 'Missing Writer dataset'
  [[ $DESKTOP_ENABLE_DRAW != true || -s $d/heavy/document.odg ]] || die 'Missing Draw dataset'
  if [[ $DESKTOP_ENABLE_SMARTGIT == true ]]; then deps+=("${SMARTGIT_BIN:-smartgit}"); [[ -d $d/heavy/hc-workload-smartgit ]] || die 'Missing SmartGit dataset'; fi
 fi
 [[ $DESKTOP_ENABLE_NETWORK != true ]] || deps+=(curl)
 if [[ $DESKTOP_ENABLE_MEDIA == true ]]; then deps+=("${MPV_BIN:-mpv}"); [[ -s $d/media/1080.mp4 && -s $d/media/2160.mp4 ]] || die 'Run prepare-all first'; fi
 [[ $DESKTOP_ENABLE_VULKAN != true ]] || deps+=(vkmark stdbuf)
 [[ $DESKTOP_ENABLE_OPENGL != true ]] || deps+=(glmark2-wayland stdbuf)
 for c in "${deps[@]}"; do command -v "$c" >/dev/null || die "Missing desktop command: $c"; done
}

# Pass resolved settings explicitly; do not source standalone gaming.conf.
gaming_workload() {
 local action=$1; shift
 [[ -f $GAMING_SCRIPT ]] || die 'Missing gaming script'
 local -a vars=(GAMING_CONFIG=/dev/null HC_GAMING_INTEGRATED=1 "DURATION=$GAMING_DURATION" "XONOTIC_LOG_DIR=${RUN:-$BASE}/logs" )
 local k
 for k in XONOTIC_RESOLUTION XONOTIC_FULLSCREEN XONOTIC_FPS XONOTIC_QUALITY XONOTIC_BOTS XONOTIC_MATCH_MINUTES XONOTIC_SPECTATE_DELAY XONOTIC_MAPS; do
  vars+=("$k=${!k}")
 done
 if [[ $action == check ]]; then
  env "${vars[@]}" bash "$GAMING_SCRIPT" check
 else
  env "${vars[@]}" "$@" bash -c 'bash "$1" run && touch -- "$2"' bash "$GAMING_SCRIPT" "$RUN/logs/gaming-complete"
 fi
}

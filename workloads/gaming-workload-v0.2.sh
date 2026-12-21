#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
set -Eeuo pipefail

VERSION=0.2.1
 die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
CONFIG_FILE=${GAMING_CONFIG:-$SCRIPT_DIR/gaming.conf}
keys=(DURATION XONOTIC_RESOLUTION XONOTIC_FPS XONOTIC_FULLSCREEN XONOTIC_QUALITY XONOTIC_BOTS XONOTIC_MATCH_MINUTES XONOTIC_SPECTATE_DELAY XONOTIC_MAPS XONOTIC_LOG_DIR)
load_config() {
    local key line value
    local -A overrides=()
    for key in "${keys[@]}"; do
        if [[ -v $key ]]; then overrides[$key]=${!key}; fi
    done
    DURATION=1800 XONOTIC_RESOLUTION=720p XONOTIC_FPS=60 XONOTIC_FULLSCREEN=1
    XONOTIC_QUALITY=normal XONOTIC_BOTS=8 XONOTIC_MATCH_MINUTES=5 XONOTIC_SPECTATE_DELAY=10
    XONOTIC_MAPS='afterslime darkzone glowplant stormkeep warfare xoylent'
    XONOTIC_LOG_DIR=$PWD/gaming-logs
    if [[ ${HC_GAMING_INTEGRATED:-0} == 1 ]]; then
        : # Settings supplied by the run snapshot.
    elif [[ -f $CONFIG_FILE ]]; then
        # Trusted local Bash configuration, like hC-AutoFDO.
        source "$CONFIG_FILE"
    elif [[ -n ${GAMING_CONFIG:-} ]]; then
        die "Configuration not found: $CONFIG_FILE"
    fi
    for key in "${!overrides[@]}"; do printf -v "$key" '%s' "${overrides[$key]}"; done
    case $XONOTIC_RESOLUTION in
        720p) XONOTIC_WIDTH=1280 XONOTIC_HEIGHT=720;;
        1080p) XONOTIC_WIDTH=1920 XONOTIC_HEIGHT=1080;;
        1440p) XONOTIC_WIDTH=2560 XONOTIC_HEIGHT=1440;;
        2160p) XONOTIC_WIDTH=3840 XONOTIC_HEIGHT=2160;;
        native) XONOTIC_WIDTH=1280 XONOTIC_HEIGHT=720;;
        *) [[ $XONOTIC_RESOLUTION =~ ^([1-9][0-9]{0,7})x([1-9][0-9]{0,7})$ ]] || die 'Invalid XONOTIC_RESOLUTION'
           XONOTIC_WIDTH=${BASH_REMATCH[1]} XONOTIC_HEIGHT=${BASH_REMATCH[2]};;
    esac
    XONOTIC_DESKTOPFULLSCREEN=0
    if [[ $XONOTIC_RESOLUTION == native ]]; then
        [[ $XONOTIC_FULLSCREEN == 1 ]] || die 'native requires XONOTIC_FULLSCREEN=1'
        XONOTIC_DESKTOPFULLSCREEN=1
    fi
}
show_config() {
    local key
    printf 'Configuration file: %s\n' "$CONFIG_FILE"
    for key in "${keys[@]}"; do printf '%s=%q\n' "$key" "${!key}"; done
    if [[ $XONOTIC_RESOLUTION == native ]]; then
        printf 'Requested resolution: desktop native (actual mode in engine log)\n'
    else
        printf 'Requested resolution: %sx%s\n' "$XONOTIC_WIDTH" "$XONOTIC_HEIGHT"
    fi
    printf 'Desktop fullscreen: %s\n' "$XONOTIC_DESKTOPFULLSCREEN"
}
usage() {
    cat <<'HELP'
Usage: gaming-workload-v0.2.sh {run|check|--help|--version}

Standalone Xonotic gaming workload for KDE Plasma Wayland.
Defaults < gaming.conf beside script < environment overrides.
GAMING_CONFIG selects an alternative trusted Bash config file.
Settings (defaults):
  DURATION=1800                  Total runtime in seconds
  XONOTIC_RESOLUTION=720p        720p|1080p|1440p|2160p|native|WIDTHxHEIGHT
  XONOTIC_FPS=60                  Frame rate cap (0 for unlimited)
  XONOTIC_FULLSCREEN=1           Fullscreen (0 or 1)
  XONOTIC_QUALITY=normal          omg|low|med|normal|high|ultra|ultimate
  XONOTIC_BOTS=8                  Bot count
  XONOTIC_MATCH_MINUTES=5          Match duration in minutes
  XONOTIC_SPECTATE_DELAY=10        Follow delay in seconds
  XONOTIC_MAPS='afterslime darkzone glowplant stormkeep warfare xoylent'
  XONOTIC_LOG_DIR=./gaming-logs    Persistent logs

Example: DURATION=180 XONOTIC_MATCH_MINUTES=1 ./gaming-workload-v0.2.sh run
Requires Xonotic SDL, GNU coreutils, Bash and a working Wayland session.
HELP
}
positive() { [[ $2 =~ ^[1-9][0-9]{0,7}$ ]] || die "$1 must be a positive integer"; }
check() {
    local cmd var map
    if ! command -v xonotic-sdl >/dev/null; then
        if [[ ${HC_GAMING_INTEGRATED:-0} == 1 ]] && command -v pacman >/dev/null; then
            die 'Missing xonotic-sdl. Select Install Xonotic in Guided profiling or run ./autofdo.sh install-xonotic.'
        fi
        die 'Missing xonotic-sdl. Install Xonotic and make xonotic-sdl available in PATH.'
    fi
    for cmd in timeout mktemp mkdir rm env; do
        command -v "$cmd" >/dev/null || die "Missing command: $cmd"
    done
    [[ -n ${WAYLAND_DISPLAY:-} && -n ${XDG_RUNTIME_DIR:-} ]] || die 'A Wayland session is required'
    [[ $XONOTIC_FPS == 0 ]] || positive XONOTIC_FPS "$XONOTIC_FPS"
    for var in DURATION XONOTIC_WIDTH XONOTIC_HEIGHT XONOTIC_BOTS XONOTIC_MATCH_MINUTES XONOTIC_SPECTATE_DELAY; do
        positive "$var" "${!var}"
    done
    for var in XONOTIC_FULLSCREEN XONOTIC_DESKTOPFULLSCREEN; do
        [[ ${!var} =~ ^[01]$ ]] || die "$var must be 0 or 1"
    done
    case "$XONOTIC_QUALITY" in omg|low|med|normal|high|ultra|ultimate) ;; *) die 'Invalid XONOTIC_QUALITY';; esac
    (( XONOTIC_SPECTATE_DELAY + 1 < XONOTIC_MATCH_MINUTES * 60 )) || die 'Spectate delay must fit within a match'
    [[ $XONOTIC_MAPS != *$'\n'* && $XONOTIC_MAPS != *$'\r'* ]] || die 'Map list must be a single line'
    read -r -a maps <<< "$XONOTIC_MAPS"
    ((${#maps[@]} > 0)) || die 'Empty map list'
    for map in "${maps[@]}"; do [[ $map =~ ^[a-zA-Z0-9_-]+$ ]] || die "Invalid map name: $map"; done
    printf 'Configuration and dependency checks passed.\n'
}
workdir= supervisor=
cleanup() {
    local rc=$?
    trap - EXIT
    trap '' INT TERM HUP
    if [[ -n $supervisor ]]; then
        kill -TERM "$supervisor" 2>/dev/null || true
        wait "$supervisor" 2>/dev/null || true
    fi
    if [[ -n $workdir ]]; then rm -rf -- "$workdir" || rc=1; fi
    exit "$rc"
}
run() {
    check
    mkdir -p -- "$XONOTIC_LOG_DIR"
    local log rc=0
    log=$(mktemp "$XONOTIC_LOG_DIR/xonotic.XXXXXXXX.log")
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    trap 'exit 129' HUP
    workdir=$(mktemp -d "${TMPDIR:-/tmp}/hc-xonotic.XXXXXXXX")
    local -a args=(
        -userdir "$workdir"
        +cl_allow_uid2name 0 +cl_allow_uidtracking 0 +cl_allow_uidranking 0
        +cl_welcome 0 +sv_public 0 +cl_curl_enabled 0
        +g_playerstats_gamereport_uri '' +g_playerstats_playerbasic_uri '' +g_playerstats_playerdetail_uri ''
        +exec "effects-$XONOTIC_QUALITY.cfg"
        +vid_fullscreen "$XONOTIC_FULLSCREEN" +vid_desktopfullscreen "$XONOTIC_DESKTOPFULLSCREEN"
        +vid_width "$XONOTIC_WIDTH" +vid_height "$XONOTIC_HEIGHT" +vid_vsync 0
        +cl_maxfps "$XONOTIC_FPS" +cl_maxfps_alwayssleep 1
        +bot_number "$XONOTIC_BOTS" +bot_join_empty 1 +g_warmup 0 +g_dm 1
        +timelimit_override "$XONOTIC_MATCH_MINUTES" +fraglimit_override 0
        +timelimit_overtimes 0 +timelimit_suddendeath 0
        +g_maplist_shuffle 0 +g_maplist_selectrandom 0 +g_maplist_votable 0
        +g_maplist_mostrecent_count 0 +g_maplist_check_waypoints 1 +g_maplist_ignore_sizes 1
        +g_maplist "${maps[*]}"
        +alias cl_hook_gamestart_all "defer $XONOTIC_SPECTATE_DELAY +attack; defer $((XONOTIC_SPECTATE_DELAY + 1)) -attack"
        +map "${maps[0]}" +spectate
    )
    { printf 'hC gaming workload v%s\nDuration: %s seconds (including startup)\n' "$VERSION" "$DURATION"
      show_config
      printf 'Command: SDL_VIDEODRIVER=wayland xonotic-sdl'; printf ' %q' "${args[@]}"; printf '\n\n'; } > "$log"
    show_config
    printf 'Running Xonotic for %s seconds. Log: %s\n' "$DURATION" "$log"
    timeout --signal=TERM --kill-after=10s "${DURATION}s" env SDL_VIDEODRIVER=wayland xonotic-sdl "${args[@]}" >> "$log" 2>&1 &
    supervisor=$!
    wait "$supervisor" || rc=$?
    supervisor=
    case $rc in
        124) printf 'Workload duration reached.\n';;
        0) die "Xonotic exited before timeout. See $log";;
        *) die "Xonotic or timeout failed (status $rc). See $log";;
    esac
}
case ${1:-run} in
    run) load_config; run;; check) load_config; check; show_config;; --help|-h) usage;; --version) printf '%s\n' "$VERSION";; *) usage >&2; exit 2;;
esac

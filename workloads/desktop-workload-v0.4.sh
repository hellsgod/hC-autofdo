#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
set -Eeuo pipefail

# Configuration (override via environment variables)
DURATION=${DURATION:-900}
DATASET_SIZE_MB=${DATASET_SIZE_MB:-2048}
COMPRESSION_THREADS=${COMPRESSION_THREADS:-4}
WORKDIR=${WORKDIR:-$HOME/.local/share/hc-desktop-workload}
ENABLE_INPUT=${ENABLE_INPUT:-true}
ENABLE_SCROLL=${ENABLE_SCROLL:-true}
ENABLE_KWIN=${ENABLE_KWIN:-true}
ENABLE_APPLICATIONS=${ENABLE_APPLICATIONS:-true}
SEED=${SEED:-42}
ENABLE_HEAVY_APPLICATIONS=${ENABLE_HEAVY_APPLICATIONS:-true}
ENABLE_BRAVE=${ENABLE_BRAVE:-true}
ENABLE_WRITER=${ENABLE_WRITER:-true}
ENABLE_DRAW=${ENABLE_DRAW:-true}
ENABLE_SMARTGIT=${ENABLE_SMARTGIT:-true}
BRAVE_BIN=${BRAVE_BIN:-brave}
LIBREOFFICE_BIN=${LIBREOFFICE_BIN:-libreoffice}
SMARTGIT_BIN=${SMARTGIT_BIN:-smartgit}
HEAVY_APP_SECONDS=${HEAVY_APP_SECONDS:-12}

log() { printf '[%(%T)T] %s\n' -1 "$*"; }
die() { echo "$*" >&2; exit 1; }
[[ $EUID != 0 ]] || die 'Run as your desktop user, not root.'
for n in "$DURATION" "$DATASET_SIZE_MB" "$COMPRESSION_THREADS" "$SEED"; do
    [[ $n =~ ^[0-9]+$ ]] || die 'Numeric configuration required.'
done
(( DURATION > 0 && DATASET_SIZE_MB > 0 && COMPRESSION_THREADS > 0 )) || die 'Values must be positive.'
WORKDIR=$(realpath -m -- "$WORKDIR")
[[ $WORKDIR != / && $WORKDIR != "$HOME" ]] || die 'Unsafe WORKDIR.'
marker="$WORKDIR/.hc-workload-owned"
check_owned() { [[ -f $marker && ! -L $marker ]] || die 'Run prepare first; refusing to use unmarked directory.'; }
need() { for c in "$@"; do command -v "$c" >/dev/null || die "Missing command: $c"; done; }
prepare() {
    need python3 zstd tar rg
    if [[ -e $WORKDIR ]]; then check_owned; else mkdir -p -- "$WORKDIR"; touch "$marker"; fi
    [[ ! -e $WORKDIR/data ]] || die 'Dataset already exists. Use clean before preparing again.'
    mkdir -- "$WORKDIR/data"
    python3 - "$WORKDIR/data" "$DATASET_SIZE_MB" "$SEED" <<'PY'
import pathlib, random, sys
p=pathlib.Path(sys.argv[1]); size=int(sys.argv[2]); rng=random.Random(int(sys.argv[3]))
for i in range(64):
    d=p/f'dir-{i:02d}'; d.mkdir()
    for j in range(64):
        (d/f'file-{j:02d}.txt').write_text((f'Desktop workload document {i}/{j}\n'+'scheduler memory filesystem desktop\n')*64)
# Mixed compressibility; deterministic, bounded memory usage.
for i in range(size):
    with (p/f'blob-{i//32:04d}.bin').open('ab') as f:
        f.write(rng.randbytes(512*1024))
        f.write((b'desktop workload data\n'*32768)[:512*1024])
(p/'document.txt').write_text('Desktop workload\n'+'Example document for scrolling and searching.\n'*2000)
PY
    log 'Dataset prepared.'
}
prepare_heavy() {
    check_owned
    need python3 git
    exec 9>"$WORKDIR/.lock"; flock -n 9 || die 'Workload running.'
    [[ ! -e $WORKDIR/heavy ]] || die 'Heavy dataset already exists.'
    mkdir "$WORKDIR/heavy"
    python3 - "$WORKDIR/heavy" <<'PYDATA'
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
import sys, html
p=Path(sys.argv[1]); web=p/'web'; web.mkdir()
for i in range(3):
    (web/f'page{i}.html').write_text('<!doctype html><meta charset="utf-8"><title>Desktop test</title><style>body{font:18px sans-serif}article{padding:20px;border:1px solid #888}.ball{width:40px;height:40px;background:teal;animation:move 3s infinite alternate}@keyframes move{to{transform:translateX(300px)}}</style><div class="ball"></div>'+''.join(f'<article><h2>Section {j}</h2><p>'+('Desktop workload example. '*30)+'</p><svg width="300" height="60"><rect width="250" height="40" fill="teal"/></svg></article>' for j in range(150)))
ns='xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" office:version="1.2"'
for ext,kind,body in [('odt','text','<office:text>'+''.join(f'<text:h text:outline-level="1">Section {i}</text:h><text:p>'+('Desktop workload document. '*100)+'</text:p>' for i in range(100))+'</office:text>'),('odg','graphics','<office:drawing>'+''.join(f'<draw:page draw:name="Page {i}" draw:master-page-name="Default">'+''.join(f'<draw:rect svg:x="{j%5*3+1}cm" svg:y="{j//5*2+1}cm" svg:width="2.5cm" svg:height="1.5cm"><text:p>Shape {j}</text:p></draw:rect>' for j in range(40))+'</draw:page>' for i in range(12))+'</office:drawing>')]:
    mime='application/vnd.oasis.opendocument.'+kind
    with ZipFile(p/f'document.{ext}','w',ZIP_DEFLATED) as z:
        z.writestr('mimetype',mime,compress_type=ZIP_STORED)
        z.writestr('content.xml',f'<office:document-content {ns}><office:body>{body}</office:body></office:document-content>')
        z.writestr('styles.xml',f'<office:document-styles {ns}><office:styles/><office:automatic-styles><style:page-layout style:name="layout"><style:page-layout-properties/></style:page-layout></office:automatic-styles><office:master-styles><style:master-page style:name="Default" style:page-layout-name="layout"/></office:master-styles></office:document-styles>')
        z.writestr('META-INF/manifest.xml',f'<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2"><manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/><manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/><manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/></manifest:manifest>')
PYDATA
    local repo="$WORKDIR/heavy/hc-workload-smartgit" i
    mkdir "$repo"
    git -C "$repo" init -q -b main
    python3 - "$repo" <<'PYDATA'
from pathlib import Path
import sys
p=Path(sys.argv[1])
for i in range(40):
    d=p/f'module-{i:02}'; d.mkdir()
    for j in range(50): (d/f'file-{j:02}.txt').write_text(f'Module {i} file {j}\n'*40)
PYDATA
    git -C "$repo" add .
    git -C "$repo" -c user.name=Workload -c user.email=workload@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -qm Initial
    for ((i=1;i<=40;i++)); do
        printf 'Revision %s\n' "$i" >> "$repo/module-00/file-00.txt"
        git -C "$repo" -c user.name=Workload -c user.email=workload@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -qam "Revision $i"
    done
    git -C "$repo" branch test-branch
    log 'Heavy dataset prepared.'
}
HEAVY_APPS=()
heavy_launch() {
    local app=$1 uri
    case $app in
        brave) launch "$BRAVE_BIN" --user-data-dir="$WORKDIR/heavy/brave-profile" --ozone-platform=wayland --no-first-run --no-default-browser-check --disable-background-networking "$SCRATCH/$TOKEN-brave.html" "$SCRATCH/$TOKEN-brave1.html" "$SCRATCH/$TOKEN-brave2.html" ;;
        writer|draw)
            uri=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).as_uri())' "$WORKDIR/heavy/lo-profile")
            if [[ $app == writer ]]; then launch "$LIBREOFFICE_BIN" "-env:UserInstallation=$uri" --norestore --writer "$SCRATCH/$TOKEN-writer.odt"
            else launch "$LIBREOFFICE_BIN" "-env:UserInstallation=$uri" --norestore --draw "$SCRATCH/$TOKEN-draw.odg"; fi ;;
        smartgit) launch env HOME="$WORKDIR/heavy/smartgit-home" XDG_CONFIG_HOME="$WORKDIR/heavy/smartgit-home/config" XDG_DATA_HOME="$WORKDIR/heavy/smartgit-home/share" XDG_CACHE_HOME="$WORKDIR/heavy/smartgit-home/cache" XDG_STATE_HOME="$WORKDIR/heavy/smartgit-home/state" "$SMARTGIT_BIN" "$WORKDIR/heavy/hc-workload-smartgit" ;;
    esac
}

PIDS=()
SCRATCH=''
KWIN_NAME="hc-workload-$$"
QDBUS=""
TOKEN="hc-workload-$$"
now_ms() { date +%s%3N; }
kwin_unload() { [[ -z $QDBUS ]] || "$QDBUS" org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript "$KWIN_NAME" >/dev/null 2>&1 || :; }
cleanup() {
    local p
    kwin_unload
    for p in "${PIDS[@]}"; do kill -TERM -- "-$p" 2>/dev/null || :; done
    sleep 1
    for p in "${PIDS[@]}"; do kill -KILL -- "-$p" 2>/dev/null || :; done
    for p in "${PIDS[@]}"; do wait "$p" 2>/dev/null || :; done
    [[ -z $SCRATCH ]] || rm -rf -- "$SCRATCH"
}
launch() {
    # Isolate KDE configuration and D-Bus to avoid reusing personal app instances.
    setsid env XDG_CONFIG_HOME="$SCRATCH/config" XDG_DATA_HOME="$SCRATCH/share" XDG_CACHE_HOME="$SCRATCH/cache" XDG_STATE_HOME="$SCRATCH/state" dbus-run-session -- "$@" >"$SCRATCH/app-${#PIDS[@]}.log" 2>&1 9>&- &
    PIDS+=("$!")
    log "Started $1 (session PID $!)"
}
# Match only windows whose caption contains our unique test-document/directory token.
# KWin scripts run inside the compositor; no global keyboard shortcuts are needed.
kwin_action() {
    [[ $ENABLE_KWIN == true && $ENABLE_APPLICATIONS == true ]] || return 0
    local action=$1 kind=$2 id
    kwin_unload
    cat > "$SCRATCH/kwin.js" <<JS
var token = "$TOKEN-$kind";
if ("$kind" === "smartgit") token = "hc-workload-smartgit";
var wins = workspace.windowList().filter(w => w.caption.indexOf(token) !== -1);
for (var w of wins) {
    if ("$action" === "close") { w.closeWindow(); continue; }
    workspace.activeWindow = w;
    if ("$action" === "move") {
        var a = workspace.clientArea(KWin.MaximizeArea, w);
        w.setMaximize(false, false);
        w.frameGeometry = {x: a.x + Math.round(a.width * 0.12), y: a.y + Math.round(a.height * 0.12), width: Math.round(a.width * 0.65), height: Math.round(a.height * 0.65)};
    }
    if ("$action" === "resize") {
        var a = workspace.clientArea(KWin.MaximizeArea, w);
        w.frameGeometry = {x: a.x + Math.round(a.width * 0.22), y: a.y + Math.round(a.height * 0.18), width: Math.round(a.width * 0.55), height: Math.round(a.height * 0.55)};
    }
    if ("$action" === "maximize") w.setMaximize(true, true);
    if ("$action" === "restore") w.setMaximize(false, false);
}
JS
    id=$("$QDBUS" org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$SCRATCH/kwin.js" "$KWIN_NAME")
    [[ $id =~ ^[0-9]+$ ]] || die "KWin loadScript failed: $id"
    "$QDBUS" org.kde.KWin "/Scripting/Script$id" org.kde.kwin.Script.run >/dev/null
    sleep .4
    kwin_unload
    log "KWin requested: $action $kind"
}
input_activity() {
    [[ $ENABLE_INPUT == true ]] || return 0
    # Smooth relative motion; no clicks or keyboard shortcuts into unknown windows.
    local i dx dy
    log 'Desktop interaction: mouse movement'
    for ((i=0; i<40; i++)); do
        if (( i < 10 )); then dx=24; dy=12
        elif (( i < 20 )); then dx=-12; dy=18
        elif (( i < 30 )); then dx=-24; dy=-12
        else dx=12; dy=-18; fi
        ydotool mousemove -x "$dx" -y "$dy"
        sleep .08
    done
    if [[ $ENABLE_SCROLL == true ]]; then
        log 'Desktop interaction: scrolling (window under pointer)'
        for ((i=0; i<20; i++)); do
            ydotool mousemove --wheel -x 0 -y -1
            sleep .1
        done
    fi
}
run() {
    check_owned
    [[ -d $WORKDIR/data ]] || die 'Dataset missing.'
    need tar zstd rg setsid dbus-run-session flock
    if [[ $ENABLE_APPLICATIONS == true ]]; then need dolphin kate konsole; [[ -n ${WAYLAND_DISPLAY:-} ]] || die 'Run in Plasma Wayland session.'; fi
    if [[ $ENABLE_INPUT == true ]]; then need ydotool; fi
    if [[ $ENABLE_KWIN == true && $ENABLE_APPLICATIONS == true ]]; then
        QDBUS=$(command -v qdbus6 || command -v qdbus || true)
        [[ -n $QDBUS ]] || die 'Missing qdbus6 (qt6-tools).'
        "$QDBUS" org.kde.KWin /Scripting >/dev/null || die 'KWin scripting interface unavailable.'
    fi
    exec 9>"$WORKDIR/.lock"; flock -n 9 || die 'Workload already running.'
    SCRATCH=$(mktemp -d "$WORKDIR/run.XXXXXXXX")
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkdir -p "$SCRATCH"/{config,share,cache,state}
    mkdir "$SCRATCH/$TOKEN-dolphin"
    for f in "$WORKDIR/data"/dir-*/*; do
        ln -s "$f" "$SCRATCH/$TOKEN-dolphin/$(basename "$(dirname "$f")")-$(basename "$f")"
    done
    cp "$WORKDIR/data/document.txt" "$SCRATCH/$TOKEN-kate.txt"
    if [[ $ENABLE_APPLICATIONS == true && $ENABLE_HEAVY_APPLICATIONS == true ]]; then
        [[ -d $WORKDIR/heavy ]] || die 'Run prepare-heavy first.'
        need python3
        if [[ $ENABLE_BRAVE == true ]]; then
            if ! command -v "$BRAVE_BIN" >/dev/null && [[ $BRAVE_BIN == brave ]]; then BRAVE_BIN=brave-browser; fi
            need "$BRAVE_BIN"; HEAVY_APPS+=(brave)
            sed "s/Desktop test/$TOKEN-brave/g" "$WORKDIR/heavy/web/page0.html" > "$SCRATCH/$TOKEN-brave.html"
            for i in 1 2; do sed "s/Desktop test/$TOKEN-brave/g" "$WORKDIR/heavy/web/page$i.html" > "$SCRATCH/$TOKEN-brave$i.html"; done
        fi
        if [[ $ENABLE_WRITER == true ]]; then need "$LIBREOFFICE_BIN"; HEAVY_APPS+=(writer); cp "$WORKDIR/heavy/document.odt" "$SCRATCH/$TOKEN-writer.odt"; fi
        if [[ $ENABLE_DRAW == true ]]; then need "$LIBREOFFICE_BIN"; HEAVY_APPS+=(draw); cp "$WORKDIR/heavy/document.odg" "$SCRATCH/$TOKEN-draw.odg"; fi
        if [[ $ENABLE_SMARTGIT == true ]]; then need "$SMARTGIT_BIN"; HEAVY_APPS+=(smartgit); mkdir -p "$WORKDIR/heavy/smartgit-home"; fi
    fi
    local start=$SECONDS cycle=0 job phase p threads level heavy='' 
    RANDOM=$SEED
    log 'Starting desktop workload v0.4. Do not use mouse while running.'
    while (( SECONDS-start < DURATION )); do
        cycle=$((cycle+1)); log "Cycle $cycle"
        if [[ $ENABLE_APPLICATIONS == true ]]; then
            launch dolphin --new-window "$SCRATCH/$TOKEN-dolphin"; sleep 2
            launch kate -n "$SCRATCH/$TOKEN-kate.txt"; sleep 2
            launch konsole --separate --workdir "$WORKDIR/data"; sleep 2
        fi
        heavy=''
        if (( ${#HEAVY_APPS[@]} > 0 )); then
            heavy=${HEAVY_APPS[$(( (cycle-1)%${#HEAVY_APPS[@]} ))]}
            if (( cycle%2 == 1 )); then heavy_launch "$heavy"; sleep "$HEAVY_APP_SECONDS"; kwin_action maximize "$heavy"; input_activity; kwin_action restore "$heavy"; fi
        fi
        kwin_action move dolphin
        kwin_action resize dolphin
        kwin_action maximize kate
        input_activity
        kwin_action restore kate
        kwin_action move kate
        kwin_action maximize dolphin
        input_activity
        kwin_action restore dolphin
        log "Copying, renaming and searching files"
        phase=$(now_ms)
        mkdir "$SCRATCH/copy" "$SCRATCH/extract"
        cp -r --reflink=never "$WORKDIR/data/dir-00" "$WORKDIR/data/dir-01" "$SCRATCH/copy/"
        cp --reflink=never "$WORKDIR/data/blob-0000.bin" "$SCRATCH/copy/"
        mv "$SCRATCH/copy/dir-00" "$SCRATCH/copy/renamed"
        rg -l scheduler "$SCRATCH/copy" >/dev/null || [[ $? == 1 ]]
        find "$WORKDIR/data" -type f -printf '%s %p\n' | sort -n > "$SCRATCH/index.txt"
        log "File operations completed in $(( $(now_ms)-phase )) ms"
        threads=$((1+RANDOM%COMPRESSION_THREADS)); level=$((3+RANDOM%5))
        log "Compressing archive ($threads threads, level $level)"
        phase=$(now_ms)
        setsid bash -o pipefail -c 'tar -C "$1" -cf - data | zstd -q -"$4" -T"$2" -o "$3"' _ "$WORKDIR" "$threads" "$SCRATCH/archive.tar.zst" "$level" &
        job=$!; PIDS+=("$job")
        if [[ -n $heavy ]] && (( cycle%2 == 0 )); then heavy_launch "$heavy"; sleep "$HEAVY_APP_SECONDS"; kwin_action maximize "$heavy"; fi
        input_activity; sleep 2
        if [[ $ENABLE_APPLICATIONS == true ]]; then launch kate -n "$SCRATCH/index.txt"; fi
        wait "$job"
        log "Archive created: $(du -h -- "$SCRATCH/archive.tar.zst" | cut -f1), elapsed $(( $(now_ms)-phase )) ms (including interaction)"
        phase=$(now_ms)
        log 'Extracting archive'
        zstd -q -dc "$SCRATCH/archive.tar.zst" | tar -xf - -C "$SCRATCH/extract"
        rg -l scheduler "$SCRATCH/extract/data" >/dev/null || [[ $? == 1 ]]
        log "Extraction and search completed in $(( $(now_ms)-phase )) ms"
        log "Closing workload applications"
        if [[ -n $heavy ]]; then kwin_action close "$heavy"; fi
        kwin_action close kate
        kwin_action close dolphin
        sleep 1
        for p in "${PIDS[@]}"; do kill -TERM -- "-$p" 2>/dev/null || :; done
        sleep 1
    for p in "${PIDS[@]}"; do kill -KILL -- "-$p" 2>/dev/null || :; done
    for p in "${PIDS[@]}"; do wait "$p" 2>/dev/null || :; done
        PIDS=()
        rm -rf -- "$SCRATCH/copy" "$SCRATCH/extract" "$SCRATCH/archive.tar.zst" "$SCRATCH/index.txt"
        phase=$((3+RANDOM%8)); log "Idle phase: $phase s"; sleep "$phase"
    done
    log "Finished after $((SECONDS-start)) seconds ($cycle cycles)."
}
case ${1:-} in
    prepare) prepare ;;
    prepare-heavy) prepare_heavy ;;
    run) run ;;
    clean) check_owned; exec 9>"$WORKDIR/.lock"; flock -n 9 || die 'Workload running.'; rm -rf -- "$WORKDIR" ;;
    *) echo "Usage: $0 {prepare|prepare-heavy|run|clean}"; exit 2 ;;
esac

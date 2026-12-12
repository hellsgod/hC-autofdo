#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
set -Eeuo pipefail
VERSION=1.0
DESKTOP_INPUT_BACKEND=${DESKTOP_INPUT_BACKEND:-auto}
case $DESKTOP_INPUT_BACKEND in auto|socket|cli) ;; *) echo "Expected auto, socket or cli" >&2; exit 2;; esac

# Configuration (override via environment variables)
DURATION=${DURATION:-1800}
DATASET_SIZE_MB=${DATASET_SIZE_MB:-2048}
COMPRESSION_THREADS=${COMPRESSION_THREADS:-4}
WORKDIR=${WORKDIR:-$HOME/.local/share/hc-desktop-workload}
ENABLE_INPUT=${ENABLE_INPUT:-true}
ENABLE_SCROLL=${ENABLE_SCROLL:-true}
SCROLL_TARGET_BRAVE=${SCROLL_TARGET_BRAVE:-55:60}
SCROLL_TARGET_DOLPHIN=${SCROLL_TARGET_DOLPHIN:-65:60}
SCROLL_TARGET_KATE=${SCROLL_TARGET_KATE:-60:55}
SCROLL_TARGET_WRITER=${SCROLL_TARGET_WRITER:-50:55}
SCROLL_TARGET_DRAW=${SCROLL_TARGET_DRAW:-45:55}
SCROLL_TARGET_SMARTGIT=${SCROLL_TARGET_SMARTGIT:-50:30}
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
ENABLE_NETWORK=${ENABLE_NETWORK:-true}
ENABLE_MEDIA=${ENABLE_MEDIA:-true}
ENABLE_PERSISTENT=${ENABLE_PERSISTENT:-true}
MEDIA_SECONDS=${MEDIA_SECONDS:-20}
MPV_BIN=${MPV_BIN:-mpv}
MEDIA_HWDEC=${MEDIA_HWDEC:-auto-safe}
ENABLE_VULKAN=${ENABLE_VULKAN:-true}
ENABLE_OPENGL=${ENABLE_OPENGL:-true}
VULKAN_SECONDS=${VULKAN_SECONDS:-40}
OPENGL_SECONDS=${OPENGL_SECONDS:-40}
GPU_RESOLUTION=${GPU_RESOLUTION:-1280x720}
[[ $VULKAN_SECONDS =~ ^[1-9][0-9]*$ && $OPENGL_SECONDS =~ ^[1-9][0-9]*$ && $GPU_RESOLUTION =~ ^[1-9][0-9]*x[1-9][0-9]*$ ]] || exit 2
[[ $MEDIA_SECONDS =~ ^[1-9][0-9]*$ ]] || exit 2


log() { printf '[%(%T)T] %s\n' -1 "$*"; }
die() { echo "$*" >&2; exit 1; }
[[ $EUID != 0 ]] || die 'Run as your desktop user, not root.'
for n in "$DURATION" "$DATASET_SIZE_MB" "$COMPRESSION_THREADS" "$SEED"; do
    [[ $n =~ ^[0-9]+$ ]] || die 'Numeric configuration required.'
done
(( DURATION > 0 && DATASET_SIZE_MB > 0 && COMPRESSION_THREADS > 0 )) || die 'Values must be positive.'
WORKDIR=$(realpath -m -- "$WORKDIR")
[[ $WORKDIR != / && $WORKDIR != "$HOME" ]] || die 'Unsafe WORKDIR.'
MEDIA_DIR="$WORKDIR/media"
marker="$WORKDIR/.hc-workload-owned"
check_owned() { [[ -f $marker && ! -L $marker ]] || die 'Run prepare first; refusing to use unmarked directory.'; }
need() { for c in "$@"; do command -v "$c" >/dev/null || die "Missing command: $c"; done; }
prepare_lock() {
    if [[ -e $WORKDIR ]]; then check_owned; else mkdir -p -- "$WORKDIR"; touch "$marker"; fi
    exec 9>"$WORKDIR/.lock"; flock -n 9 || die 'Workload running.'
}
prepare() {
    need python3 zstd tar rg
    [[ ! -e $WORKDIR/data ]] || die 'Dataset already exists. Use clean before preparing again.'
    local stage
    stage=$(mktemp -d "$WORKDIR/.data-stage.XXXXXX")
    python3 - "$stage" "$DATASET_SIZE_MB" "$SEED" <<'PY'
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
    mv -T -- "$stage" "$WORKDIR/data"
    log 'Dataset prepared.'
}
prepare_heavy() {
    check_owned
    need python3 git
    [[ ! -e $WORKDIR/heavy ]] || die 'Heavy dataset already exists.'
    local stage
    stage=$(mktemp -d "$WORKDIR/.heavy-stage.XXXXXX")
    python3 - "$stage" <<'PYDATA'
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
    local repo="$stage/hc-workload-smartgit" i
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
    mv -T -- "$stage" "$WORKDIR/heavy"
    log 'Heavy dataset prepared.'
}
HEAVY_APPS=()
heavy_launch() {
    local app=$1 uri
    case $app in
        brave) local -a pages=("$SCRATCH/$TOKEN-brave.html" "$SCRATCH/$TOKEN-brave1.html" "$SCRATCH/$TOKEN-brave2.html")
            if [[ -n $HTTP_URL ]]; then pages=("$HTTP_URL/$TOKEN-brave.html" "$HTTP_URL/$TOKEN-brave1.html" "$HTTP_URL/$TOKEN-brave2.html"); fi
            launch_brave "$BRAVE_BIN" --user-data-dir="$WORKDIR/heavy/brave-profile" --password-store=basic --ozone-platform=wayland --no-first-run --no-default-browser-check --disable-background-networking "${pages[@]}" ;;
        writer|draw)
            uri=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).as_uri())' "$WORKDIR/heavy/lo-profile")
            if [[ $app == writer ]]; then launch "$LIBREOFFICE_BIN" "-env:UserInstallation=$uri" --norestore --writer "$SCRATCH/$TOKEN-writer.odt"
            else launch "$LIBREOFFICE_BIN" "-env:UserInstallation=$uri" --norestore --draw "$SCRATCH/$TOKEN-draw.odg"; fi ;;
        smartgit) launch env HOME="$WORKDIR/heavy/smartgit-home" XDG_CONFIG_HOME="$WORKDIR/heavy/smartgit-home/config" XDG_DATA_HOME="$WORKDIR/heavy/smartgit-home/share" XDG_CACHE_HOME="$WORKDIR/heavy/smartgit-home/cache" XDG_STATE_HOME="$WORKDIR/heavy/smartgit-home/state" "$SMARTGIT_BIN" "$WORKDIR/heavy/hc-workload-smartgit" ;;
    esac
}

PIDS=()
APP_LOG_ID=0
PERSISTENT_PIDS=()
HTTP_URL=
SCRATCH=''
KWIN_NAME="hc-workload-$$"
HELPER_PID=
TOKEN="hc-workload-$$"
now_ms() { date +%s%3N; }
cleanup() {
    local p
    if [[ -n $HELPER_PID ]]; then
        kill -TERM "$HELPER_PID" 2>/dev/null || :
        wait "$HELPER_PID" 2>/dev/null || :
        if command -v qdbus6 >/dev/null; then
            qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript "$KWIN_NAME" >/dev/null 2>&1 || :
        fi
    fi
    for p in "${PIDS[@]}" "${PERSISTENT_PIDS[@]}"; do kill -TERM -- "-$p" 2>/dev/null || :; done
    sleep 1
    for p in "${PIDS[@]}" "${PERSISTENT_PIDS[@]}"; do kill -KILL -- "-$p" 2>/dev/null || :; done
    for p in "${PIDS[@]}" "${PERSISTENT_PIDS[@]}"; do wait "$p" 2>/dev/null || :; done
    [[ -z $SCRATCH ]] || rm -rf -- "$SCRATCH"
}
launch() {
    # Isolate KDE configuration and D-Bus to avoid reusing personal app instances.
    APP_LOG_ID=$((APP_LOG_ID + 1))
    setsid env XDG_CONFIG_HOME="$SCRATCH/config" XDG_DATA_HOME="$SCRATCH/share" XDG_CACHE_HOME="$SCRATCH/cache" XDG_STATE_HOME="$SCRATCH/state" dbus-run-session -- "$@" >"$SCRATCH/app-${APP_LOG_ID}.log" 2>&1 9>&- &
    PIDS+=("$!")
    log "Started $1 (session PID $!)"
}
launch_brave() {
    # Keep the session's XDG_CONFIG_HOME: overriding it breaks HTTP loading on the tested desktop.
    # The explicit --user-data-dir still separates the browser profile.
    APP_LOG_ID=$((APP_LOG_ID + 1))
    setsid env XDG_DATA_HOME="$SCRATCH/share" XDG_CACHE_HOME="$SCRATCH/cache" XDG_STATE_HOME="$SCRATCH/state" dbus-run-session -- "$@" >"$SCRATCH/app-${APP_LOG_ID}-brave.log" 2>&1 9>&- &
    PIDS+=("$!")
    log "Started $1 (session PID $!)"
}
# Run the embedded helper for this workload only. stdin/stdout form a private
# request/reply pipe. Source on fd 3 keeps stdin free for requests.
helper_reply() {
    local reply
    if ! IFS= read -r -t 60 -u "$HELPER_OUT" reply; then
        die 'Desktop helper stopped or timed out.'
    fi
    log "$reply"
}
helper_start() {
    local mode=$DESKTOP_INPUT_BACKEND
    [[ $ENABLE_INPUT == true ]] || mode=off
    coproc HC_DESKTOP {
        exec python3 -u /dev/fd/3 "$SCRATCH" "$KWIN_NAME" "$mode" 9>&- 3<<'PYTHON'
"""One blocking command pipe, one session bus connection per workload."""
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KINDS = ('brave', 'dolphin', 'kate', 'writer', 'draw', 'smartgit')
ACTIONS = ('maximize', 'restore', 'move', 'resize', 'close')
EVENT = struct.Struct('@llHHi')


def packets(dx, dy, wheel):
    # Linux input_event, as sent by ydotool mousemove on x86-64.
    x, y = (6, 8) if wheel else (0, 1)
    return (EVENT.pack(0, 0, 2, x, dx), EVENT.pack(0, 0, 2, y, dy),
            EVENT.pack(0, 0, 0, 0, 0))


def cli_move(dx, dy, wheel, env=None):
    command = ['ydotool', 'mousemove']
    if wheel:
        command.append('--wheel')
    subprocess.run(command + ['-x', str(dx), '-y', str(dy)], check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=5, env=env)


def connect_input(mode):
    if mode == 'cli':
        return None
    path = os.getenv('YDOTOOL_SOCKET') or os.path.join(
        os.getenv('XDG_RUNTIME_DIR') or '/tmp', '.ydotool_socket')
    try:
        # Check both encodings using zero deltas on a private socket.
        with tempfile.TemporaryDirectory(prefix='hc-input-', dir='/tmp') as tmp:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as probe:
                probe.bind(tmp + '/probe')
                probe.settimeout(0.25)
                for wheel in (False, True):
                    cli_move(0, 0, wheel, dict(os.environ, YDOTOOL_SOCKET=tmp+'/probe'))
                    for packet in packets(0, 0, wheel):
                        if probe.recv(128) != packet:
                            raise ValueError('unexpected ydotool event format')
        client = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            client.settimeout(1)
            client.connect(path)
        except OSError:
            client.close()
            raise
        return client
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if mode == 'socket':
            raise
        print('WARNING: using ydotool CLI:', exc, file=sys.stderr)
        return None


class Desktop:
    def __init__(self, scratch, name, mode):
        from gi.repository import Gio, GLib
        self.GLib = GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.loop = GLib.MainLoop()
        self.path = Path(scratch) / 'kwin.js'
        self.name = name
        self.sequence = 0
        self.pending = None
        self.service = self.bus.get_unique_name()
        self.owner = self.call('org.freedesktop.DBus', '/org/freedesktop/DBus',
                               'org.freedesktop.DBus', 'GetNameOwner', 's', 'org.kde.KWin')[0]
        xml = """<node><interface name="org.hc.Workload.Pointer">
            <method name="Result"><arg type="s" direction="in"/></method>
            </interface></node>"""
        interface = Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]
        self.bus.register_object('/Pointer', interface, self.receive, None, None)
        self.client = connect_input(mode) if mode != 'off' else None
        self.backend = 'socket' if self.client else ('off' if mode == 'off' else 'cli')
        self.moves = self.scrolls = self.corrections = self.skips = 0

    def call(self, dest, path, interface, method, signature='', *args):
        params = self.GLib.Variant('(' + signature + ')', args)
        return self.bus.call_sync(dest, path, interface, method, params,
                                  None, 0, 5000, None).unpack()

    def receive(self, bus, sender, path, interface, method, params, invocation):
        invocation.return_value(None)
        if sender != self.owner or self.pending is None:
            return
        try:
            seq, result = json.loads(params.unpack()[0])
        except (TypeError, ValueError):
            return
        if seq == self.pending:
            self.result = result
            self.loop.quit()

    def scripting(self, method, signature, *args):
        return self.call(self.owner, '/Scripting', 'org.kde.kwin.Scripting',
                         method, signature, *args)

    def run_script(self, script, query=False):
        self.path.write_text(script)
        sid = self.scripting('loadScript', 'ss', str(self.path), self.name)[0]
        if sid < 0:
            raise RuntimeError('KWin rejected script')
        try:
            self.call(self.owner, '/Scripting/Script'+str(sid), 'org.kde.kwin.Script', 'run')
            if not query:
                time.sleep(0.4)
                return
            self.pending = self.sequence
            self.result = None
            timer = self.GLib.timeout_source_new(2000)
            timer.set_callback(lambda *_: (self.loop.quit(), False)[1])
            timer.attach(None)
            try:
                self.loop.run()
                return self.result
            finally:
                self.pending = None
                timer.destroy()
        finally:
            self.scripting('unloadScript', 's', self.name)

    def token(self, kind):
        return 'hc-workload-smartgit' if kind == 'smartgit' else self.name + '-' + kind

    def action(self, action, kind):
        script = r"""
var token = TOKEN;
var wins = workspace.windowList().filter(w => w.caption.indexOf(token) !== -1);
for (var w of wins) {
    if (ACTION === "close") { w.closeWindow(); continue; }
    workspace.activeWindow = w;
    if (ACTION === "move") {
        var a = workspace.clientArea(KWin.MaximizeArea, w);
        w.setMaximize(false, false);
        w.frameGeometry = {x: a.x + Math.round(a.width * 0.12), y: a.y + Math.round(a.height * 0.12), width: Math.round(a.width * 0.65), height: Math.round(a.height * 0.65)};
    }
    if (ACTION === "resize") {
        var a = workspace.clientArea(KWin.MaximizeArea, w);
        w.frameGeometry = {x: a.x + Math.round(a.width * 0.22), y: a.y + Math.round(a.height * 0.18), width: Math.round(a.width * 0.55), height: Math.round(a.height * 0.55)};
    }
    if (ACTION === "maximize") w.setMaximize(true, true);
    if (ACTION === "restore") w.setMaximize(false, false);
}
"""
        self.run_script(script.replace('TOKEN', json.dumps(self.token(kind)))
                        .replace('ACTION', json.dumps(action)))

    def query(self, kind, tx, ty, activate):
        self.sequence += 1
        token, service = self.token(kind), self.service
        script = r"""
var token = TOKEN;
var wins = workspace.windowList().filter(w => !w.minimized && w.caption.indexOf(token) !== -1 && w.normalWindow);
var w = wins.indexOf(workspace.activeWindow) >= 0 ? workspace.activeWindow : wins[0];
var r = null;
if (w) {
    if (ACTIVATE) workspace.activeWindow = w;
    var g = w.frameGeometry, p = workspace.cursorPos;
    var x = Math.round(g.x + g.width * TARGET_X), y = Math.round(g.y + g.height * TARGET_Y);
    var stack = typeof workspace.stackingOrder === "function" ? workspace.stackingOrder() : workspace.stackingOrder;
    if (stack && p && g.width > 100 && g.height > 100) {
        var top = null;
        for (var v of stack) {
            if (v.minimized || v.deleted === true || v.hidden === true || v.isOnCurrentDesktop === false || v.isOnCurrentActivity === false) continue;
            if (!v.onAllDesktops && v.desktops && v.desktops.length && v.desktops.indexOf(workspace.currentDesktop) === -1) continue;
            if (v.activities && v.activities.length && v.activities.indexOf(workspace.currentActivity) === -1) continue;
            var f = v.frameGeometry;
            if (p.x >= f.x && p.x < f.x+f.width && p.y >= f.y && p.y < f.y+f.height) top = v;
        }
        r = {dx:x-p.x, dy:y-p.y, safe:workspace.activeWindow === w && top === w && Math.abs(x-p.x) < Math.min(30,g.width*0.08) && Math.abs(y-p.y) < Math.min(30,g.height*0.08)};
    }
}
callDBus(SERVICE, '/Pointer', 'org.hc.Workload.Pointer', 'Result', JSON.stringify([SEQUENCE,r]));
""".replace('TOKEN', json.dumps(token)).replace('ACTIVATE', 'true' if activate else 'false').replace('SERVICE', json.dumps(service)).replace('TARGET_X', str(tx/100)).replace('TARGET_Y', str(ty/100))
        return self.run_script(script.replace('SEQUENCE', str(self.sequence)), query=True)

    def move(self, dx, dy, wheel=False):
        if self.client is None:
            cli_move(dx, dy, wheel)
        else:
            for event in packets(dx, dy, wheel):
                self.client.send(event)

    def position(self, kind, target):
        tx, ty = map(int, target.split(':'))
        if not (10 <= tx <= 90 and 10 <= ty <= 90):
            raise ValueError('invalid target')
        for attempt in range(8):
            r = self.query(kind, tx, ty, attempt == 0)
            if r is None:
                return False
            if r['safe']:
                return True
            dx, dy = (max(-500, min(500, round(r[k]*0.65))) for k in ('dx','dy'))
            if not dx and not dy:
                return False
            self.move(dx, dy)
            self.corrections += 1
            time.sleep(0.12)
        return False

    def interact(self, kind, target, scroll):
        if not self.position(kind, target):
            self.skips += 1
            return 'WARNING: Desktop interaction skipped: cannot target ' + kind
        for dx, dy in ((24,12), (-12,18), (-24,-12), (12,-18)):
            for _ in range(10):
                self.move(dx, dy)
                self.moves += 1
                time.sleep(0.08)
        if scroll:
            if not self.position(kind, target):
                self.skips += 1
                return 'WARNING: Scroll skipped: cannot verify ' + kind
            for _ in range(20):
                self.move(0, -1, True)
                self.scrolls += 1
                time.sleep(0.1)
        return 'Desktop interaction: ' + kind + (' (movement + scrolling)' if scroll else ' (movement)')

    def stats(self):
        return (f'Desktop input: backend={self.backend} moves={self.moves} '
                f'scrolls={self.scrolls} corrections={self.corrections} skips={self.skips}')


def main():
    desktop = Desktop(*sys.argv[1:])
    print('Desktop input backend: ' + desktop.backend)
    for line in sys.stdin:
        fields = line.split()
        if fields == ['stop']:
            print(desktop.stats())
            return
        action, kind = fields[:2]
        if kind not in KINDS:
            raise ValueError('unknown window target')
        if action in ACTIONS:
            desktop.action(action, kind)
            print('KWin requested:', action, kind)
        elif action == 'input' and desktop.backend != 'off':
            print(desktop.interact(kind, fields[2], fields[3] == 'true'))
        else:
            raise ValueError('unknown desktop request')


if __name__ == '__main__':
    main()

PYTHON
    }
    HELPER_PID=$HC_DESKTOP_PID
    HELPER_IN=${HC_DESKTOP[1]}
    HELPER_OUT=${HC_DESKTOP[0]}
    helper_reply
}
helper_stop() {
    [[ -n $HELPER_PID ]] || return 0
    printf 'stop\n' >&"$HELPER_IN"
    helper_reply
    wait "$HELPER_PID"
    HELPER_PID=
}
kwin_action() {
    [[ $ENABLE_KWIN == true && $ENABLE_APPLICATIONS == true ]] || return 0
    printf '%s %s\n' "$1" "$2" >&"$HELPER_IN"
    helper_reply
}
input_activity() {
    [[ $ENABLE_INPUT == true ]] || return 0
    local kind=$1 key="SCROLL_TARGET_${1^^}"
    if [[ $ENABLE_KWIN != true || $ENABLE_APPLICATIONS != true || -z $kind ]]; then
        log 'Desktop interaction skipped: no managed target'; return 0
    fi
    [[ ${!key} =~ ^([1-8][0-9]|90):([1-8][0-9]|90)$ ]] || die "Invalid $key"
    printf 'input %s %s %s\n' "$kind" "${!key}" "$ENABLE_SCROLL" >&"$HELPER_IN"
    helper_reply
}
prepare_media() {
    check_owned; need ffmpeg
    mkdir -p "$MEDIA_DIR"
    local res size
    for res in 1080 2160; do
        [[ $res == 1080 ]] && size=1920x1080 || size=3840x2160
        [[ ! -s $MEDIA_DIR/$res.mp4 ]] || continue
        ffmpeg -nostdin -y -f lavfi -i "testsrc2=size=$size:rate=60" -f lavfi -i 'sine=frequency=440:sample_rate=48000' -t 30 -c:v libx264 -preset fast -pix_fmt yuv420p -crf 23 -threads 4 -c:a aac -af volume=0.03 -movflags +faststart "$MEDIA_DIR/$res.partial.mp4"
        mv "$MEDIA_DIR/$res.partial.mp4" "$MEDIA_DIR/$res.mp4"
    done
}
start_http() {
    local res i
    mkdir "$SCRATCH/http"
    cp "$SCRATCH"/*.html "$SCRATCH/http/" 2>/dev/null || :
    head -c 1048576 /dev/zero > "$SCRATCH/http/payload.bin"
    for res in 1080 2160; do [[ ! -s $MEDIA_DIR/$res.mp4 ]] || ln -s "$MEDIA_DIR/$res.mp4" "$SCRATCH/http/$res.mp4"; done
    setsid python3 -u - "$SCRATCH/http" "$SCRATCH/http.port" >"$SCRATCH/http.log" 2>&1 9>&- <<'PYHTTP' &
import http.server, sys, pathlib, functools
handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=sys.argv[1])
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler)
pathlib.Path(sys.argv[2]).write_text(str(server.server_port))
server.serve_forever()
PYHTTP
    PERSISTENT_PIDS+=("$!")
    for ((i=0;i<50;i++)); do [[ ! -s $SCRATCH/http.port ]] || break; sleep .1; done
    [[ -s $SCRATCH/http.port ]] || die 'HTTP server failed'
    HTTP_URL="http://127.0.0.1:$(cat "$SCRATCH/http.port")"
}
network_phase() {
    [[ $ENABLE_NETWORK == true ]] || return 0
    setsid bash -c 'for i in {1..4}; do curl -fsS --noproxy "*" --max-time 10 --limit-rate 512k "$1/payload.bin" -o /dev/null & curl -fsS --noproxy "*" --max-time 10 --limit-rate 256k "$1/payload.bin" -o /dev/null & wait; sleep 1; done' _ "$HTTP_URL" 9>&- &
    PIDS+=("$!")
}
media_phase() {
    [[ $ENABLE_MEDIA == true ]] || return 0
    local res=1080 src
    (( (cycle-1)%6+1 != 4 )) || res=2160
    src="$MEDIA_DIR/$res.mp4"
    if [[ -n $HTTP_URL && $res == 1080 ]]; then src="$HTTP_URL/$res.mp4"; fi
    setsid "$MPV_BIN" --no-config --hwdec="$MEDIA_HWDEC" --length="$MEDIA_SECONDS" --volume=15 --title="$TOKEN-media" --log-file="$SCRATCH/mpv-$cycle.log" "$src" >"$SCRATCH/mpv-$cycle.out" 2>&1 9>&- &
    PIDS+=("$!")
}
gpu_phase() {
    local kind=$1 seconds bin logf
    local -a args
    case $kind in
        vulkan) [[ $ENABLE_VULKAN == true ]] || return 0
            seconds=$VULKAN_SECONDS; bin=vkmark
            args=(--winsys wayland --size "$GPU_RESOLUTION" --present-mode fifo --run-forever -b :duration=5.0) ;;
        opengl) [[ $ENABLE_OPENGL == true ]] || return 0
            seconds=$OPENGL_SECONDS; bin=glmark2-wayland
            args=(--size "$GPU_RESOLUTION" --swap-mode fifo --run-forever -b :duration=5.0) ;;
    esac
    logf="$SCRATCH/$kind-$cycle.log"
    log "Graphics: $kind ($seconds s maximum, $GPU_RESOLUTION, FIFO)"
    # Keep the wrapper and benchmark in the tracked session; retain normal graphics configuration.
    setsid bash -c '
        limit=$1; logfile=$2; shift 2
        stdbuf -oL -eL "$@" >"$logfile" 2>&1 & child=$!
        trap "kill -TERM $child 2>/dev/null || :; exit 0" TERM INT
        start=$SECONDS
        while kill -0 "$child" 2>/dev/null && (( SECONDS-start < limit )); do
            if grep -Ei "(GL_RENDERER|Device Name|DeviceName|device_name|device:).*(llvmpipe|lavapipe|softpipe|swiftshader|software rasterizer)" "$logfile" >/dev/null 2>&1; then
                echo "WARNING: software renderer detected; stopping $*"; break
            fi
            sleep 1
        done
        if kill -0 "$child" 2>/dev/null; then kill -TERM "$child" 2>/dev/null || :; sleep 1; kill -KILL "$child" 2>/dev/null || :; wait "$child" 2>/dev/null || :
        else wait "$child" || echo "WARNING: graphics benchmark exited with status $?"; fi
        grep -Ei "GL_RENDERER|Device Name|DeviceName|device_name|GPU|renderer|error|warning" "$logfile" | head -20 || :
        if ! grep -Ei "GL_RENDERER|Device Name|DeviceName|device_name" "$logfile" >/dev/null; then echo "WARNING: GPU identity not confirmed; inspect graphics logs."; fi
    ' _ "$seconds" "$logf" "$bin" "${args[@]}" 9>&- &
    PIDS+=("$!")
}
run() {
    check_owned
    [[ -d $WORKDIR/data ]] || die 'Dataset missing.'
    need python3 tar zstd rg setsid dbus-run-session flock
    if [[ $ENABLE_APPLICATIONS == true ]]; then need dolphin kate konsole; [[ -n ${WAYLAND_DISPLAY:-} ]] || die 'Run in Plasma Wayland session.'; fi
    if [[ $ENABLE_KWIN == true && $ENABLE_APPLICATIONS == true && $ENABLE_INPUT == true ]]; then need ydotool; fi
    exec 9>"$WORKDIR/.lock"; flock -n 9 || die 'Workload already running.'
    SCRATCH=$(mktemp -d "$WORKDIR/run.XXXXXXXX")
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkdir -p "$SCRATCH"/{config,share,cache,state}
    mkdir "$SCRATCH/$TOKEN-dolphin"
    python3 - "$WORKDIR/data" "$SCRATCH/$TOKEN-dolphin" <<'LINKS'
from pathlib import Path
import sys
data, dest = map(Path, sys.argv[1:])
for src in sorted(data.glob('dir-*/*')):
    if not src.name.startswith('.'):
        (dest / (src.parent.name + '-' + src.name)).symlink_to(src)
LINKS
    if [[ $ENABLE_KWIN == true && $ENABLE_APPLICATIONS == true ]]; then helper_start; fi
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
    if [[ $ENABLE_VULKAN == true ]]; then need vkmark stdbuf; fi
    if [[ $ENABLE_OPENGL == true ]]; then need glmark2-wayland stdbuf; fi
    if [[ $ENABLE_VULKAN == true || $ENABLE_OPENGL == true ]]; then [[ -n ${WAYLAND_DISPLAY:-} ]] || die 'Graphics workloads require Wayland.'; fi
    if [[ $ENABLE_NETWORK == true ]]; then need python3 curl; start_http; fi
    if [[ $ENABLE_MEDIA == true ]]; then need "$MPV_BIN"; [[ -s $MEDIA_DIR/1080.mp4 && -s $MEDIA_DIR/2160.mp4 ]] || die 'Run prepare-media first.'; fi
    if [[ $ENABLE_PERSISTENT == true && " ${HEAVY_APPS[*]} " == *" brave "* ]]; then
        heavy_launch brave; PERSISTENT_PIDS+=("${PIDS[-1]}"); unset 'PIDS[-1]'
        local -a filtered=(); for app in "${HEAVY_APPS[@]}"; do [[ $app == brave ]] || filtered+=("$app"); done; HEAVY_APPS=("${filtered[@]}")
    fi
    local start=$SECONDS cycle=0 job phase p threads level kind heavy='' 
    RANDOM=$SEED
    log "Starting desktop workload v$VERSION. Do not use mouse while running."
    while (( SECONDS-start < DURATION )); do
        cycle=$((cycle+1)); log "Cycle $cycle"
        # Six-cycle rotation: no simultaneous media and graphics workloads.
        if (( cycle%2 == 0 )); then network_phase; fi
        case $(( (cycle-1)%6+1 )) in
            2|4) media_phase ;;
            3) gpu_phase vulkan ;;
            5) gpu_phase opengl ;;
        esac
        if [[ $ENABLE_PERSISTENT == true && $ENABLE_BRAVE == true && $ENABLE_APPLICATIONS == true && $ENABLE_HEAVY_APPLICATIONS == true ]]; then kwin_action maximize brave; input_activity brave; kwin_action restore brave; fi
        if [[ $ENABLE_APPLICATIONS == true ]]; then
            launch dolphin --new-window "$SCRATCH/$TOKEN-dolphin"; sleep 2
            launch kate -n "$SCRATCH/$TOKEN-kate.txt"; sleep 2
            launch konsole --separate --workdir "$WORKDIR/data"; sleep 2
        fi
        heavy=''
        if (( ${#HEAVY_APPS[@]} > 0 )); then
            heavy=${HEAVY_APPS[$(( (cycle-1)%${#HEAVY_APPS[@]} ))]}
            if (( cycle%2 == 1 )); then heavy_launch "$heavy"; sleep "$HEAVY_APP_SECONDS"; kwin_action maximize "$heavy"; input_activity "$heavy"; kwin_action restore "$heavy"; fi
        fi
        kwin_action move dolphin
        kwin_action resize dolphin
        kwin_action maximize kate
        input_activity kate
        kwin_action restore kate
        kwin_action move kate
        kwin_action maximize dolphin
        input_activity dolphin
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
        input_activity "${heavy:-kate}"; sleep 2
        if [[ $ENABLE_APPLICATIONS == true ]]; then launch kate -n "$SCRATCH/index.txt"; fi
        wait "$job"
        log "Archive created: $(du -h -- "$SCRATCH/archive.tar.zst" | cut -f1), elapsed $(( $(now_ms)-phase )) ms (including interaction)"
        phase=$(now_ms)
        log 'Extracting archive'
        zstd -q -dc "$SCRATCH/archive.tar.zst" | tar -xf - -C "$SCRATCH/extract"
        rg -l scheduler "$SCRATCH/extract/data" >/dev/null || [[ $? == 1 ]]
        log "Extraction and search completed in $(( $(now_ms)-phase )) ms"
        if [[ -f $SCRATCH/mpv-$cycle.log ]] && [[ $ENABLE_MEDIA == true ]]; then
            if grep -q 'Using hardware decoding' "$SCRATCH/mpv-$cycle.log" 2>/dev/null; then
                log "Media: $(grep -m1 'Using hardware decoding' "$SCRATCH/mpv-$cycle.log")"
            else
                log 'WARNING: hardware decoding not confirmed; inspect playback configuration.'
            fi
        fi
        for kind in vulkan opengl; do
            if [[ -f $SCRATCH/$kind-$cycle.log ]]; then
                log "Graphics log ($kind):"
                grep -Ei 'GL_RENDERER|Device Name|DeviceName|device_name|GPU|renderer|error|warning|FPS' "$SCRATCH/$kind-$cycle.log" | tail -15 || :
            fi
        done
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
    if [[ $ENABLE_MEDIA == true ]]; then
        grep -hEi 'Using hardware decoding|software decoding|hwdec' "$SCRATCH"/mpv-*.log 2>/dev/null | tail -30 || :
    fi
    helper_stop
    log "Finished after $((SECONDS-start)) seconds ($cycle cycles)."
}
prepare_all() {
    prepare_lock
    # Staging directories belong only to this preparation implementation.
    local d
    for d in "$WORKDIR"/.data-stage.* "$WORKDIR"/.heavy-stage.*; do
        [[ -d $d && ! -L $d ]] || continue
        rm -rf -- "$d"
    done
    if [[ -e $WORKDIR/data ]]; then
        [[ -s $WORKDIR/data/document.txt && -s $WORKDIR/data/blob-0000.bin && -s $WORKDIR/data/dir-63/file-63.txt ]] || die 'Existing base dataset appears incomplete; back it up and move data aside before retrying.'
        log 'Base dataset already prepared.'
    else prepare; fi
    if [[ -e $WORKDIR/heavy ]]; then
        [[ -s $WORKDIR/heavy/web/page2.html && -s $WORKDIR/heavy/document.odt && -s $WORKDIR/heavy/document.odg ]] && git -C "$WORKDIR/heavy/hc-workload-smartgit" show-ref --verify --quiet refs/heads/test-branch || die 'Existing heavy dataset appears incomplete; back it up and move heavy aside before retrying.'
        log 'Heavy dataset already prepared.'
    else prepare_heavy; fi
    if [[ -s $MEDIA_DIR/1080.mp4 && -s $MEDIA_DIR/2160.mp4 ]]; then log 'Media already prepared.'; else prepare_media; fi
    log 'All datasets prepared.'
}
case ${1:-} in
    prepare-all) prepare_all ;;
    prepare) prepare_lock; prepare ;;
    prepare-heavy) check_owned; prepare_lock; prepare_heavy ;;
    prepare-media) check_owned; prepare_lock; prepare_media ;;
    run) run ;;
    clean) check_owned; exec 9>"$WORKDIR/.lock"; flock -n 9 || die 'Workload running.'; rm -rf -- "$WORKDIR" ;;
    *) echo "Usage: $0 {prepare-all|prepare|prepare-heavy|prepare-media|run|clean}"; exit 2 ;;
esac

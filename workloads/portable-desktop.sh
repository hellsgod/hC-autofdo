#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
VERSION=0.5.3
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
work=${WORKDIR:-$HOME/.local/share/hc-desktop-workload}
if [[ $1 == prepare-all ]]; then
    if [[ ! -d $work/data ]]; then
        WORKDIR="$work" bash "$here/desktop-workload-v1.2.0.sh" prepare
    fi
fi
[[ -f $work/.hc-workload-owned && ! -L $work/.hc-workload-owned && -d $work/data ]] ||
    { echo 'Missing shared dataset. Use ./autofdo.sh prepare-desktop' >&2; exit 1; }
exec 8>"$work/.lock"
flock -n 8 || { echo 'Desktop dataset is busy' >&2; exit 1; }
common=(--data "$work/data" --scratch "$work/portable" --media "$work/media")
if [[ $1 == prepare-all ]]; then
    exec python3 -B "$here/portable/portable.py" prepare "${common[@]}"
fi
args=(--apps both --office both --uno required --media-mode "$DESKTOP_PORTABLE_MEDIA"
      --cycles "$((DESKTOP_DURATION/300))" --browser "$DESKTOP_BROWSER")
if [[ $DESKTOP_IO_DIAGNOSTICS != true ]]; then args+=(--no-io-diagnostics); fi
if [[ $1 == run ]]; then args+=(--output "$here/portable-results"); fi
exec python3 -B "$here/portable/portable.py" "$1" "${common[@]}" "${args[@]}"

#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
export LC_ALL=C
unset TAR_OPTIONS ZSTD_CLEVEL ZSTD_NBTHREADS RIPGREP_CONFIG_PATH
# Bash builtins only. Missing counters remain unknown.
mark_io() {
    local key val rest dirty=- wb=- sectors=-
    local -a counters=()
    if [[ -r /proc/meminfo ]]; then
        while read -r key val rest; do
            case "$key" in
                Dirty:) dirty=$val ;;
                Writeback:) wb=$val; break ;;
            esac
        done < /proc/meminfo || :
    fi
    if [[ -n $statfile ]] && read -ra counters < "$statfile"; then
        sectors=${counters[6]:--}
    fi
    printf 'hc_io %s %s %s %s %s\n' "$1" "$EPOCHREALTIME" "$dirty" "$wb" "$sectors"
}
main() {
case "$1" in
files)
    data=$2 work=$3 manifest=$4 level=$5 threads=$6 statfile=${7:-}
    if [[ $statfile == off ]]; then mark_io() { :; }; fi
    mark_io setup
    mkdir -- "$work/copy" "$work/extract"
    cp -r --reflink=never -- "$data/dir-00" "$data/dir-01" "$work/copy/"
    cp --reflink=never -- "$data/blob-0000.bin" "$work/copy/"
    mv -- "$work/copy/dir-00" "$work/copy/renamed"
    mark_io copy
    rg --no-config --no-ignore -l scheduler "$work/copy" >/dev/null
    find "$data" -type f -printf '%s %p\n' | sort -n > "$work/index.txt"
    mark_io search_index
    tar -C "$data" --no-recursion --verbatim-files-from -cf - -T "$manifest" |
        zstd -q -"$level" -T"$threads" -o "$work/archive.tar.zst"
    mark_io compress
    zstd -q -dc "$work/archive.tar.zst" | tar -xf - -C "$work/extract"
    mark_io extract
    rg --no-config --no-ignore -l scheduler "$work/extract" >/dev/null
    cmp "$data/blob-0000.bin" "$work/extract/blob-0000.bin"
    mark_io verify
    ;;
loopback)
    for ((i=0;i<$3;i++)); do
        pids=()
        for rate in 512k 256k; do
            curl -q -fsS --noproxy '*' --max-time 10 --limit-rate "$rate" "$2" -o /dev/null &
            pids+=("$!")
        done
        failed=0
        for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
        (( failed == 0 )) || exit 1
        if (( i+1 < $3 )); then sleep 1; fi
    done
    ;;
*) exit 2 ;;
esac
}
TIMEFORMAT='worker_cpu=%3U %3S'
time main "$@"

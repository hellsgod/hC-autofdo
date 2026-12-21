# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Analyze each LLVM dump once and reuse verified results across merges."""
import hashlib
from recording_quality import describe
import json
import math
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from profile_stats import header, read_profile, summarize

NAMES = ('kernel', 'llvm', 'schbench', 'desktop', 'gaming')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def atomic(path, text):
    tmp = path.with_name(path.name + '.partial')
    tmp.write_text(text)
    tmp.replace(path)


def load_state(path):
    try:
        state = json.loads(path.read_text())
        if isinstance(state, dict) and state.get('schema') == 1:
            return state
    except (OSError, ValueError):
        pass
    return {}


def analyze(run, tool, name, merged=False, force=False):
    directory = run / 'analysis'
    if merged:
        label = name or 'merged'
        profile = run / ('hC' + ('-' + name if name else '') + '.afdo')
        raw = directory / f'profile-{label}.txt'
    else:
        label = 'gaming-workload' if name == 'gaming' else name
        profile = run / 'profiles' / f'{name}.afdo'
        raw = directory / f'{name}.txt'
    if not profile.is_file() or not profile.stat().st_size:
        raise ValueError(f'Missing profile: {profile}')
    prefix = directory / f'profile-stats-{label}'
    txt, tsv = prefix.with_suffix('.txt'), prefix.with_suffix('.tsv')
    cache = prefix.with_suffix('.state.json')
    state = load_state(cache)
    fingerprint = digest(profile)
    # The large raw dump is for inspection only. Never consume a saved dump
    # to compute weights. A miss always goes back to the binary profile.
    if (not force and state.get('profile') == fingerprint and raw.is_file()
            and raw.stat().st_size == state.get('raw_size')
            and txt.is_file() and tsv.is_file()
            and digest(txt) == state.get('txt') and digest(tsv) == state.get('tsv')):
        report = txt.read_text()
        stats = [state.get(k) for k in ('records', 'positive', 'total')]
        if all(type(x) is int and x > 0 for x in stats):
            current = header(*stats)
            # Adapt verified v1.x display headings in memory only.
            legacy = current.replace('total profile weight', 'total LLVM sample weight')
            if report.startswith(legacy + '\n'):
                report = current + report[len(legacy):].replace(
                    '\nRank\tFunction\tSamples\t', '\nRank\tFunction\tProfile weight\t', 1)
            if report.startswith(current + '\n'):
                return (fingerprint, report, *stats)
    tmp = raw.with_suffix('.txt.partial')
    with tmp.open('w') as out:
        subprocess.run([tool, 'show', '--sample', '--all-functions', str(profile)],
                       stdout=out, check=True)
    records, counts = read_profile(tmp)
    tmp.replace(raw)
    report = summarize(raw, prefix, (records, counts))
    positive = sum(v > 0 for v in counts.values())
    total = sum(counts.values())
    state = dict(schema=1, records=records, positive=positive, total=total, profile=fingerprint, raw_size=raw.stat().st_size,
                 txt=digest(txt), tsv=digest(tsv))
    atomic(cache, json.dumps(state) + '\n')
    return fingerprint, report, records, positive, total


def factors(targets, sums):
    ratios = [Fraction(t, s) for t, s in zip(targets, sums)]
    scale = 32 / min(ratios)
    weights = [max(1, round(x * scale)) for x in ratios]
    divisor = math.gcd(*weights)
    return [w // divisor for w in weights]


def merge(run, tool, targets, label, resume):
    if len(targets) != len(NAMES) or min(targets) < 0 or not any(targets):
        raise ValueError('Invalid weights')
    selected = {n:t for n,t in zip(NAMES, targets) if t}
    inputs = {n:analyze(run, tool, n) for n in selected}
    lines = []
    sums = []
    for n, (_, _, records, positive, total) in inputs.items():
        sums.append(total)
        lines.append(f'{n}: {records} records, {positive} unique positive names, {total} total profile weight')
    weights = factors(selected.values(), sums)
    total = sum(w*s for w,s in zip(weights,sums))
    args = [tool, 'merge', '--sample']
    for (n, t), w, s in zip(selected.items(), weights, sums):
        args.append(f'--weighted-input={w},{run}/profiles/{n}.afdo')
        lines.append(f'{n}: x{w}, {100*w*s/total:.3f}% (target {100*t/sum(targets):.3f}%)')
    suffix = '-' + label if label else ''
    out = run / f'hC{suffix}.afdo'
    cache = run / 'analysis' / f'merge{suffix}.state.json'
    previous = load_state(cache)
    key = dict(profiles={n:data[0] for n,data in inputs.items()}, targets=targets, factors=weights)
    if (resume and previous.get('key') == key and out.is_file()
            and out.stat().st_size and digest(out) == previous.get('output')):
        print(f'Reusing verified merge: {out.name}')
    else:
        tmp = out.with_suffix('.afdo.partial')
        tmp.unlink(missing_ok=True)
        subprocess.run(args + ['-o', str(tmp)], check=True)
        if not tmp.stat().st_size:
            raise ValueError(f'Empty merge: {tmp}')
        tmp.replace(out)
    fingerprint, report, *_ = analyze(run, tool, label, merged=True)
    lines.extend([f'Expected weighted total: {total}',
                  '\nRecording quality (perf counters):'])
    for n in selected:
        q = run / 'analysis' / f'perf-stats-{n}.txt'
        lines.append(f'{n}: ' + describe(q.read_text().strip() if q.is_file() else '', n))
    mix=run/'analysis/game-mix.txt'
    if 'gaming' in selected and mix.is_file():
        lines.extend(['Within Gaming',mix.read_text().strip()])
    for n, data in inputs.items():
        lines.extend([f'\nFunction-level analysis: {n} (profile weights)', data[1].rstrip()])
    lines.extend([f'\nFunction-level analysis: {out.name} (profile weights)', report.rstrip()])
    summary = '\n'.join(lines) + '\n'
    dest = run / f'summary{suffix}.txt'
    if not resume or not dest.is_file() or dest.read_bytes() != summary.encode():
        atomic(dest, summary)
    atomic(cache, json.dumps(dict(schema=1, key=key, output=fingerprint)) + '\n')
    print(summary, end='')


def main(mode, folder, tool, *args):
    run = Path(folder)
    if mode == 'analyze':
        for name in args:
            analyze(run, tool, name, force=True)
    elif mode == 'profile-stats':
        found = False
        for name in NAMES:
            if (run / 'profiles' / f'{name}.afdo').is_file():
                analyze(run, tool, name, force=True)
                found = True
        for path in [run / 'hC.afdo', *sorted(run.glob('hC-*.afdo'))]:
            if path.is_file():
                analyze(run, tool, path.stem[2:].lstrip('-'), merged=True, force=True)
                found = True
        if not found:
            raise ValueError('No converted profiles found')
    elif mode in ('all', 'resume', 'merge'):
        merge(run, tool, list(map(int, args[:5])), args[5], mode == 'resume')
    else:
        raise ValueError(f'Unknown analysis mode: {mode}')


if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'ERROR: {exc}')

# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only build estimates and best-effort timings outside perf recording."""
from datetime import datetime
import json
import math
from pathlib import Path
import re
import shlex
import statistics
import sys
import tempfile
import time

SETTINGS = {'kernel': ('KERNEL_VARIANT', 'KERNEL_ROOT', 'BUILD_ROOT', 'LLVM_DIR'),
            'llvm': ('TC_BUILD_DIR',)}
FILE = 'workload-durations.json'


def valid(value):
    return type(value) in (int, float) and 0 < value < 365 * 86400


def read_times(path):
    if not path.exists():
        return {}
    obj = json.loads(path.read_text())
    if not isinstance(obj, dict) or obj.get('schema') != 1 or not isinstance(obj.get('workloads'), dict):
        raise ValueError('Unknown timing file format')
    return obj['workloads']


def save(run, name, elapsed):
    if not valid(elapsed):
        raise ValueError('No usable elapsed time')
    path = run / 'analysis' / FILE
    entries = read_times(path)
    entries[name] = dict(seconds=round(elapsed, 2), completed_at=time.time())
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(dict(schema=1, workloads=entries), out, indent=2, allow_nan=False)
            out.write('\n')
            out.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def legacy(run, name):
    # Archived runs may omit perf data. Require a completed recording or
    # derived profile, as well as the timing line and a successful perf footer.
    evidence = [run/'perf'/f'perf-{name}.data', run/'profiles'/f'{name}.afdo',
                run/'analysis'/f'profile-stats-{name}.tsv']
    if not any(p.is_file() and p.stat().st_size for p in evidence):
        return None
    path = run/'logs'/f'record-{name}.log'
    if not path.is_file():
        return None
    with path.open('rb') as f:
        f.seek(max(0, path.stat().st_size - 32768))
        text = f.read().decode(errors='replace')
    body, marker, _ = text.rpartition('perf record: Captured and wrote')
    if not marker or 'Command exited with non-zero status' in body or 'Command terminated by signal' in body:
        return None
    if name == 'kernel':
        hits = re.findall(r'(?m)^\S+user\s+\S+system\s+(?:(\d+):)?(\d+):(\d+(?:[.,]\d+)?)elapsed\b', body)
        if not hits:
            return None
        h, m, s = hits[-1]
        if float(s.replace(',','.')) >= 60 or (h and int(m) >= 60):
            return None
    else:
        hits = re.findall(r'(?m)^Script duration:\s*(?:(\d+)h\s*)?(?:(\d+)m\s*)?(\d+(?:[.,]\d+)?)s\s*$', body)
        if not hits:
            return None
        h, m, s = hits[-1]
    return 3600 * int(h or 0) + 60 * int(m or 0) + float(s.replace(',','.'))


def snapshot(run):
    values = {}
    for line in (run/'config.conf').read_text().splitlines():
        key, sep, raw = line.partition('=')
        if sep and any(key in keys for keys in SETTINGS.values()):
            words = shlex.split(raw)
            if len(words) == 1:
                values[key] = words[0]
    return values


def estimates(root, cpu, settings, active):
    wanted = [k for k in SETTINGS if k in active]
    if not wanted or not cpu:
        return {}
    samples = {k: [] for k in wanted}
    try:
        runs = list(root.iterdir())
    except OSError:
        return {}
    for run in runs:
        try:
            if run.is_symlink() or not run.is_dir():
                continue
            metadata = (run/'metadata.txt').read_text(errors='replace')
            model = re.search(r'^(?:Model name|Modellname):[ \t]*(.+)$',metadata,re.M)
            if not model or model[1].split() != cpu.split():
                continue
            cfg = snapshot(run)
            entries = read_times(run/'analysis'/FILE)
        except (OSError, ValueError, RecursionError):
            continue
        for k in wanted:
            if not all(settings.get(key) and settings[key] == cfg.get(key) for key in SETTINGS[k]):
                continue
            try:
                if k in entries:
                    entry = entries[k]
                    if not isinstance(entry,dict):
                        continue
                    elapsed, stamp = entry.get('seconds'), entry.get('completed_at')
                else:
                    elapsed = legacy(run,k)
                    match = re.search(r'_(\d{8}-\d{6})',run.name)
                    stamp = datetime.strptime(match[1],'%Y%m%d-%H%M%S').timestamp() if match else run.stat().st_mtime
                if valid(elapsed) and type(stamp) in (int,float) and 0 < stamp <= time.time()+86400:
                    samples[k].append((stamp, elapsed))
            except (OSError, ValueError, OverflowError):
                continue
    result = {}
    for k, samples_for_build in samples.items():
        recent = sorted(samples_for_build, reverse=True)[:5]
        if recent:
            seconds = statistics.median(v for _,v in recent)
            result[k] = (max(1,math.floor(seconds+0.5)),len(recent))
    return result


if __name__ == '__main__':
    try:
        save(Path(sys.argv[1]), sys.argv[2], float(sys.argv[4])-float(sys.argv[3]))
    except (OSError, ValueError, RecursionError) as exc:
        sys.exit(f'Could not save workload duration: {exc}')

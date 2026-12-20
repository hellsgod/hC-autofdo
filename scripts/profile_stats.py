# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Summarize top-level LLVM sample profile records, not raw perf samples."""
import csv
import re
from collections import Counter
from pathlib import Path

HEADER = re.compile(r'^Function:\s+(.+):\s+(\d+),\s+\d+,\s+\d+ sampled lines\s*$')


def read_profile(path):
    counts = Counter()
    records = 0
    with Path(path).open() as source:
        for line in source:
            if not line.startswith('Function:'):
                continue
            match = HEADER.fullmatch(line.rstrip('\n'))
            if not match:
                raise ValueError(f'Unrecognized LLVM function header in {path}: {line.rstrip()}')
            name, weight = match.groups()
            counts[name] += int(weight)
            records += 1
    if not records or not sum(counts.values()):
        raise ValueError(f'Empty sample profile: {path}')
    return records, counts


def header(records, positive, total):
    return f'{records} records, {positive} unique positive names, {total} total profile weight'


def summarize(source, prefix, parsed=None):
    records, counts = parsed if parsed is not None else read_profile(source)
    rows = sorted(((name, weight) for name, weight in counts.items() if weight > 0), key=lambda row: (-row[1], row[0]))
    total = sum(counts.values())
    lines = [header(records, len(rows), total),
             'Rank\tFunction\tProfile weight\tShare (%)']
    for rank, (name, weight) in enumerate(rows[:20], 1):
        lines.append(f'{rank}\t{name}\t{weight}\t{100*weight/total:.6f}')
    for n in (5, 10, 20):
        lines.append(f'Top {n} cumulative share: {100*sum(w for _, w in rows[:n])/total:.6f}%')
    report = '\n'.join(lines) + '\n'
    prefix = Path(prefix)
    for suffix in ('.txt', '.tsv'):
        dest = prefix.with_suffix(suffix)
        tmp = dest.with_suffix(suffix + '.partial')
        with tmp.open('w', newline='') as output:
            if suffix == '.txt':
                output.write(report)
            else:
                writer = csv.writer(output, delimiter='\t', lineterminator='\n')
                writer.writerow(('rank', 'function', 'samples', 'share_pct'))
                for rank, (name, weight) in enumerate(rows, 1):
                    writer.writerow((rank, name, weight, f'{100*weight/total:.6f}'))
        tmp.replace(dest)
    return report


if __name__ == '__main__':
    import sys
    summarize(sys.argv[1], sys.argv[2])

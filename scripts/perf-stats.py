# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Summarize perf report --stats, keeping record counts separate from losses."""
import re, sys
from pathlib import Path
raw = Path(sys.argv[1]).read_text()
parts = re.split(r'^(.+?) stats:\s*$', raw, flags=re.M)
def counts(s):
    return {k: int(v) for k,v in re.findall(r'^\s*([A-Z_]+) events:\s*(\d+)', s, re.M)}
a = counts(parts[0])
if 'TOTAL' not in a and len(parts)>2 and parts[1]=='Aggregated':
    a = counts(parts[2])
if 'TOTAL' not in a:
    print('WARNING: unrecognized perf statistics format'); sys.exit(0)
s = a.get('SAMPLE',0); t=a.get('THROTTLE',0)
print(f'perf samples: {s}; THROTTLE: {t}; UNTHROTTLE: {a.get("UNTHROTTLE",0)}; LOST records: {a.get("LOST",0)}; LOST_SAMPLES records: {a.get("LOST_SAMPLES",0)}')
print(f'THROTTLE per million samples: {t*1e6/s:.2f}' if s else 'THROTTLE per million samples: unavailable')
for name, body in zip(parts[1::2],parts[2::2]):
    if name!='Aggregated' and 'LOST_SAMPLES' in counts(body):
        print(f'{name}: reported lost samples: {counts(body)["LOST_SAMPLES"]}')
if t or a.get('LOST',0) or a.get('LOST_SAMPLES',0):
    print('WARNING: throttling or losses reported; counts do not establish missing-sample fraction.')

if t > 1000:
    workload = sys.argv[3] if len(sys.argv) > 3 else ''
    setting = 'PERIOD_' + workload.upper() if workload in ('kernel', 'llvm', 'schbench', 'desktop', 'gaming') else 'the workload sampling period'
    print(f'WARNING: High number of throttling events detected ({t}).')
    print(f'Consider increasing {setting} in config.conf to reduce sampling overhead.')

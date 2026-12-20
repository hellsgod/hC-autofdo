# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Summarize perf report --stats, keeping record counts separate from losses."""
import re, sys
from recording_quality import describe
from pathlib import Path
raw = Path(sys.argv[1]).read_text()
parts = re.split(r'^(.+?) stats:\s*$', raw, flags=re.M)
def counts(s):
    return {k: int(v) for k,v in re.findall(r'^\s*([A-Z_]+) events:\s*(\d+)', s, re.M)}
a = counts(parts[0])
if 'TOTAL' not in a and len(parts)>2 and parts[1]=='Aggregated':
    a = counts(parts[2])
workload = sys.argv[3] if len(sys.argv)>3 else ''
if 'TOTAL' in a:
    rows=[f"perf samples: {a.get('SAMPLE',0)}; THROTTLE: {a.get('THROTTLE',0)}; "
          f"UNTHROTTLE: {a.get('UNTHROTTLE',0)}; LOST records: {a.get('LOST',0)}; "
          f"LOST_SAMPLES records: {a.get('LOST_SAMPLES',0)}"]
else:
    rows=['WARNING: unrecognized perf statistics format']
    for key in ('LOST','LOST_SAMPLES'):
        if a.get(key):
            rows.append(f'{key} records: {a[key]}')
for name, body in zip(parts[1::2],parts[2::2]):
    if name=='Aggregated':
        continue
    event=counts(body)
    if 'LOST_SAMPLES' in event:
        rows.append(f'{name}: reported lost samples: {event["LOST_SAMPLES"]}')
    if event.get('LOST'):
        rows.append(f'{name}: reported lost records: {event["LOST"]}')
print(describe('\n'.join(rows),workload))

# SPDX-License-Identifier: GPL-3.0-or-later
"""One recording policy for fresh perf statistics and saved run diagnostics."""
import re

MIN_EVENTS = 20
NORMAL_MAX, MINOR_MAX, REVIEW_MAX = 100, 500, 1000
POLICY = (f'Below {MIN_EVENTS} THROTTLE events the rating stays Normal. Otherwise, per million '
          f'samples, up to {NORMAL_MAX} is Normal, above {NORMAL_MAX} through {MINOR_MAX} is Minor '
          f'throttling, above {MINOR_MAX} through {REVIEW_MAX} suggests review and above '
          f'{REVIEW_MAX} is High throttling. Reported losses take priority. These are practical '
          'guidelines, not a measure of missing samples.')
FIELDS = ('perf samples','THROTTLE','UNTHROTTLE','LOST records','LOST_SAMPLES records')
RATE = 'THROTTLE per million samples'
STATUS = 'Recording quality'
COLUMNS = (STATUS, *FIELDS, RATE)
OLD = ('WARNING: throttling or losses reported;', 'WARNING: High number of throttling events detected',
       'Consider increasing the workload sampling period in config.conf to reduce sampling overhead.',
       'WARNING: High throttling.', 'WARNING: Review suggested.', 'WARNING: Loss reported.')
LEVELS = [('Normal',''), ('Minor throttling','minor'), ('Insufficient data','unknown'),
          ('Review suggested','review'), ('High throttling','critical'), ('Loss reported','critical')]


def assess(text):
    raw = text if isinstance(text, str) else ''
    def field(name):
        m = re.search(r'(?:^|[;\n])[ \t]*'+re.escape(name)+r':[ \t]*(\d+)[ \t]*(?=;|$)',raw,re.M)
        return int(m[1]) if m else None
    samples, t, u, lost, lost_samples = values = [field(k) for k in FIELDS]
    loss = bool(lost or lost_samples or re.search(r'reported lost (?:samples|records):\s*0*[1-9]',raw,re.I))
    unknown = not samples or None in values
    rank = 0
    if not unknown and t >= MIN_EVENTS:
        # Compare exact ratios before rounding the display value.
        for limit,level in ((NORMAL_MAX,1),(MINOR_MAX,3),(REVIEW_MAX,4)):
            if t*1_000_000 > limit*samples:
                rank = level
    high = rank == 4
    rank = 5 if loss else 2 if unknown else rank
    status,tone = LEVELS[rank]
    rate = f'{t*1_000_000/samples:.2f}' if samples and t is not None else 'unavailable'
    fields = {k:str(v) if v is not None else 'Unknown' for k,v in zip(FIELDS,values)}
    fields.update({RATE:rate,STATUS:status})
    return dict(status=status,tone=tone,rank=rank,loss=loss,unknown=unknown,high=high,fields=fields)


def extras(text, workload):
    # Retire only known advisory lines. Keep event-specific losses and other diagnostics.
    for line in (text or '').splitlines():
        if line.startswith(tuple(f+':' for f in COLUMNS)+OLD):
            continue
        if re.fullmatch(r'Consider increasing PERIOD_\w+ in config.conf to reduce sampling overhead\.',line):
            continue
        yield line
    result=assess(text)
    if result['rank']>=3:
        yield 'WARNING: '+result['status']+'. Event counts do not establish the missing-sample fraction.'
    if result['high']:
        setting='PERIOD_'+workload.upper() if workload in ('desktop','gaming','schbench','kernel','llvm') else 'the workload sampling period'
        yield f'Consider increasing {setting} in config.conf to reduce sampling overhead.'


def describe(text, workload):
    result=assess(text)
    fields=result['fields']
    rows=['; '.join(f'{k}: {fields[k]}' for k in FIELDS),
          f'{RATE}: {fields[RATE]}', f'{STATUS}: {result["status"]}']
    return '\n'.join([*rows,*extras(text,workload)])

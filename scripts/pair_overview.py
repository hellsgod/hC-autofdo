# SPDX-License-Identifier: GPL-3.0-or-later
"""Presentation data for two profiles. Only inspect the post-redaction payload."""
from compare import INDIVIDUAL


def membership(profile):
    name = INDIVIDUAL.get(profile['label'])
    if name:
        return [name]
    weights = profile['context'].get('merge_weights')
    return sorted(weights) if weights else None


def changes(rows, key):
    eligible = [r for r in rows if key != 'subsystem' or
                r[key] not in ('Ambiguous', 'Unclassified')]
    # Keep the two directions visible even if most large changes have one sign.
    return {title: sorted((r for r in eligible if sign*r['delta_pp'] > 0),
                          key=lambda r: (-abs(r['delta_pp']), r[key]))[:3]
            for title, sign in [('higher', 1), ('lower', -1)]}


def overview(d):
    profiles = [d['profile_a'], d['profile_b']]
    contexts = [p['context'] for p in profiles]
    groups = [membership(p) for p in profiles]
    rows = []

    def add(title, values, state=None):
        a, b = values
        if not state:
            state = ('Unknown' if a in (None, '') or b in (None, '') else
                     'Same' if a == b else 'Different')
        rows.append(dict(title=title, a=a, b=b, state=state))

    for title, key in [('Processor model','cpu'), ('Kernel version','kernel'),
                       ('Build ID','build_id'), ('Sampling event','PERF_EVENT')]:
        add(title, [c.get(key) for c in contexts])
    if any('idle_polling' in c for c in contexts):
        add('CPU idle polling at start', [c.get('idle_polling') for c in contexts])
    add('Workload selection', groups)
    targets = []
    for p, group in zip(profiles, groups):
        if not group:
            targets.append(None)
        elif p['label'] in INDIVIDUAL:
            targets.append({group[0]: 100})
        else:
            vals = {k: p['context']['merge_weights'][k].get('target_pct') for k in group}
            targets.append(vals if None not in vals.values() else None)
    add('Target weights', targets)
    shared = sorted(set(groups[0] or []) & set(groups[1] or []))
    if not shared:
        add('Sampling periods', [None, None], 'No shared workload' if all(groups) else 'Unknown')
    for key in shared:
        add('Sampling period · '+key, [c.get('PERIOD_'+key.upper()) for c in contexts])
    if 'schbench' in shared:
        add('schbench settings', [c.get('SCHBENCH_ARGS') for c in contexts])
    for key in sorted(set(contexts[0]) | set(contexts[1])):
        if (('desktop' in shared and key.startswith('DESKTOP_')) or
            ('gaming' in shared and (key.startswith('XONOTIC_') or key == 'GAMING_DURATION'))):
            values = [c.get(key) for c in contexts]
            if values[0] != values[1] or not all(v is not None for v in values):
                add(key, values)
    ratings = []
    for c, group in zip(contexts, groups):
        checks = {r['key']:r for r in c.get('quality_checks', [])}
        relevant = [checks[k] for k in group if k in checks] if group else list(checks.values())
        worst = max(relevant, key=lambda r:r['rank'], default=None)
        if not worst or (group and len(relevant)<len(group) and worst['rank']<3):
            ratings.append(None)
        else:
            ratings.append(dict(status=worst['status'], tone=worst['tone']))
    subs = d.get('subsystem_comparison') or {}
    return dict(rows=rows, ratings=ratings,
                functions=changes(d['functions'], 'function'),
                areas=changes(subs['rows'], 'subsystem') if subs.get('status')=='available' else None)

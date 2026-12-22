# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Read-only comparison of v0.6 function statistics; no LLVM required."""
import argparse
import recording_quality as quality
import csv
import json
import re
import shlex
import sys
from pathlib import Path

# Shared display names for console summaries and offline reports.
METRIC_LABELS = {
    'functions_a':'Functions A', 'functions_b':'Functions B',
    'total_weight_a':'Profile weight A', 'total_weight_b':'Profile weight B',
    'common':'Shared function count', 'new':'Only in B', 'missing':'Only in A',
    'jaccard_pct':'Shared kernel functions (%)',
    'weighted_overlap_pct':'Profile weight overlap (%)',
    'top20_overlap':'Top 20 overlap', 'top20_size_a':'Top set A', 'top20_size_b':'Top set B',
    'top20_share_a_pct':'Top 20 share A (%)', 'top20_share_b_pct':'Top 20 share B (%)',
}

WORKLOADS = ('kernel', 'llvm', 'schbench', 'desktop', 'gaming')


INDIVIDUAL = {n: n for n in WORKLOADS if n != 'gaming'}
INDIVIDUAL['gaming-workload'] = 'gaming'

def load(run, label):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', label):
        raise ValueError('Invalid profile label')
    path = run / 'analysis' / f'profile-stats-{label}.tsv'
    counts = {}
    with path.open(newline='') as f:
        reader = csv.DictReader(f, delimiter='\t')
        if reader.fieldnames != ['rank', 'function', 'samples', 'share_pct']:
            raise ValueError(f'Unexpected TSV header: {path}')
        for row in reader:
            name, weight = row['function'], int(row['samples'])
            if not name or name in counts or weight <= 0:
                raise ValueError(f'Invalid or duplicate function: {path}: {name}')
            counts[name] = weight
    if not counts:
        raise ValueError(f'Empty profile: {path}')
    return counts


def context(run, label):
    cfg = {}
    path = run / 'config.conf'
    if path.exists():
        for line in path.read_text().splitlines():
            m = re.fullmatch(r'([A-Z_][A-Z_0-9]*)=(.*)', line)
            if m:
                try:
                    vals = shlex.split(m[2]); cfg[m[1]] = ' '.join(vals)
                except ValueError:
                    pass
    summary = run / ('summary.txt' if label == 'merged' else f'summary-{label}.txt')
    weights = {}
    if label not in INDIVIDUAL and summary.exists():
        for line in summary.read_text().splitlines():
            m = re.match(r'^(kernel|llvm|schbench|desktop|gaming): x(\d+), ([\d.]+)% \(target ([\d.]+)%\)', line)
            if m:
                weights[m[1]] = {'factor': int(m[2]), 'actual_pct': float(m[3]), 'target_pct': float(m[4])}
    active = [INDIVIDUAL[label]] if label in INDIVIDUAL else list(weights) if weights else list(WORKLOADS)
    keys = ['PERF_EVENT', 'PERF_EVENT_OPTION'] + [f'PERIOD_{n.upper()}' for n in active]
    if 'schbench' in active: keys += ['SCHBENCH_ARGS']
    if 'desktop' in active: keys += sorted(k for k in cfg if k.startswith('DESKTOP_') and k != 'DESKTOP_SCRIPT')
    if 'gaming' in active: keys += sorted(k for k in cfg if k.startswith('XONOTIC_') or k == 'GAMING_DURATION')
    if 'gaming' in active and 'GAMING_PLAN' in cfg:
        keys.append('GAMING_PLAN')
        if cfg.get('UE5_TEST_FPS'):
            keys.extend(['UE5_TEST_FPS','UE5_DISPLAY'])
        if cfg['GAMING_PLAN']=='mixed':
            keys.extend(['UE5_SIZE','UE5_RUNS','UE5_WEIGHT','PERIOD_UE5'])
    result = {k: cfg.get(k) for k in keys}
    if 'desktop' in active:
        for phase in ('before', 'after'):
            try:
                data = json.loads((run/'analysis'/f'desktop-{phase}.json').read_text())
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                for field, value in data.items():
                    if field == 'browser' and value in ('brave','chromium'):
                        result['DESKTOP_BROWSER'] = value
                    if type(value) in (int, float) or field == 'filesystem' and isinstance(value,str):
                        result['DESKTOP_'+phase.upper()+'_'+field] = value
        log = run / 'logs' / 'record-desktop.log' 
        if log.is_file():
            with log.open(errors='replace') as source:
                for line in source:
                    backend = re.search(r'Desktop input backend: (socket|cli|off)\s*$', line)
                    if backend:
                        result['DESKTOP_INPUT_ACTUAL'] = backend[1]
                        break
                    if 'Starting desktop workload' in line:
                        break
        snapshot = run / 'desktop-workload.sh'
        if snapshot.is_file():
            with snapshot.open(errors='replace') as source:
                for _ in range(10):
                    version = re.fullmatch(r'VERSION=([0-9.]+)', source.readline().strip())
                    if version:
                        result['DESKTOP_WORKLOAD_VERSION'] = version[1]
                        break
        if 'DESKTOP_WORKLOAD_VERSION' not in result:
            match = re.search(r'desktop-workload-v([0-9.]+)\.sh$', cfg.get('DESKTOP_SCRIPT', ''))
            if match:
                result['DESKTOP_WORKLOAD_VERSION'] = match[1]
        if result.get('DESKTOP_BACKEND') in (None,'','custom'):
            if cfg.get('DESKTOP_INPUT_BACKEND')=='browser-js' and cfg.get('DESKTOP_KWIN_MODE')=='disabled':
                result['DESKTOP_BACKEND']='portable'
            elif re.search(r'desktop-workload-v[0-9.]+[.]sh$', cfg.get('DESKTOP_SCRIPT','')):
                result['DESKTOP_BACKEND']='plasma'
        result.pop('DESKTOP_PORTABLE_ROOT',None)
        if result.get('DESKTOP_BACKEND')=='portable':
            for key in list(result):
                if key.startswith(('DESKTOP_ENABLE_', 'DESKTOP_MEDIA_', 'DESKTOP_VULKAN_', 'DESKTOP_OPENGL_', 'DESKTOP_GPU_')):
                    del result[key]
    result['recording_preset'] = cfg.get('PRESET')
    result['merge_weights'] = weights or None
    result['configured_weights'] = {n: cfg.get('WEIGHT_'+n.upper(), '0' if n == 'gaming' and cfg else None) for n in WORKLOADS} if label not in INDIVIDUAL else None
    meta = run / 'metadata.txt'
    lines = meta.read_text().splitlines() if meta.exists() else []
    # Older runs have no observed setting. Never infer it from sample weights.
    poll = {}
    for line in lines:
        m = re.fullmatch(r'CPUIDLE_POLL_([a-z]+)=(Enabled|Disabled|No POLL state|Unknown|Mixed \(\d+ of \d+ enabled\))', line)
        if m:
            poll[m[1]] = m[2]
    if poll or 'DISABLE_IDLE_POLLING' in cfg:
        result['DISABLE_IDLE_POLLING'] = cfg.get('DISABLE_IDLE_POLLING')
        states = [poll.get(n, 'Unknown') for n in active]
        result['idle_polling'] = (states[0] if len(set(states)) == 1 else
            ', '.join(f'{n}: {v}' for n,v in zip(active,states)))
        if result['idle_polling'] == 'Unknown':
            result['idle_polling'] = None
    result['kernel'] = next((s.split()[2] for s in lines if s.startswith('Linux ') and len(s.split()) > 2), None)
    result['cpu'] = next((s.split(':',1)[1].strip() for s in lines if re.match(r'^(Model name|Modellname):',s)), None)
    result['llvm'] = next((s.strip() for s in lines if 'LLVM version ' in s), None)
    result['perf'] = next((s.strip() for s in lines if s.startswith('perf version ')), None)
    result['build_id'] = next((s for s in lines if re.fullmatch(r'[0-9a-fA-F]{40}',s)), None)
    result['recording_quality'] = {n: (run / 'analysis' / f'perf-stats-{n}.txt').read_text().strip() if (run / 'analysis' / f'perf-stats-{n}.txt').exists() else None for n in active}
    return result


def applicable(ctx, label, key):
    weights = ctx.get('merge_weights')
    active = {INDIVIDUAL[label]} if label in INDIVIDUAL else set(weights) if weights else set(WORKLOADS)
    if key in ('configured_weights', 'merge_weights'):
        return label not in INDIVIDUAL
    if key in ('UE5_TEST_FPS','UE5_DISPLAY'):
        return 'gaming' in active and bool(ctx.get('UE5_TEST_FPS') or ctx.get('GAMING_PLAN')=='mixed')
    if key.startswith('UE5_') or key=='PERIOD_UE5':
        return 'gaming' in active and ctx.get('GAMING_PLAN')=='mixed'
    if key=='GAMING_PLAN':
        return 'gaming' in active
    if key.startswith('PERIOD_'):
        return key[7:].lower() in active
    if key == 'SCHBENCH_ARGS':
        return 'schbench' in active
    if key.startswith('DESKTOP_'):
        return 'desktop' in active
    if key.startswith('XONOTIC_') or key == 'GAMING_DURATION':
        return 'gaming' in active
    return True


def context_status(ctx, label, key):
    if not applicable(ctx, label, key):
        return 'not_applicable'
    value = ctx.get(key)
    if value is None or (isinstance(value, dict) and any(v is None for v in value.values())):
        return 'unknown'
    return 'known'


def context_lines(ca, cb, la, lb, differences, statuses):
    def cell(ctx, side, key):
        state = statuses[key][side]
        if state == 'not_applicable': return 'Not applicable'
        value = ctx.get(key)
        return 'Unknown' if value is None else str(value)
    lines = ['Recording context differences (not controlled comparisons):']
    if len({c.get('DESKTOP_BACKEND') for c in (ca,cb) if c.get('DESKTOP_BACKEND')})>1:
        lines.append('Different desktop backends can change profile weights independently of kernel changes.')
    special = {'merge_weights', 'configured_weights', 'recording_quality'}
    for key in differences:
        if key not in special:
            lines.append(f'{key}: {cell(ca, "a", key)} -> {cell(cb, "b", key)}')
    for key, heading in [('configured_weights', 'Configured recording weights (run snapshot)'), ('merge_weights', 'Actual profile merge weights (factor / actual % / target %)'), ('recording_quality', 'Recording quality per workload')]:
        if key not in differences and key != 'recording_quality': continue
        lines += ['', heading + ':', 'Workload / field\tA\tB']
        def val(ctx, label, n, field=None):
            if not applicable(ctx, label, key): return 'Not applicable'
            if key != 'configured_weights' and not applicable(ctx, label, 'PERIOD_'+n.upper()): return 'Not applicable'
            entry = (ctx.get(key) or {}).get(n)
            if key == 'recording_quality':
                return quality.assess(entry)['fields'][field]
            if entry is None: return 'Unknown'
            if key == 'merge_weights': return f"{entry['factor']} / {entry['actual_pct']:.3f} / {entry['target_pct']:.3f}"
            return str(entry)
        for n in WORKLOADS:
            if key != 'configured_weights' and not any(applicable(c,l,'PERIOD_'+n.upper()) for c,l in [(ca,la),(cb,lb)]): continue
            fields = quality.COLUMNS if key == 'recording_quality' else [None]
            for field in fields:
                lines.append(f'{n + (" / "+field if field else "")}\t{val(ca,la,n,field)}\t{val(cb,lb,n,field)}')
            if key == 'recording_quality':
                for side, ctx in [('A',ca),('B',cb)]:
                    entry = (ctx.get(key) or {}).get(n) or ''
                    for warning in quality.extras(entry,n):
                        lines.append(f'{n} [{side}] {warning}')
    if not differences: lines.insert(1,'None among tracked fields')
    return lines


class MetricProfile:
    """Normalize and select the top 20 once, even for many comparisons."""
    def __init__(self, counts, ranked=None):
        self.total = sum(counts.values())
        self.shares = {n: weight / self.total for n, weight in counts.items()}
        if ranked is None:
            ranked = sorted(counts, key=lambda n: (-counts[n], n))
        self.top = set(ranked[:20])
        self.top_share = 100 * sum(counts[n] for n in self.top) / self.total


def pair_metrics(a, b):
    common = a.shares.keys() & b.shares.keys()
    na, nb, count = len(a.shares), len(b.shares), len(common)
    # Retain the original summation order. Absent names contribute zero.
    overlap = sum(min(a.shares[n], b.shares[n]) for n in sorted(common))
    return dict(functions_a=na, functions_b=nb,
                total_weight_a=a.total, total_weight_b=b.total,
                common=count, new=nb-count, missing=na-count,
                jaccard_pct=100*count/(na+nb-count), weighted_overlap_pct=100*overlap,
                top20_overlap=len(a.top & b.top), top20_size_a=len(a.top),
                top20_size_b=len(b.top), top20_share_a_pct=a.top_share,
                top20_share_b_pct=b.top_share)


def compare(a, b, pattern=None):
    ta, tb = sum(a.values()), sum(b.values())
    ra = {n:i for i,n in enumerate(sorted(a,key=lambda n:(-a[n],n)),1)}
    rb = {n:i for i,n in enumerate(sorted(b,key=lambda n:(-b[n],n)),1)}
    names = a.keys() | b.keys()
    rows = []
    for n in sorted(names):
        x,y = a.get(n,0),b.get(n,0)
        pa,pb = 100*x/ta,100*y/tb
        rows.append(dict(function=n,rank_a=ra.get(n),rank_b=rb.get(n),samples_a=x,samples_b=y,share_a_pct=pa,share_b_pct=pb,delta_pp=pb-pa,rank_change=ra[n]-rb[n] if n in ra and n in rb else None,status='common' if x and y else 'new' if y else 'missing'))
    metrics = pair_metrics(MetricProfile(a, list(ra)), MetricProfile(b, list(rb)))
    rows.sort(key=lambda r:(-abs(r['delta_pp']),r['function']))
    selected = [r for r in rows if pattern is None or pattern.search(r['function'])]
    return metrics, selected, dict(functions=len(selected),share_a_pct=sum(r['share_a_pct'] for r in selected),share_b_pct=sum(r['share_b_pct'] for r in selected))


def subsystem_comparison(run_a, run_b, la, lb, a, b, ca, cb, *, verified=None):
    # Never compare stale reports or different classification schemas.
    reports = []
    for run, label, counts, ctx in ((run_a,la,a,ca),(run_b,lb,b,cb)):
        try:
            d = json.loads((run/'analysis'/f'subsystems-{label}.json').read_text())
            if d['schema'] != 2 or not ctx['build_id'] or d['build_id'] != ctx['build_id'] or d['profile'] != label:
                raise ValueError('schema, profile or Build ID mismatch')
            if {n:e['samples'] for n,e in d['functions'].items()} != counts:
                raise ValueError('stale profile weights')
            if verified is not None and not reports:
                verified.update(d['functions'])
            groups = {}
            for e in d['functions'].values():
                k=e['subsystem']; groups[k]=groups.get(k,0)+e['samples']
            covered=sum(e['samples'] for e in d['functions'].values() if e['status'] in ('unique','same_subsystem'))
            reports.append((groups,100*covered/sum(counts.values())))
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
            return dict(status='unavailable',reason=f'{run.name} [{label}]: {exc}; run subsystems again')
    (ga,qa),(gb,qb)=reports
    rows=[]
    for k in sorted(ga.keys()|gb.keys()):
        x,y=ga.get(k,0),gb.get(k,0); pa,pb=100*x/sum(a.values()),100*y/sum(b.values())
        rows.append(dict(subsystem=k,samples_a=x,samples_b=y,share_a_pct=pa,share_b_pct=pb,delta_pp=pb-pa))
    rows.sort(key=lambda r:(-abs(r['delta_pp']),r['subsystem']))
    return dict(status='available',schema=2,coverage_a_pct=qa,coverage_b_pct=qb,scope='unfiltered',rows=rows)


def main():
    p = argparse.ArgumentParser(prog='autofdo.sh compare', description='Compare two profiles offline. Changes are B minus A.')
    p.add_argument('run_a',type=Path); p.add_argument('run_b',type=Path)
    p.add_argument('--preset',default='balanced',help='Default profile label for both sides')
    p.add_argument('--profile-a',help='Starting profile label (overrides --preset for A)')
    p.add_argument('--profile-b',help='Second profile label (overrides --preset for B)')
    p.add_argument('--filter',help='Case-sensitive Python regular expression; global metrics unchanged')
    p.add_argument('--output',type=Path,required=True,help='New output directory (must not exist)')
    args=p.parse_args()
    la,lb=args.profile_a or args.preset,args.profile_b or args.preset
    a,b=load(args.run_a,la),load(args.run_b,lb)
    metrics,rows,filtered=compare(a,b,re.compile(args.filter) if args.filter is not None else None)
    ca,cb=context(args.run_a,la),context(args.run_b,lb)
    differences={k:{'a':ca.get(k),'b':cb.get(k)} for k in sorted(ca.keys()|cb.keys()) if ca.get(k)!=cb.get(k)}
    keys = sorted(ca.keys() | cb.keys() | {'PERIOD_'+n.upper() for n in WORKLOADS} | {'SCHBENCH_ARGS'})
    statuses = {k: {'a': context_status(ca,la,k), 'b': context_status(cb,lb,k)} for k in keys}
    unknown = [k for k in keys if 'unknown' in statuses[k].values()]
    na = [k for k in keys if 'not_applicable' in statuses[k].values()]
    data=dict(schema_version=1,profile_a={'run':args.run_a.name,'label':la,'context':ca},profile_b={'run':args.run_b.name,'label':lb,'context':cb},metrics=metrics,filter=args.filter,filtered=filtered,context_differences=differences,unknown_context=unknown,not_applicable_context=na,context_status=statuses,functions=rows)
    lines=[f'Profile comparison: {args.run_a.name} [{la}] vs {args.run_b.name} [{lb}]','Shares describe relative profile weights. They do not measure CPU time or performance.','Changes are B minus A. Only in A or B refers to profile presence.', 'Global metrics (unfiltered):']
    lines += [f'{METRIC_LABELS[k]}: {v:.6f}' if isinstance(v,float) else f'{METRIC_LABELS[k]}: {v}' for k,v in metrics.items()]
    lines += [''] + context_lines(ca,cb,la,lb,differences,statuses)
    lines += ['Not applicable context: '+(', '.join(na) or 'none'), 'Status refers to profile presence, not kernel source availability.']
    lines += ['Unknown context: '+(', '.join(unknown) or 'none among tracked fields'),f'Filter: {args.filter!r}; matching functions: {filtered["functions"]}',f'Matching share: {filtered["share_a_pct"]:.6f}% -> {filtered["share_b_pct"]:.6f}%','', 'Largest absolute changes (percentage points):','Function\tRank A\tRank B\tShare A (%)\tShare B (%)\tDelta (pp)\tStatus']
    for r in rows[:20]: lines.append(f'{r["function"]}\t{r["rank_a"] or "-"}\t{r["rank_b"] or "-"}\t{r["share_a_pct"]:.6f}\t{r["share_b_pct"]:.6f}\t{r["delta_pp"]:+.6f}\t{r["status"]}')
    for status in ('new','missing'):
        lines += ['',f'Top 20 {status} functions:']+([f'{r["function"]}\t{r["delta_pp"]:+.6f} pp' for r in [r for r in rows if r['status']==status][:20]] or ['None'])
    sub = subsystem_comparison(args.run_a,args.run_b,la,lb,a,b,ca,cb)
    data['subsystem_comparison'] = sub
    lines += ['', 'Subsystem comparison (unfiltered):']
    if sub['status']=='available':
        lines.append(f"Weighted coverage: {sub['coverage_a_pct']:.6f}% -> {sub['coverage_b_pct']:.6f}%")
        lines.append(f"{'Subsystem':32} {'Share A (%)':>13} {'Share B (%)':>13} {'Delta (pp)':>13}")
        for r in sub['rows']:
            lines.append(f"{r['subsystem']:32} {r['share_a_pct']:13.6f} {r['share_b_pct']:13.6f} {r['delta_pp']:+13.6f}")
    else: lines.append(sub['reason'])
    report='\n'.join(lines)+'\n' 
    out=args.output.resolve()
    for run in (args.run_a.resolve(),args.run_b.resolve()):
        if out==run or run in out.parents: raise ValueError('Output must be outside both input runs')
    out.mkdir(parents=True,exist_ok=False)
    (out/'comparison.txt').write_text(report)
    (out/'comparison.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    fields=['function','rank_a','rank_b','samples_a','samples_b','share_a_pct','share_b_pct','delta_pp','rank_change','status']
    with (out/'comparison.tsv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,delimiter='\t',lineterminator='\n'); writer.writeheader(); writer.writerows(rows)
    if sub['status']=='available':
        with (out/'subsystem-comparison.tsv').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(sub['rows'][0]),delimiter='\t',lineterminator='\n'); writer.writeheader(); writer.writerows(sub['rows'])
    print(report,end=''); print(f'Output: {out}')
    import os
    if os.environ.get('GENERATE_HTML_REPORT','true') == 'true':
        from html_report import optional
        optional(out)

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,re.error,KeyError) as e: sys.exit(f'ERROR: {e}')

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Read-only comparison of v0.6 function statistics; no LLVM required."""
import argparse
import csv
import json
import re
import shlex
import sys
from pathlib import Path

WORKLOADS = ('kernel', 'llvm', 'schbench', 'desktop')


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
            m = re.fullmatch(r'([A-Z_]+)=(.*)', line)
            if m:
                try:
                    vals = shlex.split(m[2]); cfg[m[1]] = ' '.join(vals)
                except ValueError:
                    pass
    summary = run / ('summary.txt' if label == 'merged' else f'summary-{label}.txt')
    weights = {}
    if label not in WORKLOADS and summary.exists():
        for line in summary.read_text().splitlines():
            m = re.match(r'^(kernel|llvm|schbench|desktop): x(\d+), ([\d.]+)% \(target ([\d.]+)%\)', line)
            if m:
                weights[m[1]] = {'factor': int(m[2]), 'actual_pct': float(m[3]), 'target_pct': float(m[4])}
    active = [label] if label in WORKLOADS else list(weights) if weights else list(WORKLOADS)
    keys = ['PERF_EVENT', 'PERF_EVENT_OPTION'] + [f'PERIOD_{n.upper()}' for n in active]
    if 'schbench' in active: keys += ['SCHBENCH_ARGS']
    if 'desktop' in active: keys += sorted(k for k in cfg if k.startswith('DESKTOP_') and k != 'DESKTOP_SCRIPT')
    result = {k: cfg.get(k) for k in keys}
    result['recording_preset'] = cfg.get('PRESET')
    result['merge_weights'] = weights or None
    result['configured_weights'] = {n: cfg.get('WEIGHT_'+n.upper()) for n in WORKLOADS} if label not in WORKLOADS else None
    meta = run / 'metadata.txt'
    lines = meta.read_text().splitlines() if meta.exists() else []
    result['kernel'] = next((s.split()[2] for s in lines if s.startswith('Linux ') and len(s.split()) > 2), None)
    result['cpu'] = next((s.split(':',1)[1].strip() for s in lines if re.match(r'^(Model name|Modellname):',s)), None)
    result['llvm'] = next((s.strip() for s in lines if 'LLVM version ' in s), None)
    result['perf'] = next((s.strip() for s in lines if s.startswith('perf version ')), None)
    result['build_id'] = next((s for s in lines if re.fullmatch(r'[0-9a-fA-F]{40}',s)), None)
    result['recording_quality'] = {n: (run / 'analysis' / f'perf-stats-{n}.txt').read_text().strip() if (run / 'analysis' / f'perf-stats-{n}.txt').exists() else None for n in active}
    return result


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
    metrics = dict(functions_a=len(a),functions_b=len(b),total_weight_a=ta,total_weight_b=tb,common=len(a.keys()&b.keys()),new=len(b.keys()-a.keys()),missing=len(a.keys()-b.keys()),jaccard_pct=100*len(a.keys()&b.keys())/len(names),weighted_overlap_pct=100*sum(min(a.get(n,0)/ta,b.get(n,0)/tb) for n in sorted(names)),top20_overlap=len(set(list(ra)[:20])&set(list(rb)[:20])),top20_size_a=min(20,len(a)),top20_size_b=min(20,len(b)),top20_share_a_pct=100*sum(a[n] for n in list(ra)[:20])/ta,top20_share_b_pct=100*sum(b[n] for n in list(rb)[:20])/tb)
    rows.sort(key=lambda r:(-abs(r['delta_pp']),r['function']))
    selected = [r for r in rows if pattern is None or pattern.search(r['function'])]
    return metrics, selected, dict(functions=len(selected),share_a_pct=sum(r['share_a_pct'] for r in selected),share_b_pct=sum(r['share_b_pct'] for r in selected))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run_a',type=Path); p.add_argument('run_b',type=Path)
    p.add_argument('--preset',default='balanced',help='Default profile label for both sides')
    p.add_argument('--profile-a'); p.add_argument('--profile-b')
    p.add_argument('--filter',help='Case-sensitive Python regular expression; global metrics unchanged')
    p.add_argument('--output',type=Path,required=True,help='New output directory (must not exist)')
    args=p.parse_args()
    la,lb=args.profile_a or args.preset,args.profile_b or args.preset
    a,b=load(args.run_a,la),load(args.run_b,lb)
    metrics,rows,filtered=compare(a,b,re.compile(args.filter) if args.filter is not None else None)
    ca,cb=context(args.run_a,la),context(args.run_b,lb)
    differences={k:{'a':ca.get(k),'b':cb.get(k)} for k in sorted(ca.keys()|cb.keys()) if ca.get(k)!=cb.get(k)}
    unknown=[k for k in sorted(ca.keys()|cb.keys()) if ca.get(k) is None or cb.get(k) is None]
    data=dict(schema_version=1,profile_a={'run':args.run_a.name,'label':la,'context':ca},profile_b={'run':args.run_b.name,'label':lb,'context':cb},metrics=metrics,filter=args.filter,filtered=filtered,context_differences=differences,unknown_context=unknown,functions=rows)
    lines=[f'Profile comparison: {args.run_a.name} [{la}] vs {args.run_b.name} [{lb}]','Relative LLVM sample weights, not CPU time or performance.','Global metrics (unfiltered):']
    lines += [f'{k}: {v:.6f}' if isinstance(v,float) else f'{k}: {v}' for k,v in metrics.items()]
    lines += ['','Recording context differences (not controlled comparisons):']+[f'{k}: {v["a"]} -> {v["b"]}' for k,v in differences.items()]
    lines += ['Unknown context: '+(', '.join(unknown) or 'none among tracked fields'),f'Filter: {args.filter!r}; matching functions: {filtered["functions"]}',f'Matching share: {filtered["share_a_pct"]:.6f}% -> {filtered["share_b_pct"]:.6f}%','', 'Largest absolute changes (percentage points):','Function\tRank A\tRank B\tShare A (%)\tShare B (%)\tDelta (pp)\tStatus']
    for r in rows[:20]: lines.append(f'{r["function"]}\t{r["rank_a"] or "-"}\t{r["rank_b"] or "-"}\t{r["share_a_pct"]:.6f}\t{r["share_b_pct"]:.6f}\t{r["delta_pp"]:+.6f}\t{r["status"]}')
    for status in ('new','missing'):
        lines += ['',f'Top 20 {status} functions:']+[f'{r["function"]}\t{r["delta_pp"]:+.6f} pp' for r in [r for r in rows if r['status']==status][:20]]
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
    print(report,end=''); print(f'Output: {out}')

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,re.error,KeyError) as e: sys.exit(f'ERROR: {e}')

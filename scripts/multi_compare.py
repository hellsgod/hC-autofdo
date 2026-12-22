# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Descriptive multi-run profile analysis without LLVM or external dependencies."""
import argparse
import recording_quality as quality
import csv
import itertools
import json
import math
import re
import statistics
import sys
from pathlib import Path
from compare import METRIC_LABELS, load, context, context_status, applicable, MetricProfile, pair_metrics, subsystem_comparison, WORKLOADS


def stability(profiles, key):
    totals = [sum(p.values()) for p in profiles]
    rows = []
    for name in sorted(set().union(*profiles)):
        values = [100*p.get(name, 0)/t for p,t in zip(profiles,totals)]
        mean = statistics.mean(values)
        sd = statistics.stdev(values)
        present = sum(name in p for p in profiles)
        rows.append({key:name, 'runs_present':present, 'presence_pct':100*present/len(profiles), 'mean_pct':mean, 'stddev_pp':sd, 'cv_pct':100*sd/mean if mean else None, 'min_pct':min(values), 'max_pct':max(values), 'shares_pct':values})
    return sorted(rows,key=lambda r:(-r['mean_pct'],r[key]))


def write_tsv(path, rows, fields=None):
    fields = fields or list(rows[0])
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter='\t',lineterminator='\n',extrasaction='ignore'); w.writeheader(); w.writerows(rows)


def table(headers, rows):
    rows = [[str(x) for x in row] for row in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h)
              for i, h in enumerate(headers)]
    return ['  '.join(v.ljust(w) for v, w in zip(row, widths)).rstrip()
            for row in [headers, *rows]]


def context_report(contexts, label, differences, statuses):
    headers = ['Field / workload'] + [f'Run {i+1}' for i in range(len(contexts))]
    special = {'configured_weights', 'merge_weights', 'recording_quality'}
    def scalar(c, k):
        if not applicable(c, label, k): return 'Not applicable'
        v = c.get(k)
        return 'Unknown' if v is None else str(v)
    rows = [[k, *[scalar(c,k) for c in contexts]] for k in differences if k not in special]
    lines = ['Recording context differences (not controlled comparisons):']
    if len({c.get('DESKTOP_BACKEND') for c in contexts if c.get('DESKTOP_BACKEND')})>1:
        lines.append('Different desktop backends can change profile weights independently of kernel changes.')
    lines += table(headers, rows) if rows else ['None among scalar fields']
    lines += ['', 'Original recording preset and configured weights (run snapshot; not analyzed profile weights):']
    rows = [['Recording preset', *[scalar(c,'recording_preset') for c in contexts]]]
    def cell(c,k,n,field=None):
        if not applicable(c,label,k): return 'Not applicable'
        if k != 'configured_weights' and not applicable(c,label,'PERIOD_'+n.upper()): return 'Not applicable'
        v = (c.get(k) or {}).get(n)
        if k=='recording_quality': return quality.assess(v)['fields'][field]
        if v is None: return 'Unknown'
        if k == 'configured_weights': return str(v)
        if k == 'merge_weights': return f"{v['factor']} / {v['actual_pct']:.3f} / {v['target_pct']:.3f}"
    for n in WORKLOADS:
        rows.append([n,*[cell(c,'configured_weights',n) for c in contexts]])
    lines += table(headers,rows)
    active = [n for n in WORKLOADS if any(applicable(c,label,'PERIOD_'+n.upper()) for c in contexts)]
    lines += ['', f'Analyzed profile: {label} — merge weights (factor / actual % / target %):']
    lines += table(headers,[[n,*[cell(c,'merge_weights',n) for c in contexts]] for n in active])
    lines += ['', 'Recording quality per workload (perf counters):']
    fields = quality.COLUMNS
    for n in active:
        lines += ['',n+':'] + table(headers,[[f,*[cell(c,'recording_quality',n,f) for c in contexts]] for f in fields])
        for i,c in enumerate(contexts,1):
            entry = (c.get('recording_quality') or {}).get(n) or ''
            for line in quality.extras(entry,n):
                lines.append(f'  Run {i}: {line}')
    lines += ['','Unknown context: '+(', '.join(k for k in statuses if 'unknown' in statuses[k]) or 'none')]
    return lines


def matrix_rows(pairs, count, metric):
    lookup = {(m['run_a'],m['run_b']):m[metric] for m in pairs}
    return [[f'Run {i}', *[f'{100.0 if i==j else lookup[min(i,j),max(i,j)]:.6f}'
                           for j in range(1,count+1)]] for i in range(1,count+1)]


def ranked(rows, key, metric, limit=None, min_weight=0):
    result = sorted((r for r in rows if r['mean_pct'] >= min_weight and r[metric] is not None),
                    key=lambda r:(-r[metric],r[key]))
    return result[:limit]


def weight_arg(value):
    v = float(value)
    if not math.isfinite(v) or not 0 <= v <= 100:
        raise argparse.ArgumentTypeError('minimum weight must be finite and between 0 and 100')
    return v


def main():
    p=argparse.ArgumentParser(prog='autofdo.sh multi-compare',description='Compare one profile across at least two distinct runs offline.')
    p.add_argument('runs',nargs='+',type=Path)
    p.add_argument('--preset',default='balanced',help='Profile label shared by all runs')
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--min-weight',type=weight_arg,default=0.1,help='Minimum mean weight in percent for TXT CV ranking only (default: 0.1)')
    args=p.parse_args(); runs=[r.resolve() for r in args.runs]; label=args.preset
    if len(runs)<2 or len(set(runs))!=len(runs): raise ValueError('At least two distinct runs required')
    out=args.output.resolve()
    if any(out==r or r in out.parents for r in runs): raise ValueError('Output must be outside input runs')
    if out.exists(): raise ValueError('Output already exists')
    profiles=[load(r,label) for r in runs]; contexts=[context(r,label) for r in runs]
    keys=sorted(set().union(*contexts)|{'PERIOD_'+n.upper() for n in WORKLOADS}|{'SCHBENCH_ARGS'})
    statuses={k:[context_status(c,label,k) for c in contexts] for k in keys}
    differences={k:[c.get(k) for c in contexts] for k in keys if any(c.get(k)!=contexts[0].get(k) for c in contexts[1:]) or len(set(statuses[k]))>1}
    prepared = [MetricProfile(p) for p in profiles]
    pairs=[]
    for i,j in itertools.combinations(range(len(runs)),2):
        m = pair_metrics(prepared[i], prepared[j])
        pairs.append(dict(run_a=i+1,run_b=j+1,**m))
    del prepared
    functions=stability(profiles,'function')
    groups=[]; coverage=[]; unavailable=[]
    for i,(r,a,c) in enumerate(zip(runs,profiles,contexts),1):
        s=subsystem_comparison(r,r,label,label,a,a,c,c)
        if s['status']=='available':
            groups.append({e['subsystem']:e['samples_a'] for e in s['rows']}); coverage.append(s['coverage_a_pct'])
        else: unavailable.append(dict(run=i,reason=s['reason']))
    subs=stability(groups,'subsystem') if not unavailable else []
    data=dict(schema_version=1,profile=label,runs=[dict(id=i+1,path=str(r),context=c) for i,(r,c) in enumerate(zip(runs,contexts))],context_status=statuses,context_differences=differences,pairs=pairs,functions=functions,subsystems=dict(status='unavailable' if unavailable else 'available',reasons=unavailable,coverage_pct=coverage if not unavailable else None,rows=subs))
    lines=[f'Multi-run profile analysis: {label} ({len(runs)} runs)','Shares describe relative profile weights. They do not measure CPU time or performance.','Descriptive statistics; not a controlled experiment. Each run has equal weight.','Absent functions/categories count as zero; sample standard deviation (n-1).','CV = 100 * standard deviation / mean; low-weight entries may have large CV.','']
    for i,(r,c) in enumerate(zip(runs,contexts),1): lines.append(f'Run {i}: {r.name} | {c.get("kernel")} | {c.get("cpu")} | Build ID: {c.get("build_id")}')
    lines += [''] + context_report(contexts,label,differences,statuses)
    keys = ('jaccard_pct','weighted_overlap_pct','top20_overlap')
    lines += ['', 'Pairwise similarity:'] + table(
        ['Run A','Run B',*[METRIC_LABELS[k] for k in keys]],
        [[str(m['run_a']),str(m['run_b']),f"{m['jaccard_pct']:.6f}",
          f"{m['weighted_overlap_pct']:.6f}",str(m['top20_overlap'])] for m in pairs])
    for metric in keys:
        vals=[m[metric] for m in pairs]
        lines.append(f'{METRIC_LABELS[metric]}: mean={statistics.mean(vals):.6f}, min={min(vals):.6f}, max={max(vals):.6f}')
    for metric in ('weighted_overlap_pct','jaccard_pct'):
        lines += ['',METRIC_LABELS[metric]+' matrix:'] + table(['Run',*[f'Run {i+1}' for i in range(len(runs))]],matrix_rows(pairs,len(runs),metric))
    def section(title,rows,key):
        lines.extend(['',title])
        if not rows:
            lines.append('No entries meet the selection criteria.')
            return
        lines.extend(table([key,'Present','Mean (%)','SD (pp)','CV (%)'],
            [[r[key],r['runs_present'],f"{r['mean_pct']:.6f}",f"{r['stddev_pp']:.6f}",
              f"{r['cv_pct']:.6f}" if r['cv_pct'] is not None else 'N/A'] for r in rows]))
    section('Top 20 functions by mean weight:',functions[:20],'function')
    section('Top 20 functions by absolute standard deviation:',ranked(functions,'function','stddev_pp',20),'function')
    section(f'Top 20 functions by CV (mean weight >= {args.min_weight:g}%):',ranked(functions,'function','cv_pct',20,args.min_weight),'function')
    if subs:
        lines.append('Subsystem weighted coverage by run: '+', '.join(f'{v:.6f}%' for v in coverage))
        section('Subsystem stability:',subs,'subsystem')
        section('Subsystem stability by absolute standard deviation:',ranked(subs,'subsystem','stddev_pp'),'subsystem')
    else: lines.extend(['','Subsystem stability unavailable:']+[f"Run {x['run']}: {x['reason']}" for x in unavailable])
    out.mkdir(parents=True,exist_ok=False)
    for filename,rows,key in [('function-stability.tsv',functions,'function'),('subsystem-stability.tsv',subs,'subsystem')]:
        if rows:
            fields=[k for k in rows[0] if k!='shares_pct']+[f'run_{i+1}_share_pct' for i in range(len(runs))]
            write_tsv(out/filename,[dict(r,**{f'run_{i+1}_share_pct':v for i,v in enumerate(r['shares_pct'])}) for r in rows],fields)
    write_tsv(out/'pairwise.tsv',pairs)
    matrix=[{'run':i+1,**{f'run_{j+1}':100.0 if i==j else next(m['weighted_overlap_pct'] for m in pairs if {m['run_a'],m['run_b']}=={i+1,j+1}) for j in range(len(runs))}} for i in range(len(runs))]
    write_tsv(out/'weighted-overlap-matrix.tsv',matrix)
    (out/'multi-comparison.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    report='\n'.join(lines)+'\n'; (out/'multi-comparison.txt').write_text(report); print(report,end=''); print(f'Output: {out}')
    import os
    if os.environ.get('GENERATE_HTML_REPORT','true') == 'true':
        from html_report import optional
        optional(out)

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,KeyError) as e: sys.exit(f'ERROR: {e}')

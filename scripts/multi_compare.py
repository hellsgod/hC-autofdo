# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Descriptive multi-run profile analysis without LLVM or external dependencies."""
import argparse
import csv
import itertools
import json
import statistics
import sys
from pathlib import Path
from compare import load, context, context_status, compare, subsystem_comparison, WORKLOADS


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


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs',nargs='+',type=Path)
    p.add_argument('--preset',default='balanced',help='Profile label shared by all runs')
    p.add_argument('--output',required=True,type=Path)
    args=p.parse_args(); runs=[r.resolve() for r in args.runs]; label=args.preset
    if len(runs)<2 or len(set(runs))!=len(runs): raise ValueError('At least two distinct runs required')
    out=args.output.resolve()
    if any(out==r or r in out.parents for r in runs): raise ValueError('Output must be outside input runs')
    if out.exists(): raise ValueError('Output already exists')
    profiles=[load(r,label) for r in runs]; contexts=[context(r,label) for r in runs]
    keys=sorted(set().union(*contexts)|{'PERIOD_'+n.upper() for n in WORKLOADS}|{'SCHBENCH_ARGS'})
    statuses={k:[context_status(c,label,k) for c in contexts] for k in keys}
    differences={k:[c.get(k) for c in contexts] for k in keys if any(c.get(k)!=contexts[0].get(k) for c in contexts[1:]) or len(set(statuses[k]))>1}
    pairs=[]
    for i,j in itertools.combinations(range(len(runs)),2):
        m,_,_=compare(profiles[i],profiles[j]); pairs.append(dict(run_a=i+1,run_b=j+1,**m))
    functions=stability(profiles,'function')
    groups=[]; coverage=[]; unavailable=[]
    for i,(r,a,c) in enumerate(zip(runs,profiles,contexts),1):
        s=subsystem_comparison(r,r,label,label,a,a,c,c)
        if s['status']=='available':
            groups.append({e['subsystem']:e['samples_a'] for e in s['rows']}); coverage.append(s['coverage_a_pct'])
        else: unavailable.append(dict(run=i,reason=s['reason']))
    subs=stability(groups,'subsystem') if not unavailable else []
    data=dict(schema_version=1,profile=label,runs=[dict(id=i+1,path=str(r),context=c) for i,(r,c) in enumerate(zip(runs,contexts))],context_status=statuses,context_differences=differences,pairs=pairs,functions=functions,subsystems=dict(status='unavailable' if unavailable else 'available',reasons=unavailable,coverage_pct=coverage if not unavailable else None,rows=subs))
    lines=[f'Multi-run profile analysis: {label} ({len(runs)} runs)','Relative LLVM sample weights, not CPU time or performance.','Descriptive statistics; not a controlled experiment. Each run has equal weight.','Absent functions/categories count as zero; sample standard deviation (n-1).','CV = 100 * standard deviation / mean; low-weight entries may have large CV.','']
    for i,(r,c) in enumerate(zip(runs,contexts),1): lines.append(f'Run {i}: {r.name} | {c.get("kernel")} | {c.get("cpu")} | Build ID: {c.get("build_id")}')
    lines+=['','Recording context differences:']
    for k,v in differences.items():
        lines.append(k+':')
        for i,x in enumerate(v): lines.append(f'  Run {i+1}: {statuses[k][i]}: {json.dumps(x,ensure_ascii=False)}')
    lines+=['Unknown context: '+(', '.join(k for k in keys if 'unknown' in statuses[k]) or 'none'),'','Pairwise similarity:','Run A  Run B    Jaccard (%)    Weighted overlap (%)    Top20 overlap']
    for m in pairs: lines.append(f'{m["run_a"]:5}  {m["run_b"]:5}  {m["jaccard_pct"]:13.6f}  {m["weighted_overlap_pct"]:22.6f}  {m["top20_overlap"]:15}')
    for metric in ('jaccard_pct','weighted_overlap_pct','top20_overlap'):
        vals=[m[metric] for m in pairs]; lines.append(f'{metric}: mean={statistics.mean(vals):.6f}, min={min(vals):.6f}, max={max(vals):.6f}')
    def section(title,rows,key):
        lines.extend(['',title,f'{key:36} {"Present":>8} {"Mean (%)":>12} {"SD (pp)":>12} {"CV (%)":>12}'])
        for r in rows: lines.append(f'{r[key]:36} {r["runs_present"]:8} {r["mean_pct"]:12.6f} {r["stddev_pp"]:12.6f} {r["cv_pct"]:12.6f}')
    section('Top 20 functions by mean weight:',functions[:20],'function')
    if subs:
        lines.append('Subsystem weighted coverage by run: '+', '.join(f'{v:.6f}%' for v in coverage)); section('Subsystem stability:',subs,'subsystem')
    else: lines.extend(['','Subsystem stability unavailable:']+[x['reason'] for x in unavailable])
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

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,KeyError) as e: sys.exit(f'ERROR: {e}')

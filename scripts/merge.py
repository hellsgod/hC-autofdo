# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
import sys, pathlib, re, subprocess, math
from fractions import Fraction
run=pathlib.Path(sys.argv[1]); tool=sys.argv[2]; names=['kernel','llvm','schbench','desktop']; targets=list(map(int,sys.argv[3:7])); label=sys.argv[7] if len(sys.argv)>7 else ""; sums=[]; lines=[]
if len(targets)!=4 or min(targets)<0 or not any(targets): sys.exit("Invalid weights")
selected=[(n,t) for n,t in zip(names,targets) if t>0]
names,targets=map(list,zip(*selected))
for n in names:
 if not (run/'profiles'/f'{n}.afdo').is_file(): sys.exit(f'Missing profile: {n}')
 rows=re.findall(r'^Function:\s+(\S+)\s+(\d+)',(run/'analysis'/f'{n}.txt').read_text(),re.M)
 s=sum(int(v) for _,v in rows)
 if not s: sys.exit(f'Empty profile: {n}')
 sums.append(s); lines.append(f'{n}: {len(rows)} records, {len({f for f,v in rows if int(v)>0})} unique positive names, {s} total samples')
r=[Fraction(t,s) for t,s in zip(targets,sums)]; scale=32/min(r); weights=[max(1,round(x*scale)) for x in r]; g=math.gcd(*weights); weights=[w//g for w in weights]; total=sum(w*s for w,s in zip(weights,sums))
args=[tool,'merge','--sample']
for n,w,s,t in zip(names,weights,sums,targets):
 args.append(f'--weighted-input={w},{run}/profiles/{n}.afdo'); lines.append(f'{n}: x{w}, {100*w*s/total:.3f}% (target {100*t/sum(targets):.3f}%)')
stem='hC'+('-'+label if label else ''); out=run/(stem+'.afdo.partial'); subprocess.run(args+['-o',str(out)],check=True); out.replace(run/(stem+'.afdo')); lines.append(f'Expected weighted total: {total}'); 
lines.append('\nRecording quality (perf; distinct from LLVM sample weights):')
for n in names:
 q=run/'analysis'/f'perf-stats-{n}.txt'
 lines.append(f'{n}: '+(q.read_text().strip() if q.is_file() else 'not analyzed; run analyze'))
(run/('summary'+('-'+label if label else '')+'.txt')).write_text('\n'.join(lines)+'\n'); print('\n'.join(lines))

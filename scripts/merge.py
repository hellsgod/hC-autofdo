# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
import sys, pathlib, re, subprocess, math
from fractions import Fraction
from profile_stats import read_profile, summarize
run=pathlib.Path(sys.argv[1]); tool=sys.argv[2]; names=['kernel','llvm','schbench','desktop','gaming']; targets=list(map(int,sys.argv[3:8])); label=sys.argv[8] if len(sys.argv)>8 else ""; sums=[]; lines=[]
if len(targets)!=5 or min(targets)<0 or not any(targets): sys.exit("Invalid weights")
selected=[(n,t) for n,t in zip(names,targets) if t>0]
names,targets=map(list,zip(*selected))
for n in names:
 if not (run/'profiles'/f'{n}.afdo').is_file(): sys.exit(f'Missing profile: {n}')
 records, counts=read_profile(run/'analysis'/f'{n}.txt')
 s=sum(counts.values())
 if not s: sys.exit(f'Empty profile: {n}')
 sums.append(s); lines.append(f'{n}: {records} records, {sum(v>0 for v in counts.values())} unique positive names, {s} total samples')
r=[Fraction(t,s) for t,s in zip(targets,sums)]; scale=32/min(r); weights=[max(1,round(x*scale)) for x in r]; g=math.gcd(*weights); weights=[w//g for w in weights]; total=sum(w*s for w,s in zip(weights,sums))
args=[tool,'merge','--sample']
for n,w,s,t in zip(names,weights,sums,targets):
 args.append(f'--weighted-input={w},{run}/profiles/{n}.afdo'); lines.append(f'{n}: x{w}, {100*w*s/total:.3f}% (target {100*t/sum(targets):.3f}%)')
stem='hC'+('-'+label if label else ''); out=run/(stem+'.afdo.partial'); subprocess.run(args+['-o',str(out)],check=True); out.replace(run/(stem+'.afdo')); lines.append(f'Expected weighted total: {total}'); 
lines.append('\nRecording quality (perf; distinct from LLVM sample weights):')
for n in names:
 q=run/'analysis'/f'perf-stats-{n}.txt'
 lines.append(f'{n}: '+(q.read_text().strip() if q.is_file() else 'not analyzed; run analyze'))
for n in names:
 lines.append(f'\nFunction-level analysis: {n} (LLVM sample weights)')
 lines.append(summarize(run/'analysis'/f'{n}.txt', run/'analysis'/('profile-stats-'+('gaming-workload' if n=='gaming' else n))).rstrip())
final_label=label or 'merged'
raw=run/'analysis'/f'profile-{final_label}.txt'
with raw.with_suffix('.txt.partial').open('w') as f:
 subprocess.run([tool,'show','--sample','--all-functions',str(run/(stem+'.afdo'))],stdout=f,check=True)
raw.with_suffix('.txt.partial').replace(raw)
lines.append(f'\nFunction-level analysis: {stem}.afdo (LLVM sample weights)')
lines.append(summarize(raw,run/'analysis'/f'profile-stats-{final_label}').rstrip())
(run/('summary'+('-'+label if label else '')+'.txt')).write_text('\n'.join(lines)+'\n'); print('\n'.join(lines))

# SPDX-License-Identifier: GPL-3.0-or-later
"""Combine validated game profiles independently of recording density."""
from pathlib import Path
import re,sys,subprocess
from merge import factors,atomic
from profile_stats import read_profile
from recording_quality import describe

def stats(run):
    folder=run/'analysis'
    totals=[0]*5
    for game in ('gaming','ue5'):
        path=folder/f'perf-stats-{game}.txt'
        raw=path.read_text()
        if game=='gaming':
            atomic(folder/'perf-stats-xonotic.txt',raw)
        m=re.search(r'perf samples: (\d+); THROTTLE: (\d+); UNTHROTTLE: (\d+); LOST records: (\d+); LOST_SAMPLES records: (\d+)',raw)
        if not m or not int(m[1]):
            raise ValueError('No verified samples for '+game)
        totals=[a+int(b) for a,b in zip(totals,m.groups())]
    text='perf samples: {}; THROTTLE: {}; UNTHROTTLE: {}; LOST records: {}; LOST_SAMPLES records: {}'.format(*totals)
    atomic(folder/'perf-stats-gaming.txt',describe(text,'gaming')+'\n')

def combine(run,tool,pct):
    targets=[100-pct,pct]
    if min(targets)<1:
        raise ValueError('Invalid UE5 share')
    games=['xonotic','ue5']
    files=[run/'profiles'/f'{n}.afdo' for n in games]
    sums=[]
    for name,src in zip(games,files):
        dump=run/'analysis'/f'{name}.txt'
        with dump.open('w') as out:
            subprocess.run([tool,'show','--sample','--all-functions',src],stdout=out,check=True)
        sums.append(sum(read_profile(dump)[1].values()))
    if min(sums)<=0:
        raise ValueError('Empty game profile')
    weights=factors(targets,sums)
    total=sum(w*s for w,s in zip(weights,sums))
    tmp=run/'profiles/gaming.afdo.partial'
    subprocess.run([tool,'merge','--sample',*[f'--weighted-input={w},{p}' for w,p in zip(weights,files)],'-o',tmp],check=True)
    with (run/'analysis/game-check.txt').open('w') as out:
        subprocess.run([tool,'show','--sample','--all-functions',tmp],stdout=out,check=True)
    if sum(read_profile(run/'analysis/game-check.txt')[1].values())!=total:
        raise ValueError('Game profile weight mismatch')
    (run/'analysis/game-check.txt').unlink()
    summary=''.join(f'{g}: x{w}, {100*w*s/total:.3f}% (target {t}%)\n' for g,w,s,t in zip(games,weights,sums,targets))
    print('Within Gaming\n'+summary)
    atomic(run/'analysis/game-mix.txt',summary)
    tmp.replace(run/'profiles/gaming.afdo')

if __name__=='__main__':
    if sys.argv[1]=='stats': stats(Path(sys.argv[2]))
    else: combine(Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]))

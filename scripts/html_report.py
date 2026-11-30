# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Standalone offline reports from existing analysis files; no LLVM required."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from compare import load, context, subsystem_comparison


def run_data(run):
    profiles = {}
    for path in sorted((run/'analysis').glob('profile-stats-*.tsv')):
        label = path.stem.removeprefix('profile-stats-')
        counts = load(run, label)
        ctx = context(run, label)
        total = sum(counts.values())
        sub = subsystem_comparison(run,run,label,label,counts,counts,ctx,ctx)
        profiles[label] = dict(context=ctx, total=str(total), functions=[dict(rank=i,function=n,samples=str(w),share_pct=100*w/total) for i,(n,w) in enumerate(sorted(counts.items(),key=lambda x:(-x[1],x[0])),1)], subsystems=sub)
    if not profiles:
        raise ValueError('No profile statistics found; run profile-stats first')
    return dict(kind='run',name=run.name,profiles=profiles)


def redact(data):
    # Conservative allowlist for shared reports: omit all context and run names.
    if data['kind']=='run':
        data['name']='Redacted run'
        for p in data['profiles'].values():
            p['context']={}
            if p['subsystems']['status']!='available': p['subsystems']['reason']='Subsystem analysis unavailable'
    else:
        d=data['comparison']; data['name']='Redacted comparison'
        for k in ('context_status','context_differences','unknown_context','not_applicable_context'): d.pop(k,None)
        for k in ('profile_a','profile_b'):
            if k in d: d[k]={'label':d[k]['label'],'run':'Run '+k[-1].upper(),'context':{}}
        if 'runs' in d: d['runs']=[{'id':r['id'],'context':{}} for r in d['runs']]
        for k in ('subsystems','subsystem_comparison'):
            if k in d and d[k]['status']!='available':
                d[k].pop('reasons',None); d[k]['reason']='Subsystem analysis unavailable'
    return data


def generate(source, output=None, private=False):
    source=Path(source)
    if source.is_dir() and (source/'multi-comparison.json').is_file(): source=source/'multi-comparison.json'
    elif source.is_dir() and (source/'comparison.json').is_file(): source=source/'comparison.json'
    if source.is_file():
        d=json.loads(source.read_text())
        if d.get('schema_version')!=1 or 'functions' not in d: raise ValueError('Unsupported comparison schema')
        data=dict(kind='multi' if 'pairs' in d else 'pair',name=source.parent.name,comparison=d)
        # Preserve integer weights beyond JavaScript's safe integer range.
        def exact(obj):
            if isinstance(obj,dict):
                for k,v in obj.items():
                    if isinstance(v,int) and not isinstance(v,bool) and (k.startswith('samples') or k.startswith('total_weight')): obj[k]=str(v)
                    else: exact(v)
            elif isinstance(obj,list):
                for v in obj: exact(v)
        exact(d)
        default=source.parent/'report.html'
    else:
        data=run_data(source); default=source/'report.html'
    if private: redact(data)
    output=Path(output) if output else default.with_name('report-redacted.html') if private else default
    if output.suffix.lower()!='.html': raise ValueError('Output must have .html extension')
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template=Path(__file__).with_name('report_template.html').read_text()
    html=template.replace('/*__REPORT_DATA__*/',payload,1)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=output.parent,delete=False) as f:
        temp=Path(f.name)
        try: f.write(html); f.close(); os.replace(temp,output)
        finally: temp.unlink(missing_ok=True)
    print(f'HTML report: {output}')
    return output


def optional(source):
    try: generate(source)
    except Exception as e: print(f'WARNING: HTML report failed; analysis unchanged: {e}',file=sys.stderr)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('source',type=Path); p.add_argument('--output',type=Path); p.add_argument('--redact',action='store_true'); a=p.parse_args(); generate(a.source,a.output,a.redact)

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,KeyError,TypeError) as e: sys.exit(f'ERROR: {e}')

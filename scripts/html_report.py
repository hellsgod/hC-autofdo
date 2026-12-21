# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Standalone offline reports from existing analysis files; no LLVM required."""
import argparse
import knowledge
import re
import recording_quality as quality
import json
import os
import sys
import tempfile
from pathlib import Path
from compare import METRIC_LABELS, load, context, subsystem_comparison


def safe_paths(entry):
    # Only include source-tree relative paths for resolved symbols. Never copy addresses.
    from subsystems import ROOTS
    paths=entry.get('paths')
    if entry.get('status') not in ('unique','same_subsystem') or not isinstance(paths,list):
        return []
    return sorted({p for p in paths if isinstance(p,str) and p.partition('/')[0] in ROOTS
                   and re.fullmatch(r'[a-z_]+/(?:[a-zA-Z0-9_+.-]+/)*[a-zA-Z0-9_+.-]+',p)
                   and not {'.','..'}.intersection(p.split('/'))})


def explanation_coverage(rows):
    """Rows are in profile rank order. Keep LLVM weights exact until division."""
    total = weight = count = top = 0
    for index, row in enumerate(rows):
        samples = int(row['samples'])
        total += samples
        if row['function'] in knowledge.FUNCTIONS:
            weight += samples
            count += 1
            top += index < 20
    return dict(weight=str(weight), count=count, top=top,
                share_pct=100 * weight / total if total else None)


def run_data(run):
    profiles = {}
    for path in sorted((run/'analysis').glob('profile-stats-*.tsv')):
        label = path.stem.removeprefix('profile-stats-')
        counts = load(run, label)
        ctx = context(run, label)
        if ctx.get('GAMING_PLAN')=='mixed':
            mix=run/'analysis/game-mix.txt'
            if mix.is_file():
                ctx['game_mix']=mix.read_text().strip()
            for game in ('xonotic','ue5'):
                q=run/'analysis'/f'perf-stats-{game}.txt'
                ctx['recording_quality'][game]=q.read_text() if q.exists() else None
            ctx['recording_quality'].pop('gaming',None)
        total = sum(counts.values())
        verified={}
        sub = subsystem_comparison(run,run,label,label,counts,counts,ctx,ctx,verified=verified)
        profiles[label] = dict(context=ctx, total=str(total), functions=[dict(rank=i,function=n,samples=str(w),share_pct=100*w/total) for i,(n,w) in enumerate(sorted(counts.items(),key=lambda x:(-x[1],x[0])),1)], subsystems=sub)
        if sub['status']=='available':
            for row in profiles[label]['functions']:
                entry=verified[row['function']]
                row.update(subsystem=entry['subsystem'],resolution=entry['status'],sources=safe_paths(entry))
    if not profiles:
        raise ValueError('No profile statistics found; run profile-stats first')
    return dict(kind='run',name=run.name,profiles=profiles)


def redact(data):
    # Conservative allowlist for shared reports: omit all context and run names.
    if data['kind']=='run':
        data['name']='Redacted run'
        for p in data['profiles'].values():
            p['context']={}
            for row in p['functions']:
                row.pop('sources',None)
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


def prepare_quality(data):
    """Derive ratings after redaction, including for older comparison JSON."""
    if data['kind']=='run':
        groups=data['profiles'].values()
    else:
        d=data['comparison']
        groups=d['runs'] if data['kind']=='multi' else [d['profile_a'],d['profile_b']]
    for group in groups:
        c=group.get('context') or {}
        entries=c.pop('recording_quality',None) or {}
        c['quality_checks']=[dict(key=name,raw=quality.describe(value,name) if value else '',
                                  **quality.assess(value)) for name,value in entries.items()]
    data['quality_policy']=quality.POLICY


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
    prepare_quality(data)
    if data["kind"] == "pair":
        from pair_overview import overview
        data["overview"] = overview(data["comparison"])
    if data['kind'] == 'run':
        for profile in data['profiles'].values():
            profile['explanations'] = explanation_coverage(profile['functions'])
    data['guide']=dict(areas=knowledge.AREAS,symbols=knowledge.FUNCTIONS,
                       projects=knowledge.PROJECTS,legacy=knowledge.LEGACY)
    output=Path(output) if output else default.with_name('report-redacted.html') if private else default
    if output.suffix.lower()!='.html': raise ValueError('Output must have .html extension')
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template=Path(__file__).with_name('report_template.html').read_text()
    version=Path(__file__).resolve().parents[1].joinpath('VERSION').read_text().strip()
    from html import escape
    html=template.replace('/*__METRIC_LABELS__*/',json.dumps(METRIC_LABELS)).replace('__HC_VERSION__',escape(version)).replace('/*__REPORT_DATA__*/',payload,1)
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
    p=argparse.ArgumentParser(prog='autofdo.sh report',description='Create or refresh an offline HTML report from saved analysis.')
    p.add_argument('source',type=Path,help='Run directory, comparison directory or comparison JSON')
    p.add_argument('--output',type=Path,help='Destination HTML file (default: report.html or report-redacted.html)')
    p.add_argument('--redact',action='store_true',help='Remove run identifiers and recording context. Review the report before sharing.')
    a=p.parse_args()
    generate(a.source,a.output,a.redact)

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,KeyError,TypeError) as e: sys.exit(f'ERROR: {e}')

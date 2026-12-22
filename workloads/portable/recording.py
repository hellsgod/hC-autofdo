# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional desktop-only recording using hC-AutoFDO's existing lifecycle."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
STATS = 'analysis/profile-stats-desktop.tsv'
SOURCES = ('io_stats.py','applications.py','navigation.py','portable.py','background.py','browser.js','tasks.sh','recording.py','office.py','office_uno.py','documents/document.odt','documents/document.odg')


def options(p):
    g = p.add_argument_group('optional AutoFDO recording')
    g.add_argument('--perf', action='store_true', help='use hC-AutoFDO for check or run (six full cycles by default)')
    g.add_argument('--hc-dir', type=Path, help='trusted hC-AutoFDO v2.3.2, v2.4.0 or v2.5.0 checkout (default ~/hC-autofdo)')
    g.add_argument('--reference', help='run directory, latest (development-release) or latest-balanced (same CPU and kernel build)')
    g.add_argument('--period',type=int, help='desktop sampling period (reference period or 50009)')
    g.add_argument('--poll',choices=('off','keep'),help='temporarily disable POLL (default) or leave unchanged')


def settings(run):
    # Reference files are data. Never evaluate Bash from a reference run.
    values = {}
    for line in (run/'config.conf').read_text().splitlines():
        key,sep,value = line.partition('=')
        if sep and key in ('PRESET','PERIOD_DESKTOP','PERF_EVENT','PERF_EVENT_OPTION',
                           'DESKTOP_BROWSER','DESKTOP_DURATION','DESKTOP_ENABLE_BRAVE'):
            fields = shlex.split(value)
            if len(fields)==1:
                values[key] = fields[0]
    for line in (run/'metadata.txt').read_text().splitlines():
        if re.fullmatch('[a-fA-F0-9]{40}',line):
            values['build_id'] = line.lower()
        if line.startswith(('Model name:', 'Modellname:')):
            values['cpu'] = line.split(':',1)[1].strip()
        if line.startswith('CPUIDLE_POLL_desktop='):
            values['poll'] = line.split('=',1)[1]
    if not (run/STATS).is_file() or not (run/STATS).stat().st_size:
        raise ValueError(f'Missing desktop statistics in {run}')
    return values


def reference(hc,choice):
    if not choice:
        return None,{}
    if choice not in ('latest','latest-balanced'):
        folder=Path(choice).expanduser().resolve()
        return folder,settings(folder)
    preset_name = 'balanced' if choice=='latest-balanced' else 'development-release'
    build=subprocess.check_output([sys.executable,str(hc/'scripts/buildid.py')],text=True).strip().lower()
    cpu=next((s.split(':',1)[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines()
              if s.startswith('model name') and ':' in s),None)
    matches=[]
    for run in (hc/'runs').glob('*'):
        try:
            values=settings(run)
            if (cpu and build and values.get('cpu')==cpu and values.get('build_id')==build
                    and values.get('PRESET')==preset_name):
                matches.append(((run/'config.conf').stat().st_mtime_ns,run,values))
        except (ValueError,OSError):
            continue
    if not matches:
        raise RuntimeError(f'No {preset_name} desktop reference with matching CPU and Build ID. '
                           'Choose --reference /path/to/run explicitly or omit --reference to record only.')
    _,folder,values=max(matches)
    return folder,values


def parameters(args,ref):
    period=args.period if args.period is not None else int(ref.get('PERIOD_DESKTOP','50009'))
    if not 1 <= period <= 2147483647:
        raise ValueError('Invalid sampling period')
    # Only use the two built-in kernel events, never arbitrary arguments from a snapshot.
    events = {'RETIRED_TAKEN_BRANCH_INSTRUCTIONS:k':'--pfm-events',
              'br_inst_retired.near_taken:k':'-e'}
    event=ref.get('PERF_EVENT','auto')
    option=ref.get('PERF_EVENT_OPTION','auto')
    if ref and (event not in events or events[event]!=option):
        raise ValueError('Unsupported reference event. Omit --reference to record with CPU detection.')
    return period,event,option


def workload(args):
    command=[sys.executable,str(ROOT/'portable.py'),'run','--cycles',str(args.cycles),
             '--browser',args.browser,'--media',str(args.media),'--data',str(args.data),
             '--scratch',str(args.scratch)]
    command.extend(['--apps',getattr(args,'apps','off')])
    command.extend(['--office',args.office])
    command.extend(['--uno','required' if getattr(args,'uno_python',None) else args.uno])
    if args.no_media:
        command.append('--no-media')
    else:
        command.extend(['--media-mode',args.media_mode])
    for attr in ('no_gpu','no_background','no_navigation','quick','no_io_diagnostics'):
        if getattr(args,attr,False):
            command.append('--'+attr.replace('_','-'))
    if not args.no_background and not getattr(args,'no_navigation',False):
        import navigation
        command.extend(['--navigation-passes',str(getattr(args,'navigation_passes',navigation.DEFAULT_PASSES))])
        if getattr(args,'navigation_delay',None) is not None:
            command.extend(['--navigation-delay',str(args.navigation_delay)])
    # hC copies this wrapper into the run. Never silently resume with changed code.
    digests = ''.join(f'{hashlib.sha256((ROOT/f).read_bytes()).hexdigest()}  {f}\n' for f in SOURCES)
    return f"""#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
VERSION=0.5.3
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
cd -- {shlex.quote(str(ROOT))}
sha256sum --check --status - <<'FILES' || {{ echo 'Portable source changed. Restore the original version.' >&2; exit 1; }}
{digests}FILES
exec {shlex.join(command)} --output "$here/portable"
"""


def preset(args,wrapper,period,event,option):
    duration=args.planned
    values=dict(WEIGHT_KERNEL=0,WEIGHT_LLVM=0,WEIGHT_SCHBENCH=0,WEIGHT_DESKTOP=100,WEIGHT_GAMING=0,
        DESKTOP_SCRIPT=str(wrapper),DESKTOP_DURATION=duration,PERIOD_DESKTOP=period,
        PERF_EVENT=event,PERF_EVENT_OPTION=option,DISABLE_IDLE_POLLING=str(args.poll!='keep').lower(),
        DESKTOP_KWIN_MODE='disabled',DESKTOP_INPUT_BACKEND='browser-js',
        BRAVE_BIN=args.exe,DESKTOP_BROWSER=args.browser,DESKTOP_ENABLE_BRAVE='true',DESKTOP_ENABLE_SMARTGIT='false',
        DESKTOP_ENABLE_WRITER=str(args.office in ('both','writer') or getattr(args,'apps','off') in ('both','editor')).lower(),
        DESKTOP_ENABLE_DRAW=str(args.office in ('both','draw')).lower(),DESKTOP_ENABLE_PERSISTENT='true',
        DESKTOP_ENABLE_MEDIA=str(not args.no_media).lower(),DESKTOP_MEDIA_HWDEC='no' if args.media_mode in ('disabled','software') else 'auto-safe',
        DESKTOP_MEDIA_SECONDS=5 if args.quick else 20,DESKTOP_ENABLE_NETWORK=str(not args.no_background).lower(),
        DESKTOP_ENABLE_VULKAN=str(not args.no_gpu).lower(),DESKTOP_ENABLE_OPENGL=str(not args.no_gpu).lower(),
        DESKTOP_GPU_RESOLUTION='1280x720',DESKTOP_VULKAN_SECONDS=10 if args.quick else 40,
        DESKTOP_OPENGL_SECONDS=10 if args.quick else 40)
    return ''.join(f'{k}={shlex.quote(str(v))}\n' for k,v in values.items())


def invoke(hc,cmd,**env):
    environ=os.environ.copy()
    for key in ('HC_TUI_RESULT','HC_AUTOFDO_INHIBITED'):
        environ.pop(key,None)
    environ.update(env)
    proc=subprocess.Popen([str(hc/'autofdo.sh'),*cmd],cwd=hc,env=environ)
    def forward(sig,_):
        if proc.poll() is None:
            proc.send_signal(sig)
    old={sig:signal.signal(sig,forward) for sig in (signal.SIGTERM,signal.SIGHUP)}
    try:
        while True:
            try:
                rc=proc.wait()
                break
            except KeyboardInterrupt:
                # The foreground group including perf already received Ctrl+C.
                continue
    finally:
        for sig,handler in old.items():
            signal.signal(sig,handler)
    if rc:
        raise RuntimeError(f'hC-AutoFDO {cmd[0]} exited with {rc}. See output above.')


def profile(args):
    hc=(args.hc_dir or Path.home()/'hC-autofdo').expanduser().resolve()
    if not (hc/'autofdo.sh').is_file() or not (hc/'presets').is_dir():
        raise RuntimeError(f'Pass --hc-dir pointing to hC-AutoFDO v2.3.2, v2.4.0 or v2.5.0. Checked {hc}')
    version=(hc/'VERSION').read_text().strip()
    if version not in ('2.3.2','2.4.0','2.5.0'):
        raise RuntimeError(f'Expected hC-AutoFDO 2.3.2, 2.4.0 or 2.5.0, found {version}.')
    args.browser='chromium' if Path(args.exe).name=='chromium' else 'brave'
    ref,cfg=reference(hc,args.reference)
    period,event,option=parameters(args,cfg)
    print(f'AutoFDO {version} | desktop only | {args.cycles} cycle(s) | period {period} | event {event} | POLL {args.poll or "off"}')
    if ref:
        print(f'Reference A: {ref} [desktop] | POLL {cfg.get("poll","unknown")}')
        for key,expected in [('DESKTOP_BROWSER',args.browser),('PERIOD_DESKTOP',str(period)),
                             ('DESKTOP_DURATION',str(args.planned)),('poll','Disabled' if args.poll!='keep' else None)]:
            actual=cfg.get(key)
            if expected and actual!=expected:
                print(f'WARNING: reference {key}={actual or "unknown"}, requested {expected}')
    print('Recording uses hC-AutoFDO sudo, temporary perf permissions, inhibition and POLL cleanup.',flush=True)
    with tempfile.TemporaryDirectory(prefix='hc-portable-') as tmp:
        wrapper=Path(tmp)/'desktop-portable.sh'
        wrapper.write_text(workload(args))
        result=Path(tmp)/'result'
        with tempfile.NamedTemporaryFile('w',dir=hc/'presets',prefix='portable-',suffix='.conf',
                                         delete=False) as out:
            config=Path(out.name)
        try:
            config.write_text(preset(args,wrapper,period,event,option))
            if args.action=='check':
                invoke(hc,['check','--preset',config.stem])
                return 0
            try:
                invoke(hc,['all','--preset',config.stem],HC_TUI_RESULT=str(result))
            finally:
                if result.exists():
                    print('hC run:',result.read_text(),flush=True)
            run=Path(result.read_text()).resolve()
        finally:
            config.unlink(missing_ok=True)
    if run.parent!=(hc/'runs').resolve() or not (run/STATS).is_file():
        raise RuntimeError('Missing desktop analysis. Check hC run output.')
    reports=sorted((run/'portable').glob('*/summary.json'))
    if not reports:
        raise RuntimeError('No portable summary. Verify that the workload finished.')
    summary=json.loads(reports[-1].read_text())
    if summary.get('status') not in ('complete','review') or summary.get('cycles')!=args.cycles:
        raise RuntimeError('Incomplete portable session. Comparison skipped.')
    if summary['status']=='review':
        print('WARNING: Review portable warnings before interpreting this recording.')
    (run/'portable'/'recording.json').write_text(json.dumps(dict(
        reference=str(ref) if ref else None,period=period,poll=args.poll or 'off',
        navigation_passes=summary.get('navigation_passes'),
        navigation_delay_s=summary.get('navigation_delay_s'),
        navigation_enabled=summary.get('navigation_enabled'),navigation_stats=summary.get('navigation_stats'),
        apps=args.apps,app_tools=summary.get('app_tools'),app_counts=summary.get('app_counts'),
        office=args.office,uno_policy=args.uno,uno_stats=summary.get('uno_stats'),
        uno_fallback=summary.get('uno_fallback'),planned_s=args.planned,cycles=args.cycles,summary=str(reports[-1].relative_to(run)),
        data=str(args.data),scratch=str(args.scratch),media=str(args.media)),indent=2)+'\n')
    print('Portable summary:',reports[-1])
    print('Individual profile:',run/'profiles/desktop.afdo')
    if ref:
        out=hc/'comparisons'/('plasma-vs-portable-'+run.name)
        invoke(hc,['compare',str(ref),str(run),'--profile-a','desktop','--profile-b','desktop','--output',str(out)])
        print('Comparison:',out/'report.html' if (out/'report.html').exists() else out)
    return 0

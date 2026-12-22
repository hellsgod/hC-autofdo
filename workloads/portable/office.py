# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch private LibreOffice instances on bundled test documents."""
import asyncio
import json
import secrets
import subprocess
import sys
import time
from office_uno import PAGES, targets
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent
DOCS = {'writer':'documents/document.odt', 'draw':'documents/document.odg'}


def selected(mode):
    if mode == 'off':
        return ()
    return tuple(DOCS) if mode == 'both' else (mode,)


def preflight(mode):
    if mode == 'off':
        return None
    exe = shutil.which('libreoffice') or shutil.which('soffice')
    if not exe:
        raise RuntimeError('Install LibreOffice or select --office off.')
    for app in selected(mode):
        doc = ROOT/DOCS[app]
        if not doc.is_file() or not doc.stat().st_size:
            raise RuntimeError(f'Missing bundled document: {doc}')
    print('LibreOffice:',exe,'| mode:',mode)
    return str(Path(exe).absolute())


def schedule(steps,mode,quick):
    apps = selected(mode)
    if not apps:
        return steps
    if not quick and len(steps)==1 and len(apps)==2:
        return [('browser',4),('writer',12),('browser',4),('draw',12),('browser',4)]
    result = []
    count = 0
    # Keep the first background round anchored to browser startup. In full
    # cycles split up to four 36s browser blocks into 12s / 12s / 12s.
    for name,seconds in steps:
        if name != 'browser':
            result.append((name,seconds))
            continue
        if quick:
            result.append((name,seconds))
            # Run both even if media and GPU were disabled for an office test.
            for app in apps if count == 0 else ():
                result.extend([(app,8),('browser',seconds)])
            count += 1
        elif count < 4:
            result.extend([('browser',12),(apps[count % len(apps)],12),('browser',seconds-24)])
            count += 1
        else:
            result.append((name,seconds))
    return result


async def run(exe,app,seconds,row,log,launch,stop,source=None):
    # A distinct UserInstallation prevents forwarding to an existing desktop
    # instance. Every source document remains read-only to the workload.
    with tempfile.TemporaryDirectory(prefix='hc-office-') as tmp:
        work = Path(tmp).resolve()
        source = source or ROOT/DOCS[app]
        doc = work/source.name
        shutil.copyfile(source,doc)
        lock = work/('.~lock.'+doc.name+'#')
        argv = [exe,'-env:UserInstallation='+(work/'profile').as_uri(),
                '--norestore','--nologo']
        if app.startswith('editor-'):
            argv.extend(['--writer','--infilter=Text (encoded):UTF8,LF,,'])
        else:
            argv.append('--'+app)
        argv.append(str(doc))
        row.update(document=source.name,log=log.name,lock_confirmed=False)
        proc = await spawn_private(argv,log,launch,stop)
        try:
            try:
                rc = await asyncio.wait_for(proc.wait(),seconds)
            except TimeoutError:
                # One check per launch, with no polling during the phase.
                row['lock_confirmed'] = lock.is_file() and lock.stat().st_size > 0
                if not row['lock_confirmed'] or proc.returncode is not None:
                    raise RuntimeError(f'{app}: document lock unconfirmed. Check {log.name} and LibreOffice file locking.')
                row['stop'] = 'scheduled'
            else:
                raise RuntimeError(f'{app} exited early (exit {rc}). See {log.name}')
        finally:
            await stop(proc)
            row['exit_code'] = proc.returncode


def detect(mode,policy):
    if mode=='off' or policy=='off':
        return None
    for python in dict.fromkeys(('/usr/bin/python3',sys.executable)):
        try:
            probe=subprocess.run([python,'-I',str(ROOT/'office_uno.py'),'--check'],
                                 timeout=5,capture_output=True,text=True)
        except (OSError,subprocess.TimeoutExpired):
            continue
        if probe.returncode==0:
            print('UNO:',python,probe.stdout.strip())
            return python
    if policy=='required':
        raise RuntimeError('Python UNO unavailable. Check system LibreOffice and Python or use --uno off.')
    return None


def collect(path,row,app):
    events=[]
    if path.is_file():
        for line in path.read_text(errors='replace').splitlines():
            if line.startswith('HCUNO '):
                try:
                    events.append(json.loads(line[6:]))
                except ValueError:
                    continue
    pages=[e['page'] for e in events if e['event']=='confirmed']
    attempts=sum(e['event']=='attempt' for e in events)
    last=events[-1] if events else {}
    row.update(uno_pages=pages,uno_failed=attempts-len(pages),
               uno_unattempted=len(targets(app))-attempts,uno_closed=last.get('event')=='closed',
               uno_cpu_s=last.get('cpu_s'),uno_last_event=last.get('event','none'))


async def spawn_private(argv,log,launch,stop):
    task=asyncio.create_task(launch(argv,log))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await stop(await task)
        raise


async def interactive(exe,python,app,seconds,row,log,launch,stop,source=None):
    with tempfile.TemporaryDirectory(prefix='hc-office-') as tmp:
        work=Path(tmp).resolve()
        source=source or ROOT/DOCS[app]
        doc=work/source.name
        shutil.copyfile(source,doc)
        pipe='pipe,name=hc'+secrets.token_hex(16)+';urp;'
        trace=log.with_suffix('.uno.log')
        row.update(document=doc.name,log=log.name,uno_log=trace.name,uno=True)
        argv=[exe,'-env:UserInstallation='+(work/'profile').as_uri(),
              '--nodefault','--norestore','--nologo','--accept='+pipe]
        deadline=time.monotonic()+seconds
        proc=await spawn_private(argv,log,launch,stop)
        helper=None
        try:
            cmd=[python,'-I',str(ROOT/'office_uno.py'),app,str(doc),pipe,str(deadline)]
            helper=await spawn_private(cmd,trace,launch,stop)
            try:
                rc=await asyncio.wait_for(helper.wait(),max(.1,deadline+5-time.monotonic()))
            except TimeoutError:
                row['uno_timeout']=True
                raise RuntimeError(f'{app} UNO timed out. See {trace.name}')
            collect(trace,row,app)
            if rc or not row['uno_closed'] or row['uno_pages']!=list(targets(app)) or row['uno_failed']:
                raise RuntimeError(f"{app} UNO failed ({row['uno_last_event']}). See {trace.name}")
            row['stop']='uno-close'
            try:
                await asyncio.wait_for(proc.wait(),1)
            except TimeoutError:
                row['stop']='uno-close+cleanup'
        finally:
            try:
                if helper and helper.returncode is None:
                    await stop(helper)
            finally:
                await stop(proc)
                row['exit_code']=proc.returncode
                collect(trace,row,app)

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone hC Portable Desktop workload for Wayland."""
import argparse
import asyncio
import functools
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

import applications
import background
import navigation
import recording
import office

ROOT = Path(__file__).resolve().parent
VERSION = '0.5.3'
HTML = """<!doctype html><meta charset=utf-8><title>hC Desktop</title>
<style>body{font:18px sans-serif;background:#fafafa;color:#172435}
article{padding:20px;border:1px solid #888}
.ball{width:40px;height:40px;background:teal;animation:move 3s infinite alternate}
.paused .ball{animation-play-state:paused}
@keyframes move{to{transform:translateX(300px)}}</style>
<main></main><script src="browser.js"></script>"""


@functools.lru_cache(maxsize=3)
def page(index):
    # Same document structure and size as the hC-AutoFDO test pages.
    color = ['teal', '#365c99', '#90482d'][index]
    return ('<div class="ball"></div>'+''.join(
        f'<article><h2>Page {index+1} · Section {j}</h2><p>'+('Desktop workload example. '*30)+
        f'</p><svg width="300" height="60"><rect width="250" height="40" fill="{color}"/></svg></article>'
        for j in range(150))).encode()


class Browser:
    """Loopback-only, single client, no filesystem or command endpoints."""
    def __init__(self):
        self.http_cpu = 0.0
        self.prefix = '/'+secrets.token_hex(18)+'/'
        self.state = {'id': 0, 'page': None}
        self.connected = asyncio.Event()
        self.reply = asyncio.Event()
        self.failed = asyncio.Event()
        self.writer = None

    async def start(self):
        self.server = await asyncio.start_server(self.handle, '127.0.0.1', 0, limit=8192)
        self.host = '127.0.0.1:'+str(self.server.sockets[0].getsockname()[1])
        return 'http://'+self.host+self.prefix

    async def close(self):
        self.server.close()
        if self.writer:
            self.writer.close()
        await self.server.wait_closed()

    async def handle(self, reader, writer):
        try:
            raw = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 5)
            begin = time.thread_time()
            line, *headers = raw.decode('latin1').split('\r\n')
            method, path, _ = line.split()
            if not path.startswith(self.prefix) or not any(
                    h.lower() == 'host: '+self.host for h in headers):
                return
            route = path[len(self.prefix):]
            head = b'HTTP/1.1 200 OK\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n'
            if method == 'GET' and route == 'events' and self.writer is None:
                self.writer = writer
                writer.write(head+b'Content-Type: text/event-stream\r\n\r\n: ready\n\n')
                await writer.drain()
                self.connected.set()
                await reader.read(1)
                return
            match = re.fullmatch(r'ack/(\d{1,9})/(\d{1,10})/(\d{1,12})/([01])', route)
            if method == 'POST' and match and int(match[1]) == self.state['id']:
                self.stats = dict(zip(('frames','pixels','hidden'),map(int,match.groups()[1:])))
                self.reply.set()
                body, mime = b'ok', b'text/plain'
            elif method == 'GET' and route == 'payload.bin':
                body, mime = background.PAYLOAD, b'application/octet-stream'
            elif method == 'GET' and route == '':
                body, mime = HTML.encode(), b'text/html'
            elif method == 'GET' and route == 'browser.js':
                body, mime = (ROOT/'browser.js').read_bytes(), b'text/javascript'
            elif method == 'GET' and re.fullmatch('page/[012]', route):
                body, mime = page(int(route[-1])), b'text/html'
            else:
                return
            writer.write(head+b'Content-Type: '+mime+b'; charset=utf-8\r\nConnection: close\r\nContent-Length: '+
                         str(len(body)).encode()+b'\r\n\r\n'+body)
            self.http_cpu += time.thread_time()-begin
            await writer.drain()
        except (ValueError, OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, TimeoutError):
            pass
        finally:
            if writer is self.writer:
                self.failed.set()
            writer.close()

    async def send(self, index):
        self.reply.clear()
        self.state = dict(id=self.state['id']+1, page=index)
        self.writer.write(('data: '+json.dumps(self.state)+'\n\n').encode())
        await self.writer.drain()
        try:
            await asyncio.wait_for(self.reply.wait(), 8)
        except TimeoutError:
            raise RuntimeError('Browser did not acknowledge '+('pause' if index is None else 'page load')+' within 8s.')
        return self.stats.copy()


def plan(args):
    browser, video, gpu = (6,5,10) if args.quick else (36,20,40)
    items = [('1080',video),('vulkan',gpu),('2160',video),('opengl',gpu)]
    steps = [('browser',browser)]
    for name,seconds in items:
        if (name.isdigit() and args.no_media) or (not name.isdigit() and args.no_gpu):
            continue
        steps += [(name,seconds),('browser',browser)]
    steps = office.schedule(steps,getattr(args,'office','off'),args.quick)
    return applications.schedule(steps,getattr(args,'apps','off'),args.quick)


def resolve(args):
    choices = {'auto':['brave','brave-browser','chromium'],
               'brave':['brave','brave-browser'], 'chromium':['chromium']}[args.browser]
    return next((shutil.which(c) for c in choices if shutil.which(c)),None)


def prepare(media):
    media.mkdir(parents=True,exist_ok=True)
    for res,size in [('1080','1920x1080'),('2160','3840x2160')]:
        dest = media/(res+'.mp4')
        if dest.exists():
            if not dest.is_file() or not dest.stat().st_size:
                raise RuntimeError(f'Check existing file {dest}')
            print('Reusing',dest)
            continue
        print('Generating',dest,flush=True)
        with tempfile.TemporaryDirectory(dir=media) as tmp:
            out = Path(tmp)/dest.name
            subprocess.run(['ffmpeg','-nostdin','-v','error','-stats','-f','lavfi','-i',
                f'testsrc2=size={size}:rate=60','-f','lavfi','-i','sine=frequency=440:sample_rate=48000',
                '-t','30','-c:v','libx264','-preset','fast','-pix_fmt','yuv420p','-crf','23',
                '-threads','4','-c:a','aac','-af','volume=0.03','-movflags','+faststart',str(out)],check=True)
            os.link(out,dest)


def check(args):
    missing = []
    mode = args.office
    if applications.enabled(args.apps, 'editor'):
        mode = 'both' if mode in ('draw','both') else 'writer'
    args.office_exe = office.preflight(mode)
    args.app_tools = applications.preflight(args.apps,args.office_exe)
    if args.app_tools:
        print('Application starts:', args.app_tools)
    args.uno_python = office.detect(mode,args.uno)
    args.uno_fallback = mode!='off' and args.uno=='auto' and not args.uno_python
    if args.uno_fallback:
        print('WARNING: Python UNO unavailable. Using launch-only office mode.')
    browser = resolve(args)
    print('Browser:',browser or 'missing')
    if not browser:
        missing.append('Brave or Chromium' if args.browser=='auto' else args.browser)
    if not os.getenv('WAYLAND_DISPLAY'):
        missing.append('active Wayland session')
    tools = [] if args.no_gpu else ['vkmark','glmark2-wayland','stdbuf']
    if not args.no_media:
        print('Media:',args.media,'| mode:',args.media_mode)
        tools.append('mpv')
        for res in ('1080','2160'):
            f = args.media/(res+'.mp4')
            if not f.is_file() or not f.stat().st_size:
                missing.append(f'{f} (run prepare)')
    if not args.no_background:
        tools.extend(background.TOOLS)
        background.check(args)
        print('File navigation:', 'disabled' if args.no_navigation else f'{args.navigation_passes} passes per round')
    missing.extend(tool for tool in tools if not shutil.which(tool))
    print('Cycle:', ' → '.join(f'{k} {s}s' for k,s in plan(args)))
    print('Planned activity:',sum(s for _,s in plan(args))*args.cycles,'seconds plus transitions')
    if missing:
        raise RuntimeError('Missing: '+', '.join(missing))
    return browser


async def launch(argv,log,pass_fds=()):
    with log.open('wb') as out:
        return await asyncio.create_subprocess_exec(*argv,stdin=subprocess.DEVNULL,
            stdout=out,stderr=subprocess.STDOUT,start_new_session=True,pass_fds=pass_fds)


async def stop(proc):
    if proc is None:
        return
    try:
        os.killpg(proc.pid,signal.SIGTERM)
        try:
            await asyncio.wait_for(proc.wait(),3)
        except TimeoutError:
            pass
        os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:
        pass
    await proc.wait()


def media_args(mode):
    if mode == 'software':
        return ['--profile=sw-fast', '--hwdec=no', '--vo=wlshm']
    if mode == 'hardware':
        return ['--hwdec=auto-safe', '--hwdec-software-fallback=no']
    return ['--hwdec=auto-safe']


async def observe_mpv(sock, row):
    """Receive changes over an inherited socket. No polling or socket files."""
    reader, writer = await asyncio.open_connection(sock=sock)
    try:
        for i, prop in enumerate(('hwdec-current','current-vo'), 1):
            cmd = {'command':['observe_property',i,prop], 'request_id':i}
            writer.write((json.dumps(cmd)+'\n').encode())
        await writer.drain()
        async for line in reader:
            msg = json.loads(line)
            if msg.get('event') != 'property-change':
                continue
            value = msg.get('data')
            if not isinstance(value,str) or not value:
                continue
            if msg.get('name') == 'current-vo':
                row['video_output'] = value
            if msg.get('name') != 'hwdec-current':
                continue
            if value in ('auto','auto-safe','auto-unsafe','yes'):
                continue
            history = row['decoder_history']
            if not history or history[-1] != value:
                history.append(value)
            row['hwdec_current'] = value
            sw = 'no' in history
            hw = any(v != 'no' for v in history)
            row['decoding'] = 'mixed' if sw and hw else 'software' if sw else 'hardware'
            row['hwdec_confirmed'] = hw and not sw
            if sw and row['media_mode'] == 'hardware':
                raise RuntimeError('Hardware decoding required but mpv reported software decoding. '
                                   'Check GPU support or explicitly select --media-mode software.')
    except (ConnectionError, json.JSONDecodeError):
        row['ipc_error'] = True
    finally:
        writer.close()


async def play_video(args, name, seconds, row, path):
    mode = args.media_mode
    row.update(media_mode=mode, decoding='unknown', hwdec_current=None, decoder_history=[],
               hwdec_confirmed=False, video_output=None, ipc_error=False, log=path.name)
    host, child = socket.socketpair()
    proc = None
    try:
        with child:
            argv = ['mpv','--no-config',*media_args(mode),f'--length={seconds}',
                    '--volume=15','--title=hC Portable '+name+'p','--keep-open=no',
                    '--no-input-terminal','--term-status-msg=','--no-msg-color',
                    f'--input-ipc-client=fd://{child.fileno()}',str(args.media/(name+'.mp4'))]
            proc = await launch(argv,path,pass_fds=(child.fileno(),))
        try:
            async with asyncio.timeout(seconds+15):
                await observe_mpv(host,row)
                rc = await proc.wait()
        except TimeoutError:
            raise RuntimeError(f'mpv {name}p timed out. See {path.name}')
        row['exit_code'] = rc
        if rc or time.monotonic()-row['_start'] < seconds-1:
            hint = ('Check mpv --vo=help for wlshm and your Wayland session.'
                    if mode=='software' else 'For a VM try --media-mode software.')
            raise RuntimeError(f'mpv {name}p failed or stopped early (exit {rc}). {hint} See {path.name}')
        row['stop'] = 'natural'
        if mode=='hardware' and (not row['hwdec_confirmed'] or row['ipc_error']):
            raise RuntimeError(f'Hardware decoding could not be confirmed for {name}p. See {path.name}')
        if mode=='software' and (row['decoding']!='software' or row['video_output']!='wlshm'):
            raise RuntimeError(f'Could not confirm software decoding with wlshm for {name}p. See {path.name}')
    finally:
        host.close()
        await stop(proc)


class Run:
    def __init__(self,args):
        self.args = args
        self.browser = Browser()
        self.folder = Path(tempfile.mkdtemp(prefix=time.strftime('%Y%m%d-%H%M%S-'),dir=args.output))
        passes = (0 if args.no_background or getattr(args,'no_navigation',False)
                  else getattr(args,'navigation_passes',navigation.DEFAULT_PASSES))
        delay = getattr(args,'navigation_delay',None)
        if delay is None:
            delay = 0.2 if args.quick else 2
        self.summary = dict(navigation_delay_s=delay if passes else 0,version=VERSION, office_mode=getattr(args,'office','off'),
                            office_exe=getattr(args,'office_exe',None), media_mode=args.media_mode, browser=args.exe, cycles=0, phases=[], warnings=[],
                            status='incomplete', controller_pid=os.getpid(),background=[],
                            navigation_enabled=bool(passes), navigation_passes=passes,
                            quick=args.quick,background_enabled=not args.no_background,
                            input_bytes=getattr(args,'input_bytes',None))
        self.start = time.monotonic()
        self.summary.update(apps=getattr(args,'apps','off'),app_tools=getattr(args,'app_tools',{}))
        self.summary.update(uno_policy=getattr(args,'uno','off'),
                            uno_python=getattr(args,'uno_python',None),
                            uno_fallback=getattr(args,'uno_fallback',False))
        self.cleanup_cpu = 0.0
        self.cpu = time.process_time()
        self.index = 0

    def log(self,msg):
        text = f'[{time.monotonic()-self.start:7.2f}s] {msg}'
        print(text,flush=True)
        with (self.folder/'session.log').open('a') as f:
            print(text,file=f)

    def warn(self,msg):
        self.summary['warnings'].append(msg)
        self.log('WARNING: '+msg)

    async def child(self,name,seconds,row):
        path = self.folder/f"{len(self.summary['phases']):03}-{name}.log"
        if name in applications.ACTIVITIES:
            await applications.run(self.args,self.bg.index,name,seconds,row,path,launch,stop)
            detail = ('PTY commands confirmed' if name=='terminal' else
                      'Writer UNO 2/2 confirmed' if row.get('uno') else 'Writer lock confirmed')
            self.log(f"{name} | {row['stop']} | {detail}")
            return
        if name in office.DOCS:
            if self.summary['uno_python']:
                await office.interactive(self.args.office_exe,self.args.uno_python,name,seconds,row,path,launch,stop)
                self.log(f"{name} | UNO 6/6 confirmed | {row['stop']} | helper_cpu_s={row['uno_cpu_s']}")
                return
            row['uno']=False
            await office.run(self.args.office_exe,name,seconds,row,path,launch,stop)
            self.log(f"{name} | document lock confirmed | scheduled stop")
            return
        if name.isdigit():
            await play_video(self.args,name,seconds,row,path)
            self.log(f"{name}p | decoding={row['decoding']} | hwdec={row['hwdec_current']} | vo={row['video_output']}")
            if self.args.media_mode == 'auto' and (not row['hwdec_confirmed'] or row['ipc_error']):
                self.warn(f"{name}p hardware decoding not consistently confirmed. See {path.name}")
            return
        argv = ['stdbuf','-oL','-eL']
        if name=='vulkan':
            argv += ['vkmark','--winsys','wayland','--size','1280x720','--present-mode','fifo',
                     '--run-forever','-b',':duration=5.0']
        else:
            argv += ['glmark2-wayland','--size','1280x720','--swap-mode','fifo',
                     '--run-forever','-b',':duration=5.0']
        proc = await launch(argv,path)
        try:
            try:
                rc = await asyncio.wait_for(proc.wait(),seconds)
            except TimeoutError:
                row['stop'] = 'scheduled'
            else:
                raise RuntimeError(f'{name} exited early or failed (exit {rc}). See {path.name}')
        finally:
            await stop(proc)
        raw = path.read_text(errors='replace')
        if re.search(r'llvmpipe|lavapipe|softpipe|swiftshader|software rasterizer',raw,re.I):
            self.warn(f'{name} reported a software renderer. See {path.name}')

    async def sequence(self):
        try:
            await asyncio.wait_for(self.browser.connected.wait(),25)
        except TimeoutError:
            raise RuntimeError('Browser did not connect within 25s. Check browser.log.')
        for i in range(self.args.cycles):
            steps = plan(self.args)
            async with asyncio.TaskGroup() as tasks:
                await self.foreground(i+1,steps,tasks)
            self.summary['cycles'] += 1

    async def foreground(self,cycle,steps,tasks):
        for position,(name,seconds) in enumerate(steps):
            # Trigger work relative to actual phase starts, including on slower VMs.
            if not self.args.no_background:
                if position == 0:
                    tasks.create_task(self.bg.slot(cycle,1,.15 if self.args.quick else 5))
                elif not self.args.quick and name in ('1080','2160','vulkan','opengl'):
                    slot = {'1080':2,'vulkan':3,'2160':4,'opengl':5}[name]
                    tasks.create_task(self.bg.slot(cycle,slot,2))
            row = dict(activity=name, planned_s=seconds, cycle=cycle, complete=False,
                       started_s=round(time.monotonic()-self.start,3))
            self.summary['phases'].append(row)
            self.log(f'Cycle {cycle} | {name} | {seconds}s')
            row['_start'] = time.monotonic()
            try:
                if name=='browser':
                    row['page'] = self.index%3
                    self.index += 1
                    await self.browser.send(row['page'])
                    await asyncio.sleep(seconds)
                    row.update(await self.browser.send(None))
                    self.log(f"Pause confirmed | {row['frames']} frames | {row['pixels']} px")
                    if not row['pixels'] or row['hidden']:
                        self.warn('Browser hidden or no scroll movement confirmed.')
                else:
                    await self.child(name,seconds,row)
                row['complete'] = True
            finally:
                row['elapsed_s'] = round(time.monotonic()-row.pop('_start'),3)


    async def execute(self):
        self.log(f'Results: {self.folder}')
        self.log(f'Browser: {self.args.exe}')
        if self.summary['uno_fallback']:
            self.warn('Python UNO unavailable. Launch-only office mode, no page changes.')
        elif self.summary['uno_python']:
            self.log('UNO active | Office pages 2 3 4 3 2 1 | text pages 2 1 | doc.close')
        if not self.args.no_background:
            self.log(f'Background enabled | input_bytes={self.args.input_bytes} | quick={self.args.quick}')
        proc = None
        tasks = []
        url = await self.browser.start()
        with tempfile.TemporaryDirectory(prefix='hc-portable-') as profile:
            try:
                proc = await launch([self.args.exe,'--user-data-dir='+profile,'--password-store=basic',
                    '--ozone-platform=wayland','--no-first-run','--no-default-browser-check',
                    '--disable-background-networking',url],self.folder/'browser.log')
                if not self.args.no_background:
                    self.bg = background.Background(self,url,launch,stop)
                work = asyncio.create_task(self.sequence())
                tasks = [work,asyncio.create_task(proc.wait()),asyncio.create_task(self.browser.failed.wait())]
                done,_ = await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                if work not in done:
                    raise RuntimeError('Browser exited or disconnected. See browser.log.')
                await work
                self.summary['status'] = 'review' if self.summary['warnings'] else 'complete'
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
                await self.browser.close()
                await stop(proc)

    async def run(self):
        loop = asyncio.get_running_loop()
        current = asyncio.current_task()
        stopping = False
        def cancel():
            nonlocal stopping
            if not stopping:
                stopping = True
                current.cancel()
        for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):
            loop.add_signal_handler(sig,cancel)
        try:
            await self.execute()
        except asyncio.CancelledError:
            self.summary['status'] = 'interrupted'
            return 130
        except Exception as exc:
            while isinstance(exc,ExceptionGroup):
                exc = exc.exceptions[0]
            self.summary['status'] = 'failed'
            self.summary['error'] = str(exc) or type(exc).__name__
            self.log('ERROR: '+self.summary['error'])
            return 1
        finally:
            s = self.summary
            if getattr(self,'bg',None) and getattr(self.bg,'io',None):
                self.bg.io.finish()
            s['elapsed_s'] = round(time.monotonic()-self.start,3)
            s['controller_cpu_s'] = round(time.process_time()-self.cpu,6)
            s['file_cleanup_cpu_s'] = round(self.cleanup_cpu,6)
            s['http_response_cpu_s'] = round(self.browser.http_cpu,6)
            s['other_controller_cpu_s'] = round(max(0,s['controller_cpu_s']-self.cleanup_cpu-self.browser.http_cpu),6)
            s['scroll_px'] = sum(p.get('pixels',0) for p in s['phases'])
            if s['apps'] != 'off':
                s['app_counts'] = {name:sum(r['complete'] and r['activity']==name for r in s['phases'])
                                   for name in applications.ACTIVITIES}
                self.log('Applications completed | '+' | '.join(f'{k}={v}' for k,v in s['app_counts'].items()))
            if s['office_mode']!='off':
                s['office_counts'] = {app:sum(r['complete'] and r['activity']==app for r in s['phases'])
                                      for app in office.selected(s['office_mode'])}
                self.log('Office completed | '+' | '.join(f'{k}={v}' for k,v in s['office_counts'].items()))
            if s['uno_python']:
                rows=[r for r in s['phases'] if r.get('uno')]
                expected=self.args.cycles*sum(len(office.targets(n)) for n,_ in plan(self.args)
                                              if n in office.DOCS or n in applications.EDITORS)
                done=sum(len(r.get('uno_pages',())) for r in rows)
                failed=sum(r.get('uno_failed',0) for r in rows)
                cpu=[r.get('uno_cpu_s') for r in rows]
                s['uno_stats']=dict(planned=expected,confirmed=done,failed=failed,
                                    unattempted=expected-done-failed,
                                    closed=sum(bool(r.get('uno_closed')) for r in rows),
                                    helper_cpu_s=round(sum(cpu),6) if None not in cpu else None)
                self.log(f"UNO | confirmed={done}/{expected} | failed={failed} | "
                         f"closed={s['uno_stats']['closed']} | helper_cpu_s={s['uno_stats']['helper_cpu_s']}")
            if s['background_enabled']:
                totals = {kind:sum(r['complete'] and r['activity']==kind for r in s['background'])
                          for kind in ('files','loopback','mmap')}
                if s['navigation_enabled']:
                    nav = [r for r in s['background'] if r['activity']=='navigation' and r['complete']]
                    totals['navigation'] = len(nav)
                    counts = {key:sum(r['counts'][key] for r in nav)
                              for key in ('passes', *navigation.FIELDS)}
                    cpu = [r.get('worker_cpu_s') for r in nav]
                    counts['worker_cpu_s'] = round(sum(cpu),6) if None not in cpu else None
                    s['navigation_stats'] = counts
                    self.log('Navigation | '+' | '.join(f'{k}={v}' for k,v in counts.items()))
                s['background_counts'] = totals
                workers = [r.get('worker_cpu_s') for r in s['background']]
                s['worker_cpu_s'] = round(sum(workers),6) if None not in workers else None
                self.log(f"CPU seconds | file cleanup={s['file_cleanup_cpu_s']} | HTTP responses={s['http_response_cpu_s']} | "
                         f"other controller={s['other_controller_cpu_s']} | separate workers={s['worker_cpu_s']}")
                self.log('Background completed | '+' | '.join(f'{k}={v}' for k,v in totals.items()))
            self.log(f"{s['status']} | {s['cycles']} cycles | {s['elapsed_s']}s | "
                     f"{s['scroll_px']} px | controller_cpu_s={s['controller_cpu_s']} | warnings={len(s['warnings'])}")
            (self.folder/'summary.json').write_text(json.dumps(s,indent=2)+'\n')
        return 0


def main():
    p = argparse.ArgumentParser(description='hC Portable Desktop v'+VERSION)
    p.add_argument('action',choices=['prepare','check','run'])
    p.add_argument('--browser',choices=['auto','brave','chromium'],default='auto')
    p.add_argument('--apps',choices=['off','editor','terminal','both'],default='off',
                   help='optional Writer text documents and Python PTY using the prepared dataset')
    p.add_argument('--office',choices=['off','writer','draw','both'],default='off',
                   help='real LibreOffice starts, opt in with --office both')
    p.add_argument('--uno',choices=['auto','required','off'],default='auto',
                   help='navigate office documents when available, require UNO, or use launch-only mode')
    p.add_argument('--quick',action='store_true',help='short test, 60s baseline plus 14s per office app and 3s per extra launch')
    p.add_argument('--cycles',type=int,help='default 1, or 6 for full --perf')
    p.add_argument('--no-gpu',action='store_true',help='skip vkmark and glmark2-wayland')
    media = p.add_mutually_exclusive_group()
    media.add_argument('--media-mode',choices=['auto','hardware','software'],default='auto',
                       help='prefer hardware (default), require hardware, or force CPU decoding with wlshm')
    media.add_argument('--no-media',action='store_true',help='skip mpv')
    existing = Path.home()/'.local/share/hc-desktop-workload/media'
    ready = all((existing/f'{r}.mp4').is_file() for r in ('1080','2160'))
    p.add_argument('--media',type=Path,default=existing if ready else ROOT/'media',
                   help='directory with 1080.mp4 and 2160.mp4')
    p.add_argument('--output',type=Path,help='standalone results directory')
    p.add_argument('--no-background',action='store_true',help='use the v0.1.1 foreground only')
    nav = p.add_mutually_exclusive_group()
    nav.add_argument('--navigation-passes', type=int, choices=range(1,11),
                     default=navigation.DEFAULT_PASSES, help='passes per file round (default 5, v0.4 uses 1)')
    nav.add_argument('--no-navigation',action='store_true',
                   help='skip document browsing after file jobs (v0.3.1 baseline)')
    p.add_argument('--data',type=Path,help='desktop data directory containing blob-0000.bin')
    p.add_argument('--scratch',type=Path,help='temporary I/O parent (default under ~/.local/share, independent of --output)')
    recording.options(p)
    p.add_argument('--navigation-delay',type=float,metavar='SECONDS',
                   help='pause between passes, 0 to 5 seconds (default 2, quick 0.2)')
    p.add_argument('--no-io-diagnostics',action='store_true',help='skip VM and device snapshots')
    args=p.parse_args()
    if args.navigation_delay is not None:
        if not 0 <= args.navigation_delay <= 5:
            p.error('--navigation-delay must be between 0 and 5 seconds')
        if args.no_navigation or args.no_background:
            p.error('--navigation-delay requires background navigation')
    if args.apps!='off' and args.no_background:
        p.error('--apps requires the background dataset. Remove --no-background.')
    if args.office=='off' and args.uno=='required' and not applications.enabled(args.apps,'editor'):
        p.error('--uno required needs Writer, Draw or the text editor.')
    if args.perf and (args.action=='prepare' or args.output):
        p.error('--perf requires check or run and manages its own output directory.')
    if not args.perf and any(x is not None for x in (args.reference,args.period,args.poll,args.hc_dir)):
        p.error('--reference, --period, --poll and --hc-dir require --perf.')
    if args.cycles is None:
        args.cycles = 6 if args.perf and not args.quick else 1
    args.output=(args.output or ROOT/'results').resolve()
    args.scratch=background.select_scratch(args.scratch)
    args.data=background.select_data(args)
    if not args.no_background and args.media.resolve().is_relative_to(args.data.resolve()):
        p.error('Keep media outside the input data tree.')
    if os.geteuid()==0 or args.cycles<1:
        p.error('Use a regular user and a positive cycle count.')
    if args.no_media:
        args.media_mode = 'disabled'
    args.media = args.media.resolve()
    if args.action=='prepare':
        if not args.no_background:
            background.generate(args.data,args.quick)
            background.check(args)
        if not args.no_media:
            prepare(args.media)
        return 0
    args.exe = check(args)
    if args.perf:
        args.planned = sum(n for _,n in plan(args))*args.cycles
        return recording.profile(args)
    if args.action=='check':
        return 0
    args.output.mkdir(parents=True,exist_ok=True)
    return asyncio.run(Run(args).run())


if __name__=='__main__':
    try:
        sys.exit(main())
    except (RuntimeError,ValueError,OSError,subprocess.CalledProcessError) as exc:
        sys.exit(f'ERROR: {exc}')

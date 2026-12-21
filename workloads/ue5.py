# SPDX-License-Identifier: GPL-3.0-or-later
"""UE5 benchmark probe and recording. Run as the desktop user."""
import hashlib
import csv, fcntl, json, math, os, re, shutil
import signal, statistics as stats, subprocess as sp, sys, tempfile, time
from pathlib import Path

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def resolution(value):
    if value == 'native':
        require(shutil.which('kscreen-doctor'), 'Need kscreen-doctor or explicit UE5_RESOLUTION=WIDTHxHEIGHT')
        data = json.loads(sp.check_output(['kscreen-doctor','-j'], timeout=10))
        outputs = [o for o in data['outputs'] if o.get('enabled') and o.get('connected', True)]
        if len(outputs) > 1:
            outputs = [o for o in outputs if o.get('priority') == 1 or o.get('primary')]
        require(len(outputs)==1, 'Cannot identify primary output. Specify UE5_RESOLUTION=WIDTHxHEIGHT')
        o = outputs[0]
        modes = [m for m in o['modes'] if str(m['id']) == str(o['currentModeId'])]
        require(len(modes)==1, 'Unknown active mode. Specify UE5_RESOLUTION=WIDTHxHEIGHT')
        size = modes[0]['size']
        w,h = size['width'],size['height']
        if o.get('rotation') in (2,8):
            w,h = h,w
        value = f'{w}x{h}'
        print('KDE output:', o.get('name'), value, file=sys.stderr)
    require(re.fullmatch('[1-9][0-9]{2,4}x[1-9][0-9]{2,4}',value), 'Use native or WIDTHxHEIGHT')
    return value

def result(path, expected):
    return parse_result(path.read_bytes(), expected)

def parse_result(data,expected):
    lines=data.decode('utf-8-sig').strip().splitlines()
    require(len(lines)>=2, 'Incomplete result')
    fps = float(lines[0])
    device, api, size = lines[1].rsplit(' - ',2)
    require(math.isfinite(fps) and fps>0 and device.strip(), 'Invalid result')
    require(api=='Vulkan' and size==expected, f'Unexpected mode: {lines[1]}')
    require(not any(s in device.lower() for s in ("llvmpipe","lavapipe","swiftshader","software rasterizer")), "Software renderer detected")
    return fps,device

def interrupt(signum, frame):
    raise KeyboardInterrupt

import ctypes, io, select, struct, stat, contextlib
from contextlib import contextmanager

libc = ctypes.CDLL(None, use_errno=True)
CLOSE_WRITE, MOVED_TO, OVERFLOW = 8, 128, 0x4000

def checked(n):
    if n < 0:
        err=ctypes.get_errno()
        raise OSError(err,os.strerror(err))
    return n

@contextmanager
def watch():
    fd=checked(libc.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC))
    try:
        checked(libc.inotify_add_watch(fd,os.fsencode(root),CLOSE_WRITE|MOVED_TO))
        yield fd
    finally:
        os.close(fd)

def events(fd):
    block=os.read(fd,65536)
    pos=0
    while pos<len(block):
        _,mask,_,size=struct.unpack_from('iIII',block,pos)
        pos+=16
        require(not mask & OVERFLOW,'Result notification overflow')
        yield os.fsdecode(block[pos:pos+size].split(b'\0',1)[0])
        pos+=size

def snapshot(path,limit):
    # An event may refer to a previous rewrite. Never read a changing file.
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and 0<before.st_size<=limit,'Invalid '+path.name)
        data=f.read(limit+1)
        after=os.fstat(fd)
        require(len(data)==before.st_size==after.st_size and before.st_mtime_ns==after.st_mtime_ns,
                'Concurrent rewrite of '+path.name)
        return data

def read_frames(data,avg):
    reader=csv.reader(io.StringIO(data.decode('utf-8-sig')))
    require(next(reader,None)==['Time','FPS'],'Unexpected CSV header')
    values=[]
    for j,row in enumerate(reader):
        require(len(row)==2 and int(row[0])==j,f'Invalid frame index {j}')
        v=float(row[1])
        require(math.isfinite(v) and v>0,f'Invalid FPS at frame {j}')
        values.append(v)
    require(len(values)>=2 and abs(stats.mean(values)-avg)<0.05,'Incomplete CSV or FPS mismatch')
    return values

def group_signal(p,sig):
    with contextlib.suppress(ProcessLookupError):
        os.killpg(p.pid,sig)

def finish(p,stop):
    # The launcher can exit before the engine. Reap both in our private group.
    if stop:
        group_signal(p,signal.SIGTERM)
    deadline=time.monotonic()+8
    try:
        rc=p.wait(timeout=8)
        statuses=[rc]
        while True:
            try:
                pid,status=os.waitpid(-p.pid,os.WNOHANG)
            except ChildProcessError:
                return statuses
            if pid:
                statuses.append(os.waitstatus_to_exitcode(status))
            else:
                if time.monotonic()>deadline:
                    raise sp.TimeoutExpired(p.args,8)
                time.sleep(.025)
    except sp.TimeoutExpired:
        group_signal(p,signal.SIGKILL)
        p.wait()
        raise RuntimeError('Engine failed to stop within 8s. Forced shutdown, recording rejected.') from None

def engine(command,log,cfg):
    # Become a child subreaper so the shell launcher cannot orphan UE5 on TERM.
    checked(libc.prctl(36,1,0,0,0))
    start=time.monotonic()
    deadline=start+cfg['timeout']
    pair=None
    pending=None
    problem='no complete output pair'
    with watch() as fd, log.open('xb') as f:
        proc=sp.Popen(command,stdout=f,stderr=sp.STDOUT,stdin=sp.DEVNULL,start_new_session=True)
        done=False
        try:
            pidfd=os.pidfd_open(proc.pid)
            try:
                while True:
                    left=deadline-time.monotonic()
                    require(left>0,f'Benchmark timeout after {cfg["timeout"]}s. {problem}. See {log}')
                    ready=select.select([fd,pidfd],[],[],left)[0]
                    require(ready,f'Benchmark timeout after {cfg["timeout"]}s. {problem}. See {log}')
                    if fd in ready:
                        for name in events(fd):
                            try:
                                if name==frames.name:
                                    pending=None
                                    pending=snapshot(frames,64*1024*1024)
                                elif name==txt.name and pending is not None:
                                    raw,pending=pending,None
                                    text=snapshot(txt,16384)
                                    when=time.monotonic()-start
                                    avg,gpu=parse_result(text,cfg['resolution'])
                                    read_frames(raw,avg)
                                    pair=(raw,text,avg,gpu,when)
                                    break
                            except (FileNotFoundError,ValueError,csv.Error) as err:
                                problem=str(err)
                    if pair or pidfd in ready:
                        break
            finally:
                os.close(pidfd)
            requested=bool(pair and proc.poll() is None)
            codes=finish(proc,requested)
            done=True
            require(pair is not None,f'Benchmark ended without valid results (exit {codes}). {problem}. See {log}')
            allowed=(0,-signal.SIGTERM,143) if requested else (0,)
            require(all(rc in allowed for rc in codes),f'Engine failure: {codes}')
        finally:
            if not done:
                finish(proc,True)
    require(not re.search(rb'VK_ERROR_DEVICE_LOST|LowLevelFatalError|Signal (?!15\b)[0-9]+ caught|Segmentation fault',log.read_bytes()),
            f'Engine failure in {log}')
    return pair,time.monotonic()-start,codes,requested

def capture(folder,cfg):
    w,h=cfg['resolution'].split('x')
    command=['./Benchmark.sh','-vulkan','-'+cfg['display'],f'-ResX={w}',f'-ResY={h}']
    for i in range(1,cfg['runs']+1):
        print(f"Run {i}/{cfg['runs']} | Vulkan | {cfg['resolution']} | {cfg['display']}")
        for path in (txt,frames):
            require(not os.path.lexists(path),f'Unexpected file: {path}')
        pair,elapsed,codes,requested=engine(command,folder/f'{i}.log',cfg)
        raw,text,avg,gpu,when=pair
        require(not cfg["gpu"] or gpu==cfg["gpu"], "GPU changed since compatibility test")
        (folder/f'{i}.csv').write_bytes(raw)
        (folder/f'{i}.txt').write_bytes(text)
        for path in (txt,frames):
            if path.is_file() and not path.is_symlink():
                path.unlink()
        (folder/f'{i}.json').write_text(json.dumps(dict(display=cfg['display'],runtime_s=elapsed,remaining_s=elapsed-when,
            exit_codes=codes,stop_requested=requested),indent=2))
        print(f'{avg:.2f} FPS | first valid pair {when:.2f}s | total {elapsed:.2f}s | {gpu}')
    (folder/'capture.complete').touch()

def recommendation(fps):
    if fps < 15:
        return 'Xonotic recommended. Auto uses Xonotic only. Select mixed to include UE5 anyway.'
    if fps < 30:
        return 'Limited frame rate. Auto includes UE5. Select xonotic if preferred.'
    return 'UE5 recommended. Auto includes UE5.'

def graphics(advise=False):
    require(shutil.which('vulkaninfo'), 'Missing vulkaninfo (install vulkan-tools for UE5)')
    summary=sp.run(['vulkaninfo','--summary'], capture_output=True, text=True,
                   env=dict(os.environ,LC_ALL='C'),timeout=15,errors='replace')
    require(summary.returncode==0, 'Cannot query Vulkan devices. Check vulkaninfo --summary')
    devices=[]
    integrated=[]
    for block in re.split(r'(?m)^\s*GPU\s*\d+\s*:\s*$',summary.stdout)[1:]:
        fields=dict(re.findall(r'(?m)^\s*(\w+)[ \t]*=[ \t]*(.*)$',block))
        if fields.get('deviceType','').strip().endswith('CPU'):
            continue
        ident=[fields.get(k,'').strip() for k in ('deviceName','deviceUUID','driverVersion',
                'vendorID','deviceID','driverID','driverName','driverInfo','driverUUID')]
        require(all(ident[:3]), 'Incomplete Vulkan device information. Check vulkaninfo --summary')
        devices.append(ident)
        if fields.get('deviceType','').strip().endswith('INTEGRATED_GPU'):
            integrated.append(ident[0])
    require(devices,'No Vulkan hardware found by vulkaninfo --summary')
    if advise:
        print('Vulkan GPU(s): '+', '.join(d[0] for d in devices))
        if len(integrated)==len(devices):
            print('Only integrated graphics detected. UE5 may run very slowly. '
                  'You can skip this download and use Xonotic alone.')
            if any(re.search(r'\b(?:U?HD)(?: Graphics)? (?:620|630)\b',n,re.I) for n in integrated):
                print('Xonotic recommended for this GPU. UE5 may appear frozen.')
            print('To try UE5 anyway, consider UE5_RESOLUTION=1280x720 (windowed).')
    # Ignore enumeration order. Keep device UUIDs out of logs and saved metadata.
    return hashlib.sha256(json.dumps(sorted(devices)).encode()).hexdigest()

def identity(size):
    files = [root/'Benchmark.sh', root/'Benchmark/Binaries/Linux/Benchmark-Linux-Shipping']
    require(files[0].is_file() and os.access(files[0],os.X_OK),'Missing executable Benchmark.sh in '+str(root))
    require(os.access(root,os.W_OK),'Benchmark directory must be writable')
    require(hasattr(os,'pidfd_open'),'Python with pidfd_open required')
    require(os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'),'No desktop session')
    packs=root/'Benchmark/Content/Paks'
    files.extend(sorted(p for p in packs.glob('**/*') if p.suffix.lower() in ('.pak','.ucas','.utoc')))
    return dict(schema=2,directory=str(root),resolution=size,
                selection=[os.getenv(k) for k in ('VK_DRIVER_FILES','VK_ICD_FILENAMES','DRI_PRIME',
                           'MESA_VK_DEVICE_SELECT','__NV_PRIME_RENDER_OFFLOAD','__VK_LAYER_NV_optimus')],
                files=[[str(p.relative_to(root)),p.stat().st_size,p.stat().st_mtime_ns]
                       if p.is_file() else None for p in files])

def main():
    global root,txt,frames
    if sys.argv[1:]==['probe']:
        graphics(advise=True)
        print('Vulkan hardware detected. Run test-ue5 after installation to verify compatibility.')
        return
    mode,directory,res,cache,timeout,runs,destination,*options=sys.argv[1:]
    display=options[0] if options else ('fullscreen' if res=='native' else 'windowed')
    require(display in ('fullscreen','windowed'),'Invalid display mode')
    root=Path(directory).resolve()
    require(root.is_dir(),'UE5 directory missing: '+str(root))
    txt=root/'BenchmarkResults.txt'
    frames=root/'BenchmarkResultsPerFrame.csv'
    cache=Path(cache).resolve()
    out=Path(destination).resolve()
    size=resolution(res)
    key=identity(size)
    key['display']=display
    # The shell verifies Vulkan before starting perf. Keep discovery out of the recording.
    if mode=='test':
        key['graphics']=graphics()
    if mode in ('status','plan','capture'):
        require(cache.is_file(),'No successful UE5 test yet')
        saved=json.loads(cache.read_text())
        previous=saved.get('key',{})
        require(previous.get('schema')==2 and previous.get('graphics') and saved.get('gpu'),
                'One new UE5 test required for persistent compatibility checks')
        # All v2.2.1 and v2.2.2 tests used fullscreen, including explicit resolutions.
        previous.setdefault('display','fullscreen')
        require(previous['display']==display, f'Display mode changed to {display}. Run test-ue5 again.')
        key['graphics']=graphics() if mode!='capture' else previous['graphics']
        for field,reason in [('directory','benchmark location'),('resolution','display resolution'),
                             ('files','benchmark files'),('selection','GPU selection'),
                             ('graphics','Vulkan hardware or driver')]:
            require(previous.get(field)==key[field], 'Repeat test-ue5 after change to '+reason)
        fps=saved.get('fps')
        require(type(fps) in (int,float) and math.isfinite(fps) and fps>0,'Invalid cached FPS. Repeat test-ue5.')
        if mode=='plan':
            print(f'UE5 test: {fps:.2f} FPS | {size} {display} | '+recommendation(fps),file=sys.stderr)
            print(size,display,fps,'low' if fps<15 else 'ok')
            return
        if mode=="status":
            print(size)
            return
    require(mode in ('test','capture'),'Unknown mode')
    if mode=='test':
        print(f'Testing {size} {display}. Slow hardware may stutter. Timeout: {timeout}s. '
              'FPS are assessed when results arrive.')
        cache.unlink(missing_ok=True)
    out.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix=mode+'-',dir=out))
    print('UE5 results:',folder,flush=True)
    os.chdir(root)
    with open('.hc-ue5.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # Save existing outputs on the same filesystem and restore on exit.
        backup=Path(tempfile.mkdtemp(prefix='.hc-results-',dir=root))
        owned=[]
        try:
            for p in (txt,frames):
                if os.path.lexists(p):
                    require(p.is_file() and not p.is_symlink(),'Unexpected result path: '+str(p))
                    p.rename(backup/p.name)
                owned.append(p)
            capture(folder,dict(display=display,resolution=size,timeout=int(timeout),runs=int(runs),gpu=saved['gpu'] if mode=='capture' else None))
        finally:
            for p in owned:
                if p.is_file() and not p.is_symlink():
                    if not (folder/'capture.complete').exists():
                        shutil.copyfile(p,folder/('incomplete-'+p.name))
                    p.unlink()
                if (backup/p.name).is_file():
                    (backup/p.name).rename(p)
            backup.rmdir()
    avg,gpu=result(folder/'1.txt',size)
    if mode=='test':
        tmp=cache.with_suffix('.partial')
        tmp.write_text(json.dumps(dict(key=key,gpu=gpu,fps=avg),indent=2))
        tmp.replace(cache)
        print(f'UE5 test passed | {gpu} | {size} | {avg:.2f} FPS | Vulkan | {display}')
        print(recommendation(avg))
    else:
        (out/'validated').write_text(folder.name)

if __name__=='__main__':
    for sig in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,interrupt)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,AttributeError,IndexError,csv.Error,sp.SubprocessError) as error:
        print('UE5 unavailable: '+str(error),file=sys.stderr)
        if sys.argv[1]=='test':
            print('Test failed. Auto uses Xonotic alone. Check the test log or try '
                  'UE5_RESOLUTION=1280x720 in config.conf and repeat test-ue5.',file=sys.stderr)
        sys.exit(1)

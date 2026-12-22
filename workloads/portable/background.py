# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded file, memory and loopback activities for Portable Desktop."""
import asyncio
import json
import mmap
import os
from pathlib import Path
import random
import re
import shutil
import sys
import tempfile
import time

MIB = 1024**2
ROOT = Path(__file__).resolve().parent
LEGACY = Path.home()/'.local/share/hc-desktop-workload/data'
TOOLS = ['bash','mkdir','cmp','cp','mv','find','sort','rg','tar','zstd','curl']
PAYLOAD = bytes(MIB)


def select_scratch(override):
    """Keep transient files away from indexed results and preserve Plasma setup."""
    if override is not None:
        return override.expanduser().resolve()
    base = LEGACY.parent
    marker = base/'.hc-workload-owned'
    # Plasma refuses to prepare a pre-existing directory without its own marker.
    if marker.is_file() and not marker.is_symlink():
        return (base/'portable').resolve()
    return (base.parent/'hc-portable-desktop'/'portable').resolve()


def select_data(args):
    if args.data:
        return args.data.expanduser().resolve()
    if (LEGACY.parent/'.hc-workload-owned').is_file() and LEGACY.is_dir():
        return LEGACY
    full = ROOT/'data'
    return ROOT/'quick-data' if args.quick and not full.exists() else full


def require_space(path, size):
    base = path
    while not base.exists():
        base = base.parent
    if shutil.disk_usage(base).free < size:
        raise RuntimeError(f'Need {size/MIB:.0f} MiB free on {base}')


def generate(dest, quick):
    """Generate only into a new folder. Never repair or overwrite user data."""
    if dest.exists():
        print('Reusing',dest)
        return
    blocks = 1 if quick else 64
    require_space(dest.parent, (blocks*32+128)*MIB)
    dest.parent.mkdir(parents=True,exist_ok=True)
    print(f'Preparing {blocks*32} MiB plus document tree in {dest}',flush=True)
    rng = random.Random(42)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/'input'
        stage.mkdir()
        for i in range(64):
            d = stage/f'dir-{i:02d}'
            d.mkdir()
            for j in range(64):
                (d/f'file-{j:02d}.txt').write_text(
                    (f'Desktop workload document {i}/{j}\nscheduler memory filesystem desktop\n')*64)
        repeat = (b'desktop workload data\n'*32768)[:MIB//2]
        for i in range(blocks):
            with (stage/f'blob-{i:04d}.bin').open('wb') as out:
                for _ in range(32):
                    out.write(rng.randbytes(MIB//2))
                    out.write(repeat)
        (stage/'document.txt').write_text('Desktop workload\n'+'Example document for scrolling and searching.\n'*2000)
        if dest.exists():
            raise RuntimeError(f'Data folder appeared during preparation: {dest}')
        stage.rename(dest)


def inspect_data(data, quick, index=None):
    data = data.resolve()
    if not data.is_dir():
        raise RuntimeError(f'No data at {data}. Run prepare with the same options.')
    # Only the known document tree and regular blobs may enter the archive.
    names = ['document.txt']
    for i in range(64):
        directory = data/f'dir-{i:02d}'
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError(f'Missing or unsafe directory: {directory}')
        if i < 2 and {p.name for p in directory.iterdir()} != {f'file-{n:02d}.txt' for n in range(64)}:
            raise RuntimeError(f'Unexpected copy input in {directory}. Use a dedicated --data folder.')
        names.extend(f'dir-{i:02d}/file-{j:02d}.txt' for j in range(64))
    blobs = sorted(p.name for p in data.glob('blob-[0-9][0-9][0-9][0-9].bin'))
    if not blobs or blobs[0]!='blob-0000.bin':
        raise RuntimeError(f'No blob-0000.bin in {data}')
    names.extend(blobs[:1] if quick else blobs)
    size = 0
    for name in names:
        f = data/name
        if f.is_symlink() or not f.is_file() or not f.stat().st_size:
            raise RuntimeError(f'Missing or unsafe input: {f}')
        length = f.stat().st_size
        size += length
        if index is not None:
            index.append((length, name))
    return names,size


def memory(path):
    # ACCESS_COPY touches private pages. The mapped source stays unchanged.
    with open(path,'rb') as f:
        size = min(os.fstat(f.fileno()).st_size,32*MIB)
        with mmap.mmap(f.fileno(),size,access=mmap.ACCESS_COPY) as region:
            for i in range(0,size,mmap.PAGESIZE):
                region[i] ^= 1
    print(f'worker_cpu={time.process_time():.6f} 0')
    print(f'Mapped {size} bytes privately, page size {mmap.PAGESIZE}',flush=True)


def check(args):
    args.editor_index = [] if getattr(args,'apps','off') in ('both','editor') else None
    args.files, args.input_bytes = inspect_data(args.data,args.quick,args.editor_index)
    if args.editor_index is not None:
        args.editor_index.sort()
    args.reserve = args.input_bytes*2+256*MIB
    require_space(args.scratch,args.reserve)
    for path in (args.scratch,args.output):
        if path.resolve().is_relative_to(args.data.resolve()):
            raise RuntimeError('Use output and scratch folders outside the input data.')
    print(f'Background: {args.data} | {args.input_bytes/MIB:.1f} MiB per archive | scratch {args.scratch}')


class Background:
    def __init__(self, run, url, launch, stop):
        self.run, self.args, self.url = run, run.args, url
        self.launch, self.stop = launch, stop
        self.lock = asyncio.Lock()
        self.rows = run.summary['background']
        self.args.scratch.mkdir(parents=True,exist_ok=True)
        self.io = None
        run.summary['scratch_path'] = str(self.args.scratch.resolve())
        if not getattr(self.args,'no_io_diagnostics',False):
            import io_stats
            self.io = io_stats.Diagnostics(run)
        self.index = run.folder/'index.txt'
        if self.args.editor_index is not None:
            self.index.write_text(''.join(f'{size} {name}\n' for size,name in self.args.editor_index))
        self.manifest = run.folder/'inputs.txt'
        self.manifest.write_text('\n'.join(self.args.files)+'\n')

    async def job(self,kind,cycle,slot,argv,details):
        index = len(self.rows)+1
        path = self.run.folder/f'bg-{index:03}-{kind}.log'
        start = time.monotonic()
        row = dict(activity=kind,cycle=cycle,slot=slot,log=path.name,
                   started_s=round(start-self.run.start,3),complete=False,**details)
        self.rows.append(row)
        self.run.log(f'Background {cycle}.{slot} | {kind}')
        # Finish spawning even if cancelled, so every process group is reaped.
        spawn = asyncio.create_task(self.launch(argv,path))
        try:
            proc = await asyncio.shield(spawn)
        except asyncio.CancelledError:
            await self.stop(await spawn)
            raise
        try:
            row['exit_code'] = await asyncio.wait_for(proc.wait(),120 if kind=='files' else 60)
            if row['exit_code']:
                raise RuntimeError(f'{kind} failed. See {path.name}')
            if kind == 'navigation':
                import navigation
                counts = json.loads(path.read_text().splitlines()[0])
                if counts.get('passes') != details['planned_passes']:
                    raise RuntimeError(f'Incomplete navigation in {path.name}')
                if set(counts) != set(navigation.FIELDS) | {'passes'} or not all(
                        type(n) is int and n > 0 for n in counts.values()):
                    raise RuntimeError(f'Invalid navigation counters in {path.name}')
                row['counts'] = counts
            row['complete'] = True
        except TimeoutError:
            raise RuntimeError(f'{kind} timed out. See {path.name}')
        finally:
            await self.stop(proc)
            row['elapsed_s'] = round(time.monotonic()-start,3)
        timing = re.search(r'^worker_cpu=([0-9.]+) ([0-9.]+)$',path.read_text(errors='replace'),re.M)
        if timing:
            row['worker_cpu_s'] = round(sum(map(float,timing.groups())),6)
        return row

    async def files(self,cycle,slot):
        async with self.lock:
            require_space(self.args.scratch,self.args.reserve)
            # Deterministic variation in the same range as the Plasma workload.
            level,threads = [(3,1),(5,2),(4,3),(7,4),(6,2)][slot-1]
            tmp = tempfile.TemporaryDirectory(prefix='hc-io-',dir=self.args.scratch)
            work = tmp.name
            passes = 0
            points = [self.io.snapshot('start')] if self.io else []
            log = self.run.folder/f'bg-{len(self.rows)+1:03}-files.log'
            try:
                row = await self.job('files',cycle,slot,
                    ['bash',str(ROOT/'tasks.sh'),'files',str(self.args.data),work,str(self.manifest),
                     str(level),str(threads),self.io.stat if self.io else "off"],
                    dict(input_bytes=self.args.input_bytes,level=level,threads=threads))
                row['archive_bytes'] = (Path(work)/'archive.tar.zst').stat().st_size
                passes = self.run.summary['navigation_passes']
                if passes:
                    await self.job('navigation', cycle, slot,
                        [sys.executable, '-I', str(ROOT/'navigation.py'), work,
                         str(cycle), str(slot), str(int(self.args.quick)), str(passes),str(self.run.summary['navigation_delay_s'])],
                        dict(planned_passes=passes))
            finally:
                if self.io:
                    points.append(self.io.snapshot('navigation' if passes else 'post_files'))
                begin = time.thread_time()
                tmp.cleanup()
                self.run.cleanup_cpu += time.thread_time()-begin
                if self.io:
                    points.append(self.io.snapshot('cleanup'))
                    self.io.finish_round(cycle,slot,log,points)

    async def slot(self,cycle,slot,delay):
        await asyncio.sleep(delay)
        quick = self.args.quick
        async with asyncio.TaskGroup() as jobs:
            if quick or slot in (2,4):
                pairs = 1 if quick else 4
                jobs.create_task(self.job('loopback',cycle,slot,
                    ['bash',str(ROOT/'tasks.sh'),'loopback',self.url+'payload.bin',str(pairs)],
                    dict(transfers=pairs*2,expected_bytes=pairs*2*MIB)))
            jobs.create_task(self.job('mmap',cycle,slot,
                [sys.executable,'-I',str(ROOT/'background.py'),str(self.args.data/'blob-0000.bin')],
                dict(mapped_bytes=min((self.args.data/'blob-0000.bin').stat().st_size,32*MIB))))
            await asyncio.sleep(.35 if quick else 4)
            jobs.create_task(self.files(cycle,slot))


if __name__ == '__main__':
    memory(sys.argv[1])

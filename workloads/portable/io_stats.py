# SPDX-License-Identifier: GPL-3.0-or-later
"""Linux snapshots at file phase boundaries. No polling or forced flushes."""
import os
import re
import time
from pathlib import Path

VM = ('swappiness vfs_cache_pressure vfs_cache_pressure_denom dirty_ratio '
      'dirty_background_ratio dirty_bytes dirty_background_bytes '
      'dirty_expire_centisecs dirty_writeback_centisecs page-cluster').split()


def read(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return ''


def number(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def mount_info(path):
    path = Path(path).resolve()
    dev = path.stat().st_dev
    key = f'{os.major(dev)}:{os.minor(dev)}'
    info = dict(major_minor=key)
    best = -1
    for line in read('/proc/self/mountinfo').splitlines():
        fields = line.split()
        if len(fields) < 10 or fields[2] != key or '-' not in fields:
            continue
        mount = re.sub(r'\\([0-7]{3})',lambda m: chr(int(m[1],8)),fields[4])
        if path.is_relative_to(mount) and len(mount) > best:
            best = len(mount)
            info.update(mount=mount, filesystem=fields[fields.index('-')+1],
                        mount_options=fields[5])
    return info


def thresholds():
    rows = dict(line.split() for line in read('/proc/vmstat').splitlines()
                if line.startswith(('nr_dirty_threshold ', 'nr_dirty_background_threshold ')))
    return {k: int(v)*os.sysconf('SC_PAGE_SIZE') for k,v in rows.items() if v.isdigit()}


def sample(phase, stat):
    now = time.time()
    mem = dict(re.findall(r'^(Dirty|Writeback):\s+(\d+)',read('/proc/meminfo'),re.M))
    fields = read(stat).split() if stat else []
    return dict(phase=phase,epoch_s=now,dirty_kib=number(mem.get('Dirty')),
                writeback_kib=number(mem.get('Writeback')),
                sectors_written=number(fields[6]) if len(fields)>6 else None)


def difference(a,b):
    x,y = a['sectors_written'],b['sectors_written']
    return (y-x)*512 if None not in (x,y) and y>=x else None


def phases(points):
    result = []
    for a,b in zip(points,points[1:]):
        seconds = b['epoch_s']-a['epoch_s']
        result.append(dict(phase=b['phase'], elapsed_s=round(seconds,6) if seconds>=0 else None,
                           device_bytes_written=difference(a,b)))
    return result


def mib(value):
    return 'n/a' if value is None else f'{value/1048576:.1f} MiB'


class Diagnostics:
    def __init__(self,run):
        self.run = run
        mount = mount_info(run.args.scratch)
        mount['path'] = str(run.args.scratch.resolve())
        dev = Path('/sys/dev/block')/mount['major_minor']
        self.stat = str(dev/'stat') if read(dev/'stat') else ''
        mount['device'] = dev.resolve().name if self.stat else None
        self.info = run.summary['io_diagnostics'] = dict(
            scratch=mount,vm={k:number(read('/proc/sys/vm/'+k)) for k in VM},
            threshold_bytes=thresholds(),rounds=[],start=sample('start',self.stat))
        run.log(f"I/O | scratch={mount.get('filesystem','?')} | device={mount['device'] or 'unavailable'}"
                f" | background={mib(self.info['threshold_bytes'].get('nr_dirty_background_threshold'))}"
                f" | interval={run.summary['navigation_delay_s']}s")

    def snapshot(self,phase):
        return sample(phase,self.stat)

    def finish_round(self,cycle,slot,log,points):
        markers = []
        for line in read(log).splitlines():
            fields = line.split()
            if len(fields)==6 and fields[0]=='hc_io' and re.fullmatch(r'\d+\.\d+',fields[2]):
                markers.append(dict(phase=fields[1],epoch_s=float(fields[2]),
                                    dirty_kib=number(fields[3]),writeback_kib=number(fields[4]),
                                    sectors_written=number(fields[5])))
        points[1:1] = markers
        total = difference(points[0],points[-1])
        self.info['rounds'].append(dict(cycle=cycle,slot=slot,snapshots=points,
                                         phases=phases(points),device_bytes_written=total))
        self.run.log(f"I/O {cycle}.{slot} | device writes={mib(total)}")

    def finish(self):
        end = self.info['end'] = sample('end',self.stat)
        total = self.info['device_bytes_written'] = difference(self.info['start'],end)
        self.info['end_threshold_bytes'] = thresholds()
        self.run.log(f'I/O | device writes including gaps and other processes={mib(total)}')

# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect desktop context outside perf. No cache manipulation or monitoring."""
import json
import re
import subprocess
import sys
from pathlib import Path


def snapshot(workdir, proc=Path('/proc'), block=Path('/sys/block')):
    values = {}
    try:
        values['uptime_s'] = int(float((proc/'uptime').read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        pass
    try:
        mem = dict(re.findall(r'^(\w+):\s+(\d+) kB$', (proc/'meminfo').read_text(), re.M))
        for key in ('MemAvailable', 'Cached', 'Buffers', 'SReclaimable', 'SwapTotal', 'SwapFree'):
            if key in mem:
                values[key+'_KiB'] = int(mem[key])
        if 'SwapTotal' in mem and 'SwapFree' in mem:
            values['SwapUsed_KiB'] = int(mem['SwapTotal']) - int(mem['SwapFree'])
    except OSError:
        pass
    for device in sorted(block.glob('zram[0-9]*')):
        try:
            raw, compressed, used = map(int,(device/'mm_stat').read_text().split()[:3])
            values[device.name+'_original_bytes'] = raw
            values[device.name+'_compressed_bytes'] = compressed
            values[device.name+'_memory_bytes'] = used
        except (ValueError, OSError):
            pass
    try:
        info = subprocess.check_output(['findmnt','-n','-o','FSTYPE,OPTIONS','-T',str(workdir)],
                                       stderr=subprocess.DEVNULL, text=True, timeout=3)
        values['filesystem'], values['mount_options'] = info.strip().split(None,1)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return values


def completed(log):
    result = {}
    with log.open(errors='replace') as stream:
        for line in stream:
            browser = re.search(r'Desktop browser: (brave|chromium)\s*$',line)
            if browser:
                result['browser'] = browser[1]
            m = re.search(r'Finished after (\d+) seconds \((\d+) cycles\)\.',line)
            if m:
                result.update(duration_s=int(m[1]), cycles=int(m[2]))
            if 'Desktop input: backend=' in line:
                for k,v in re.findall(r'\b(moves|scrolls|corrections|skips|loads|requests|helper_cpu_s)=(\d+(?:\.\d+)?)\b',line):
                    result[k] = float(v) if k == 'helper_cpu_s' else int(v)
    return result


def after(run):
    values=completed(run/'logs/record-desktop.log')
    reports=sorted((run/'portable-results').glob('*/summary.json'))
    if not reports:
        return values
    s=json.loads(reports[-1].read_text())
    values.update(duration_s=s['elapsed_s'],cycles=s['cycles'],
                  navigation_passes=s['navigation_stats']['passes'],
                  uno_confirmed=s['uno_stats']['confirmed'])
    io=s.get('io_diagnostics',{})
    total=io.get('device_bytes_written')
    if isinstance(total,int):
        values['device_written_MiB']=round(total/1048576,2)
    return values


def save(run, phase, data):
    path = run/'analysis'/f'desktop-{phase}.json'
    tmp = path.with_suffix('.json.partial')
    tmp.write_text(json.dumps(data, indent=2)+'\n')
    tmp.replace(path)
    with (run/'metadata.txt').open('a') as dest:
        print(f'\nDesktop {phase}', file=dest)
        for key, value in data.items():
            print(f'{key}: {value}',file=dest)


if __name__ == '__main__':
    run = Path(sys.argv[1])
    if sys.argv[2] == 'before':
        save(run, 'before', snapshot(Path(sys.argv[3])))
    else:
        save(run, 'after', after(run))
